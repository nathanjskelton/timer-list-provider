"""Timer List: entities holding arbitrary lists of dynamic timers."""

from __future__ import annotations

import logging
from pathlib import Path

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.entity_component import EntityComponent
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import (
    ATTR_DURATION,
    ATTR_NAME,
    ATTR_SECONDS,
    ATTR_TIMER_ID,
    DOMAIN,
    STORAGE_VERSION,
)
from .timer_list import TimerListEntity

_LOGGER = logging.getLogger(__name__)

DATA_COMPONENT = "timer_list_component"

TIMER_ID_SCHEMA = {vol.Required(ATTR_TIMER_ID): cv.string}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the timer_list domain, its entity services and the card."""
    card_url = f"/{DOMAIN}_static/timer-list-card.js"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                card_url,
                str(Path(__file__).parent / "www" / "timer-list-card.js"),
                cache_headers=False,
            )
        ]
    )
    add_extra_js_url(hass, card_url)

    component = hass.data[DATA_COMPONENT] = EntityComponent[TimerListEntity](
        _LOGGER, DOMAIN, hass
    )

    component.async_register_entity_service(
        "add_timer",
        {
            vol.Required(ATTR_DURATION): cv.time_period,
            vol.Optional(ATTR_NAME): cv.string,
            vol.Optional(ATTR_TIMER_ID): cv.string,
        },
        "async_add_timer",
        supports_response=SupportsResponse.OPTIONAL,
    )
    component.async_register_entity_service(
        "cancel_timer", TIMER_ID_SCHEMA, "async_cancel_timer"
    )
    component.async_register_entity_service(
        "pause_timer", TIMER_ID_SCHEMA, "async_pause_timer"
    )
    component.async_register_entity_service(
        "resume_timer", TIMER_ID_SCHEMA, "async_resume_timer"
    )
    component.async_register_entity_service(
        "add_time",
        {
            **TIMER_ID_SCHEMA,
            vol.Required(ATTR_SECONDS): vol.Coerce(float),
        },
        "async_add_time",
    )
    component.async_register_entity_service(
        "clear_finished", None, "async_clear_finished"
    )
    component.async_register_entity_service("clear_all", None, "async_clear_all")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a timer list from a config entry."""
    return await hass.data[DATA_COMPONENT].async_setup_entry(entry)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.data[DATA_COMPONENT].async_unload_entry(entry)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete persisted timers when the list is removed."""
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()
