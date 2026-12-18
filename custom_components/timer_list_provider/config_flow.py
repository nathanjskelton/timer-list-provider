"""Config flow for Timer List."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_NAME

from .const import DOMAIN


class TimerListProviderConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create a named timer list."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the list name."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            if any(e.title.lower() == name.lower() for e in self._async_current_entries()):
                errors[CONF_NAME] = "already_configured"
            elif not name:
                errors[CONF_NAME] = "name_required"
            else:
                return self.async_create_entry(title=name, data={})

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_NAME): str}),
            errors=errors,
        )
