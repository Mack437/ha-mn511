"""Data coordinator: cameras (5 min) + plows (fast in snow mode)."""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    CAMERAS_URL,
    PLOWS_URL,
    PLOW_HASH_URL,
    USER_AGENT,
    MnCamera,
    MnPlow,
    is_snowing,
    nearest,
    parse_cameras,
    parse_plows,
)
from .const import (
    CAMERA_REFRESH_SECONDS,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_MAX_CAMERAS,
    CONF_MAX_PLOWS,
    CONF_POLL_SECONDS,
    CONF_RADIUS_KM,
    CONF_SNOW_POLL_SECONDS,
    CONF_WEATHER_ENTITY,
    DEFAULT_MAX_CAMERAS,
    DEFAULT_MAX_PLOWS,
    DEFAULT_POLL_SECONDS,
    DEFAULT_RADIUS_KM,
    DEFAULT_SNOW_POLL_SECONDS,
    DEFAULT_WEATHER_ENTITY,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class Mn511Data:
    def __init__(self) -> None:
        self.cameras: list[MnCamera] = []
        self.plows: list[MnPlow] = []
        self.plows_statewide: int = 0
        self.snow_mode: bool = False
        self.weather_condition: str | None = None


class Mn511Coordinator(DataUpdateCoordinator[Mn511Data]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_POLL_SECONDS),
        )
        self.entry = entry
        self.force_snow_mode = False
        self._data = Mn511Data()
        self._plow_hash: str | None = None
        self._cameras_fetched_at: float = 0.0
        self._failures = 0

    @property
    def config(self) -> dict:
        return {**self.entry.data, **self.entry.options}

    @property
    def latitude(self) -> float:
        return float(self.config.get(CONF_LATITUDE, self.hass.config.latitude))

    @property
    def longitude(self) -> float:
        return float(self.config.get(CONF_LONGITUDE, self.hass.config.longitude))

    async def _fetch_json(self, url: str):
        session = async_get_clientsession(self.hass)
        async with session.get(
            url, headers={"User-Agent": USER_AGENT}, timeout=30
        ) as response:
            response.raise_for_status()
            return await response.json(content_type=None)

    def _check_snow(self) -> bool:
        entity_id = self.config.get(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY)
        condition = None
        forecast = None
        if entity_id:
            state = self.hass.states.get(entity_id)
            if state is not None:
                condition = state.state
                forecast = state.attributes.get("forecast")
        self._data.weather_condition = condition
        return self.force_snow_mode or is_snowing(condition, forecast)

    async def _async_update_data(self) -> Mn511Data:
        cfg = self.config
        radius = float(cfg.get(CONF_RADIUS_KM, DEFAULT_RADIUS_KM))
        try:
            # Plows: poll the tiny hash endpoint; fetch full payload
            # only when it changes (or first run). This keeps a 5s
            # snow-mode poll polite — the source batches updates.
            new_hash = None
            try:
                hash_payload = await self._fetch_json(PLOW_HASH_URL)
                new_hash = (hash_payload or {}).get("hash")
            except Exception as err:  # noqa: BLE001 - fall through to fetch
                _LOGGER.debug("Plow hash check failed (%s); fetching full", err)
            if new_hash is None or new_hash != self._plow_hash:
                payload = await self._fetch_json(PLOWS_URL)
                all_plows = parse_plows(payload)
                self._data.plows_statewide = len(all_plows)
                self._data.plows = nearest(
                    all_plows,
                    self.latitude,
                    self.longitude,
                    radius,
                    int(cfg.get(CONF_MAX_PLOWS, DEFAULT_MAX_PLOWS)),
                )
                self._plow_hash = new_hash

            # Cameras move rarely; refresh every CAMERA_REFRESH_SECONDS.
            if time.monotonic() - self._cameras_fetched_at >= CAMERA_REFRESH_SECONDS:
                payload = await self._fetch_json(CAMERAS_URL)
                self._data.cameras = nearest(
                    parse_cameras(payload),
                    self.latitude,
                    self.longitude,
                    radius,
                    int(cfg.get(CONF_MAX_CAMERAS, DEFAULT_MAX_CAMERAS)),
                )
                self._cameras_fetched_at = time.monotonic()
            self._failures = 0
        except Exception as err:  # noqa: BLE001
            self._failures += 1
            # Back off on repeated failures; keep last good data if any.
            self.update_interval = timedelta(
                seconds=min(600, DEFAULT_POLL_SECONDS * (2**self._failures))
            )
            if not self._data.cameras and not self._data.plows:
                raise UpdateFailed(f"MN 511 fetch failed: {err}") from err
            _LOGGER.warning("MN 511 update failed (%s); keeping last data", err)
            return self._data

        self._data.snow_mode = self._check_snow()
        if self._data.snow_mode:
            seconds = int(cfg.get(CONF_SNOW_POLL_SECONDS, DEFAULT_SNOW_POLL_SECONDS))
        else:
            seconds = int(cfg.get(CONF_POLL_SECONDS, DEFAULT_POLL_SECONDS))
        self.update_interval = timedelta(seconds=max(3, seconds))
        return self._data
