"""geo_location entities: pin each camera on the HA map where it is."""
from __future__ import annotations

from homeassistant.components.geo_location import GeolocationEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import MnCamera
from .const import DOMAIN
from .coordinator import Mn511Coordinator
from .entity import Mn511Entity, add_dynamic_entities

SOURCE = "mn511_camera"


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: Mn511Coordinator = hass.data[DOMAIN][entry.entry_id]
    add_dynamic_entities(
        coordinator,
        async_add_entities,
        lambda: {
            cam.camera_id: Mn511CameraGeo(coordinator, cam.camera_id)
            for cam in coordinator.data.cameras
        },
    )


class Mn511CameraGeo(Mn511Entity, GeolocationEvent):
    _attr_source = SOURCE
    _attr_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_icon = "mdi:cctv"

    def __init__(self, coordinator: Mn511Coordinator, camera_id: str) -> None:
        super().__init__(coordinator)
        self._camera_id = camera_id
        self._attr_unique_id = f"{coordinator.entry.entry_id}_geo_{camera_id}"
        cam = self._cam
        self._attr_name = cam.name if cam else f"Camera {camera_id}"

    @property
    def _cam(self) -> MnCamera | None:
        for cam in self.coordinator.data.cameras:
            if cam.camera_id == self._camera_id:
                return cam
        return None

    @property
    def available(self) -> bool:
        return super().available and self._cam is not None

    @property
    def latitude(self) -> float | None:
        cam = self._cam
        return cam.latitude if cam else None

    @property
    def longitude(self) -> float | None:
        cam = self._cam
        return cam.longitude if cam else None

    @property
    def entity_picture(self) -> str | None:
        # Without a picture the map marker falls back to name initials
        # ("M5I"/"M5U" for MN 511 cameras); the still makes it a thumbnail.
        cam = self._cam
        return cam.still_url if cam else None

    @property
    def distance(self) -> float | None:
        cam = self._cam
        return cam.distance_km if cam else None

    @property
    def extra_state_attributes(self) -> dict:
        cam = self._cam
        if cam is None:
            return {}
        return {
            "route": cam.route,
            "still_url": cam.still_url,
            "stream_url": cam.stream_url,
        }
