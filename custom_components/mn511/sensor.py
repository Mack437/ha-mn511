"""Sensors: nearest plow distance + active plow count."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import Mn511Coordinator
from .entity import Mn511Entity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: Mn511Coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [NearestPlowSensor(coordinator), ActivePlowsSensor(coordinator)]
    )


class NearestPlowSensor(Mn511Entity, SensorEntity):
    _attr_name = "Nearest plow"
    _attr_icon = "mdi:snowplow"
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: Mn511Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_nearest_plow"

    @property
    def native_value(self) -> float | None:
        plows = self.coordinator.data.plows
        return plows[0].distance_km if plows else None

    @property
    def extra_state_attributes(self) -> dict:
        plows = self.coordinator.data.plows
        if not plows:
            return {"snow_mode": self.coordinator.data.snow_mode}
        plow = plows[0]
        return {
            "vehicle_name": plow.vehicle_name,
            "route": plow.route,
            "heading": plow.heading,
            "description": plow.description,
            "image_url": plow.image_url,
            "stale": plow.stale,
            "snow_mode": self.coordinator.data.snow_mode,
        }


class ActivePlowsSensor(Mn511Entity, SensorEntity):
    _attr_name = "Active plows nearby"
    _attr_icon = "mdi:snowflake"
    _attr_native_unit_of_measurement = "plows"

    def __init__(self, coordinator: Mn511Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_active_plows"

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.plows)

    @property
    def extra_state_attributes(self) -> dict:
        data = self.coordinator.data
        return {
            "plows_statewide": data.plows_statewide,
            "stale_plows": sum(1 for plow in data.plows if plow.stale),
            "snow_mode": data.snow_mode,
            "weather_condition": data.weather_condition,
            "poll_seconds": int(self.coordinator.update_interval.total_seconds())
            if self.coordinator.update_interval
            else None,
        }
