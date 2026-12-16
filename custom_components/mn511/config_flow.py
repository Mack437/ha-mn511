"""Config + options flow: location, radius, counts, poll rates."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from .const import (
    CAMERA_VIEW_AUTO,
    CAMERA_VIEW_LIVE,
    CONF_CAMERA_VIEW,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_MAX_CAMERAS,
    CONF_MAX_PLOWS,
    CONF_POLL_SECONDS,
    CONF_RADIUS_KM,
    CONF_SNOW_POLL_SECONDS,
    CONF_WEATHER_ENTITY,
    DEFAULT_CAMERA_VIEW,
    DEFAULT_MAX_CAMERAS,
    DEFAULT_MAX_PLOWS,
    DEFAULT_POLL_SECONDS,
    DEFAULT_RADIUS_KM,
    DEFAULT_SNOW_POLL_SECONDS,
    DEFAULT_WEATHER_ENTITY,
    DOMAIN,
)


def _schema(defaults: dict, home_lat: float, home_lon: float) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                "location",
                default={
                    "latitude": defaults.get(CONF_LATITUDE, home_lat),
                    "longitude": defaults.get(CONF_LONGITUDE, home_lon),
                },
            ): selector.LocationSelector(),
            vol.Required(
                CONF_RADIUS_KM, default=defaults.get(CONF_RADIUS_KM, DEFAULT_RADIUS_KM)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1, max=50, step=0.5, unit_of_measurement="km",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_MAX_CAMERAS,
                default=defaults.get(CONF_MAX_CAMERAS, DEFAULT_MAX_CAMERAS),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1, max=30, step=1, mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Required(
                CONF_MAX_PLOWS, default=defaults.get(CONF_MAX_PLOWS, DEFAULT_MAX_PLOWS)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1, max=30, step=1, mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Required(
                CONF_CAMERA_VIEW,
                default=defaults.get(CONF_CAMERA_VIEW, DEFAULT_CAMERA_VIEW),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[CAMERA_VIEW_LIVE, CAMERA_VIEW_AUTO],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                    translation_key="camera_view",
                )
            ),
            vol.Optional(
                CONF_WEATHER_ENTITY,
                default=defaults.get(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY),
            ): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="weather")
            ),
            vol.Required(
                CONF_SNOW_POLL_SECONDS,
                default=defaults.get(
                    CONF_SNOW_POLL_SECONDS, DEFAULT_SNOW_POLL_SECONDS
                ),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=3, max=120, step=1, unit_of_measurement="s",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_POLL_SECONDS,
                default=defaults.get(CONF_POLL_SECONDS, DEFAULT_POLL_SECONDS),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=15, max=1800, step=5, unit_of_measurement="s",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
        }
    )


def _flatten(user_input: dict) -> dict:
    data = dict(user_input)
    location = data.pop("location", {}) or {}
    data[CONF_LATITUDE] = location.get("latitude")
    data[CONF_LONGITUDE] = location.get("longitude")
    for key in (CONF_MAX_CAMERAS, CONF_MAX_PLOWS,
                CONF_SNOW_POLL_SECONDS, CONF_POLL_SECONDS):
        if key in data:
            data[key] = int(data[key])
    return data


class Mn511ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title="MN 511", data=_flatten(user_input)
            )
        return self.async_show_form(
            step_id="user",
            data_schema=_schema(
                {}, self.hass.config.latitude, self.hass.config.longitude
            ),
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return Mn511OptionsFlow(config_entry)


class Mn511OptionsFlow(config_entries.OptionsFlow):
    def __init__(self, config_entry) -> None:
        self._entry = config_entry

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(
                title="", data=_flatten(user_input)
            )
        defaults = {**self._entry.data, **self._entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=_schema(
                defaults, self.hass.config.latitude, self.hass.config.longitude
            ),
        )
