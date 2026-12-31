"""Config flow for the PocketNotifier integration."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.components.notify import DOMAIN as NOTIFY_DOMAIN
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY, CONF_NAME
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import slugify

from .api import CannotConnect, InvalidApiKey, async_check_api_key
from .const import DEFAULT_NAME, DOMAIN, WEB_URL

KEY_FIELD = {
    vol.Required(CONF_API_KEY): TextSelector(
        TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off")
    )
}
KEY_SCHEMA = vol.Schema(KEY_FIELD)
GROUP_SCHEMA = vol.Schema({vol.Required(CONF_NAME): str, **KEY_FIELD})


class PocketNotifierConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for PocketNotifier."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a group."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = _stripped(user_input)
            errors = self._name_errors(user_input[CONF_NAME]) or await self._key_errors(
                user_input[CONF_API_KEY]
            )
            if not errors:
                return self.async_create_entry(
                    title=user_input[CONF_NAME], data=user_input
                )
        return self._form(
            "user", GROUP_SCHEMA, user_input or {CONF_NAME: DEFAULT_NAME}, errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the name or the API key of a group."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = _stripped(user_input)
            errors = self._name_errors(
                user_input[CONF_NAME], entry
            ) or await self._key_errors(user_input[CONF_API_KEY], entry)
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, title=user_input[CONF_NAME], data_updates=user_input
                )
        return self._form(
            "reconfigure", GROUP_SCHEMA, user_input or dict(entry.data), errors
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle an API key the service no longer accepts."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new API key."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = _stripped(user_input)
            errors = await self._key_errors(user_input[CONF_API_KEY], entry)
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input
                )
        return self._form(
            "reauth_confirm", KEY_SCHEMA, {}, errors, name=entry.data[CONF_NAME]
        )

    def _form(
        self,
        step_id: str,
        schema: vol.Schema,
        values: Mapping[str, Any],
        errors: dict[str, str],
        **placeholders: str,
    ) -> ConfigFlowResult:
        """Show a form, keeping what has been filled in."""
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(schema, values),
            errors=errors,
            description_placeholders={"web_url": WEB_URL, **placeholders},
        )

    def _name_errors(
        self, name: str, current: ConfigEntry | None = None
    ) -> dict[str, str]:
        """Check that a name gives an action name nothing else uses."""
        slug = slugify(name)
        if not slug or slug == "unknown":
            return {CONF_NAME: "invalid_name"}
        if current and slugify(current.data[CONF_NAME]) == slug:
            return {}
        if any(
            slugify(entry.data[CONF_NAME]) == slug
            for entry in self._async_current_entries()
        ) or self.hass.services.has_service(NOTIFY_DOMAIN, slug):
            return {CONF_NAME: "name_in_use"}
        return {}

    async def _key_errors(
        self, api_key: str, current: ConfigEntry | None = None
    ) -> dict[str, str]:
        """Check that no other group has an API key, and that the service knows it."""
        if any(
            entry.data[CONF_API_KEY] == api_key
            for entry in self._async_current_entries()
            if not current or entry.entry_id != current.entry_id
        ):
            return {CONF_API_KEY: "key_in_use"}
        try:
            await async_check_api_key(self.hass, api_key)
        except InvalidApiKey:
            return {CONF_API_KEY: "invalid_auth"}
        except CannotConnect:
            return {"base": "cannot_connect"}
        return {}


def _stripped(user_input: dict[str, Any]) -> dict[str, Any]:
    """Remove the spaces that copying and pasting brings along."""
    return {key: value.strip() for key, value in user_input.items()}
