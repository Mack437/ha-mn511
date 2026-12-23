"""Shared entity base + dynamic entity lifecycle.

Dynamic entities (traffic cameras, geo pins, plow trackers, plow
cameras) are added when their id first appears in coordinator data.
When an id disappears the entity reports unavailable; if it stays gone
past ENTITY_REMOVAL_GRACE_SECONDS the entity is removed from Home
Assistant and from the entity registry. Without that removal every
camera/plow ever seen stays registered forever and Health fills up
with unavailable entities (observed 39/102 available).
"""
from __future__ import annotations

import logging
import time

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION, DOMAIN, ENTITY_REMOVAL_GRACE_SECONDS
from .coordinator import Mn511Coordinator

_LOGGER = logging.getLogger(__name__)


class Mn511Entity(CoordinatorEntity[Mn511Coordinator]):
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: Mn511Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name="MN 511",
            manufacturer="MnDOT",
            model="Minnesota 511 cameras & plows",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://511mn.org/",
        )


def add_dynamic_entities(
    coordinator,
    async_add_entities,
    build,
    removal_grace_seconds: float = ENTITY_REMOVAL_GRACE_SECONDS,
):
    """Add entities for new ids; remove ids absent past the grace period.

    build() -> dict[id, entity] for the coordinator's current data. It is
    called on every coordinator update, so it must be cheap and must not
    rely on the entity objects it returns for ids that already exist
    (those are discarded; only genuinely new ids are added).
    """
    known: dict = {}  # id -> entity actually added to HA
    absent_since: dict = {}  # id -> monotonic time first seen absent
    removing: set = set()

    async def _async_remove(key, entity) -> None:
        try:
            # Re-check: the id may have come back while removal queued.
            if key in build():
                absent_since.pop(key, None)
                return
            entity_id = entity.entity_id
            _LOGGER.info(
                "MN 511: removing dynamic entity %s (id %s absent > %ss)",
                entity_id,
                key,
                int(removal_grace_seconds),
            )
            hass = entity.hass or coordinator.hass
            if entity.hass is not None:
                # force_remove removes the state completely (without it
                # a registered entity stays behind as unavailable).
                await entity.async_remove(force_remove=True)
            # Remove the registry entry explicitly — that is what stops
            # Health accumulating unavailable entities. Guard every step
            # so a missing entity_id / registry entry (e.g. an entity
            # disabled in the registry, never added) cannot break reload.
            if entity_id:
                registry = er.async_get(hass)
                if registry.async_get(entity_id) is not None:
                    registry.async_remove(entity_id)
            known.pop(key, None)
            absent_since.pop(key, None)
        except Exception:  # noqa: BLE001 - cleanup must never break updates
            _LOGGER.exception("MN 511: failed removing dynamic entity %s", key)
            # Retry on a later update rather than forgetting the entity.
            absent_since[key] = time.monotonic()
        finally:
            removing.discard(key)

    @callback
    def _sync() -> None:
        entities = build()
        new = []
        for key, entity in entities.items():
            absent_since.pop(key, None)
            if key not in known:
                known[key] = entity
                new.append(entity)
        if new:
            async_add_entities(new)

        now = time.monotonic()
        for key, entity in list(known.items()):
            if key in entities or key in removing:
                continue
            since = absent_since.setdefault(key, now)
            if now - since >= removal_grace_seconds:
                removing.add(key)
                hass = entity.hass or coordinator.hass
                hass.async_create_task(_async_remove(key, entity))

    _sync()
    remove_listener = coordinator.async_add_listener(_sync)
    # Unregister on entry unload/reload so listeners don't stack.
    coordinator.entry.async_on_unload(remove_listener)


def prune_orphan_registry_entries(hass: HomeAssistant, entry) -> int:
    """Remove mn511 registry entries orphaned by deleted config entries.

    A previous config entry that was deleted can leave its entities in
    the registry; the replacement entry's entities then get ``_2``
    entity_ids while the base ids sit unavailable forever. Only entries
    whose config_entry_id is set, is not the current entry, and no
    longer exists as a config entry are removed — a second live MN 511
    entry's entities are never touched. Returns the removal count.
    """
    registry = er.async_get(hass)
    live_entry_ids = {
        config_entry.entry_id
        for config_entry in hass.config_entries.async_entries(DOMAIN)
    }
    removed = 0
    for reg_entry in list(registry.entities.values()):
        if reg_entry.platform != DOMAIN:
            continue
        owner = reg_entry.config_entry_id
        if not owner or owner == entry.entry_id or owner in live_entry_ids:
            continue
        _LOGGER.info(
            "MN 511: pruning orphan registry entry %s (deleted config "
            "entry %s)",
            reg_entry.entity_id,
            owner,
        )
        registry.async_remove(reg_entry.entity_id)
        removed += 1
    return removed


def schedule_stale_registry_cleanup(coordinator) -> None:
    """After the grace period, drop registry entries with no live entity.

    Dynamic entities absent at startup are never instantiated, so
    add_dynamic_entities cannot time their removal; their registry
    entries (from before a restart) would linger unavailable. One
    grace period after setup, remove current-entry dynamic registry
    entries whose unique_id is still not in coordinator data and which
    have no state (a present-but-unavailable state means a live entity
    object exists and the dynamic removal path owns it).
    """
    hass = coordinator.hass
    entry = coordinator.entry
    dynamic_prefixes = (
        f"{entry.entry_id}_camera_",
        f"{entry.entry_id}_geo_",
        f"{entry.entry_id}_plow_",
        f"{entry.entry_id}_plow_camera_",
    )

    @callback
    def _cleanup(_now) -> None:
        data = coordinator.data
        if data is None:
            return
        expected = set()
        for cam in data.cameras:
            expected.add(f"{entry.entry_id}_camera_{cam.camera_id}")
            expected.add(f"{entry.entry_id}_geo_{cam.camera_id}")
        for plow in data.plows:
            expected.add(f"{entry.entry_id}_plow_{plow.plow_id}")
            expected.add(f"{entry.entry_id}_plow_camera_{plow.plow_id}")
        registry = er.async_get(hass)
        for reg_entry in list(registry.entities.values()):
            if reg_entry.platform != DOMAIN:
                continue
            if reg_entry.config_entry_id != entry.entry_id:
                continue
            unique_id = reg_entry.unique_id or ""
            if not unique_id.startswith(dynamic_prefixes):
                continue
            if unique_id in expected:
                continue
            if hass.states.get(reg_entry.entity_id) is not None:
                continue
            _LOGGER.info(
                "MN 511: removing stale registry entry %s (no live entity)",
                reg_entry.entity_id,
            )
            registry.async_remove(reg_entry.entity_id)

    cancel = async_call_later(hass, ENTITY_REMOVAL_GRACE_SECONDS, _cleanup)
    entry.async_on_unload(cancel)
