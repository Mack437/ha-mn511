"""MN 511: nearby MnDOT traffic cameras (live) + snowplow trackers.

Polls the public 511mn.org endpoints for cameras near home (live HLS +
stills, pinned on the map via geo_location) and, when it snows, active
snowplows as moving device_trackers.
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .coordinator import Mn511Coordinator
from .entity import prune_orphan_registry_entries, schedule_stale_registry_cleanup

PLATFORMS = [
    Platform.CAMERA,
    Platform.GEO_LOCATION,
    Platform.DEVICE_TRACKER,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    # Drop registry entries orphaned by a deleted earlier config entry
    # before platforms add entities, so base entity_ids are free again.
    prune_orphan_registry_entries(hass, entry)
    coordinator = Mn511Coordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    schedule_stale_registry_cleanup(coordinator)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unloaded
