"""Switch: force snow mode (fast plow polling) for testing."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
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
    async_add_entities([ForceSnowModeSwitch(coordinator)])


class ForceSnowModeSwitch(Mn511Entity, SwitchEntity):
    _attr_name = "Force snow mode"
    _attr_icon = "mdi:snowflake-alert"

    def __init__(self, coordinator: Mn511Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_force_snow_mode"

    @property
    def is_on(self) -> bool:
        return self.coordinator.force_snow_mode

    async def async_turn_on(self, **kwargs) -> None:
        self.coordinator.force_snow_mode = True
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        self.coordinator.force_snow_mode = False
        await self.coordinator.async_request_refresh()
