"""Shared entity base: one grouped 'MN 511' device per config entry."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION, DOMAIN
from .coordinator import Mn511Coordinator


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


def add_dynamic_entities(coordinator, async_add_entities, build, current_ids):
    """Add entities for new ids now and whenever coordinator data changes.

    build() -> dict[id, entity] for the coordinator's current data.
    Entities whose id disappears stay registered but report unavailable
    (their `available` property checks current data), so map pins and
    cards clean themselves up without registry churn.
    """
    known: set = set()

    def _sync() -> None:
        entities = build()
        new = [ent for key, ent in entities.items() if key not in known]
        if new:
            known.update(entities.keys())
            async_add_entities(new)

    _sync()
    coordinator.async_add_listener(_sync)
