"""Camera entities: traffic cameras (live HLS) + snowplow cameras (stills).

camera_view option (traffic cameras):
- live (default): advertises STREAM, cards set to Live play the HLS feed.
- auto: no STREAM feature, cards show stills (tap opens still view).
  Use this if many simultaneous Live streams strain the host.

Plow cameras exist so a map marker click opens the plow-cam image large
(a device_tracker click opens History/Activity instead). They carry
latitude/longitude attributes so map cards pin them at the plow, and
their entity_picture is the plow-cam still. No stream: the source only
publishes stills.
"""
from __future__ import annotations

import logging
import time

from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import USER_AGENT, MnCamera, MnPlow
from .const import CAMERA_VIEW_LIVE, CONF_CAMERA_VIEW, DEFAULT_CAMERA_VIEW, DOMAIN
from .coordinator import Mn511Coordinator
from .entity import Mn511Entity, add_dynamic_entities

_LOGGER = logging.getLogger(__name__)
STILL_CACHE_SECONDS = 10


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: Mn511Coordinator = hass.data[DOMAIN][entry.entry_id]
    add_dynamic_entities(
        coordinator,
        async_add_entities,
        lambda: {
            cam.camera_id: Mn511Camera(coordinator, cam.camera_id)
            for cam in coordinator.data.cameras
        },
    )
    add_dynamic_entities(
        coordinator,
        async_add_entities,
        lambda: {
            plow.plow_id: Mn511PlowCamera(coordinator, plow.plow_id)
            for plow in coordinator.data.plows
        },
    )


class Mn511Camera(Mn511Entity, Camera):
    _attr_brand = "MnDOT"
    _attr_is_recording = False
    _attr_motion_detection_enabled = False
    _attr_frame_interval = 10

    def __init__(self, coordinator: Mn511Coordinator, camera_id: str) -> None:
        Mn511Entity.__init__(self, coordinator)
        Camera.__init__(self)
        self._camera_id = camera_id
        self._attr_unique_id = f"{coordinator.entry.entry_id}_camera_{camera_id}"
        cam = self._cam
        self._attr_name = cam.name if cam else f"Camera {camera_id}"
        self._attr_model = cam.route if cam else None
        view = coordinator.config.get(CONF_CAMERA_VIEW, DEFAULT_CAMERA_VIEW)
        if view == CAMERA_VIEW_LIVE:
            self._attr_supported_features = CameraEntityFeature.STREAM
        self._still_cache: bytes | None = None
        self._still_fetched_at = 0.0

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
    def extra_state_attributes(self) -> dict:
        cam = self._cam
        if cam is None:
            return {}
        return {
            "latitude": cam.latitude,
            "longitude": cam.longitude,
            "distance_km": round(cam.distance_km, 2)
            if cam.distance_km is not None
            else None,
            "route": cam.route,
            "city_reference": cam.city_reference,
            "still_url": cam.still_url,
            "camera_view": self.coordinator.config.get(
                CONF_CAMERA_VIEW, DEFAULT_CAMERA_VIEW
            ),
        }

    async def async_camera_image(self, width=None, height=None) -> bytes | None:
        cam = self._cam
        if cam is None or not cam.still_url:
            return None
        if (
            self._still_cache is not None
            and time.monotonic() - self._still_fetched_at < STILL_CACHE_SECONDS
        ):
            return self._still_cache
        try:
            session = async_get_clientsession(self.hass)
            async with session.get(
                cam.still_url, headers={"User-Agent": USER_AGENT}, timeout=15
            ) as response:
                response.raise_for_status()
                self._still_cache = await response.read()
                self._still_fetched_at = time.monotonic()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Still fetch failed for %s: %s", cam.name, err)
        return self._still_cache

    async def stream_source(self) -> str | None:
        cam = self._cam
        return cam.stream_url if cam else None


PLOW_STILL_CACHE_SECONDS = 5


class Mn511PlowCamera(Mn511Entity, Camera):
    """Snowplow camera: still image only, pinned at the plow's location."""

    _attr_brand = "MnDOT"
    _attr_is_recording = False
    _attr_motion_detection_enabled = False
    _attr_frame_interval = 10
    # No _attr_supported_features: stills only, no STREAM.

    def __init__(self, coordinator: Mn511Coordinator, plow_id: str) -> None:
        Mn511Entity.__init__(self, coordinator)
        Camera.__init__(self)
        self._plow_id = plow_id
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_plow_camera_{plow_id}"
        )
        plow = self._plow
        self._attr_name = (
            f"Plow {plow.route} {plow.vehicle_name}"
            if plow
            else f"Plow {plow_id}"
        )
        self._attr_model = plow.route if plow else None
        self._still_cache: bytes | None = None
        self._still_cache_url: str | None = None
        self._still_fetched_at = 0.0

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
    def entity_picture(self) -> str | None:
        plow = self._plow
        return plow.image_url if plow else None

    @property
    def extra_state_attributes(self) -> dict:
        plow = self._plow
        if plow is None:
            return {}
        return {
            "latitude": plow.latitude,
            "longitude": plow.longitude,
            "vehicle_name": plow.vehicle_name,
            "route": plow.route,
            "heading": plow.heading,
            "heading_degrees": plow.heading_degrees,
            "description": plow.description,
            "distance_km": round(plow.distance_km, 2)
            if plow.distance_km is not None
            else None,
            "image_url": plow.image_url,
            "reported_at_ms": plow.updated_ms,
            # True while showing last-known data through a brief gap.
            "stale": plow.stale,
        }

    async def async_camera_image(self, width=None, height=None) -> bytes | None:
        plow = self._plow
        if plow is None or not plow.image_url:
            return self._still_cache
        url = plow.image_url
        # The source URL is timestamped and changes with each new frame,
        # so a changed URL always refetches; the short cache only absorbs
        # repeated requests for the same frame.
        if (
            url == self._still_cache_url
            and self._still_cache is not None
            and time.monotonic() - self._still_fetched_at
            < PLOW_STILL_CACHE_SECONDS
        ):
            return self._still_cache
        try:
            session = async_get_clientsession(self.hass)
            async with session.get(
                url, headers={"User-Agent": USER_AGENT}, timeout=15
            ) as response:
                response.raise_for_status()
                self._still_cache = await response.read()
                self._still_cache_url = url
                self._still_fetched_at = time.monotonic()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Plow still fetch failed for %s: %s", plow.vehicle_name, err)
        return self._still_cache
