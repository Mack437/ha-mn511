"""Binary sensors: snow mode active, plow nearby."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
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
        [SnowModeBinarySensor(coordinator), PlowNearbyBinarySensor(coordinator)]
    )


class SnowModeBinarySensor(Mn511Entity, BinarySensorEntity):
    _attr_name = "Snow mode"
    _attr_icon = "mdi:weather-snowy"

    def __init__(self, coordinator: Mn511Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_snow_mode"

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.snow_mode

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "forced": self.coordinator.force_snow_mode,
            "weather_condition": self.coordinator.data.weather_condition,
        }


class PlowNearbyBinarySensor(Mn511Entity, BinarySensorEntity):
    _attr_name = "Plow nearby"
    _attr_icon = "mdi:snowplow"

    def __init__(self, coordinator: Mn511Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_plow_nearby"

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.plows)
