"""device_tracker entities: active snowplows moving on the map.

Like Here Comes The Bus: each nearby plow is a GPS tracker, so it shows
as a moving pin on map cards. The source gives heading as a compass
string (no speed), plus a plow-cam still image URL.
"""
from __future__ import annotations

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import MnPlow
from .const import DOMAIN
from .coordinator import Mn511Coordinator
from .entity import Mn511Entity, add_dynamic_entities


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: Mn511Coordinator = hass.data[DOMAIN][entry.entry_id]
    add_dynamic_entities(
        coordinator,
        async_add_entities,
        lambda: {
            plow.plow_id: Mn511PlowTracker(coordinator, plow.plow_id)
            for plow in coordinator.data.plows
        },
    )


class Mn511PlowTracker(Mn511Entity, TrackerEntity):
    _attr_source_type = SourceType.GPS
    _attr_icon = "mdi:snowplow"

    def __init__(self, coordinator: Mn511Coordinator, plow_id: str) -> None:
        super().__init__(coordinator)
        self._plow_id = plow_id
        self._attr_unique_id = f"{coordinator.entry.entry_id}_plow_{plow_id}"
        plow = self._plow
        self._attr_name = (
            f"Plow {plow.route} {plow.vehicle_name}" if plow else f"Plow {plow_id}"
        )

    @property
    def _plow(self) -> MnPlow | None:
        for plow in self.coordinator.data.plows:
            if plow.plow_id == self._plow_id:
                return plow
        return None

    @property
    def available(self) -> bool:
        return super().available and self._plow is not None

    @property
    def latitude(self) -> float | None:
        plow = self._plow
        return plow.latitude if plow else None

    @property
    def longitude(self) -> float | None:
        plow = self._plow
        return plow.longitude if plow else None

    @property
    def location_accuracy(self) -> int:
        return 50

    @property
    def entity_picture(self) -> str | None:
        plow = self._plow
        return plow.image_url if plow else None

    @property
    def extra_state_attributes(self) -> dict:
        plow = self._plow
        if plow is None:
            return {}
        return {
            "vehicle_name": plow.vehicle_name,
            "route": plow.route,
            "heading": plow.heading,
            "heading_degrees": plow.heading_degrees,
            "description": plow.description,
            "distance_km": round(plow.distance_km, 2)
            if plow.distance_km is not None
            else None,
            # Plow-cam still; URL is timestamped by the source and
            # changes as new frames post.
            "image_url": plow.image_url,
            "reported_at_ms": plow.updated_ms,
            # True while showing last-known data through a brief gap.
            "stale": plow.stale,
        }
