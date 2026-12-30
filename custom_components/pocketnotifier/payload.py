"""Turns what an automation asks for into what the service accepts."""

from __future__ import annotations

import json
from typing import Any

import voluptuous as vol
from voluptuous.humanize import humanize_error

from homeassistant.components import webhook
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.network import NoURLAvailableError, get_url

from .const import (
    ATTR_ACTIONS,
    ATTR_BODY,
    ATTR_IMAGE,
    ATTR_LABEL,
    ATTR_METHOD,
    ATTR_PRIORITY,
    ATTR_PROGRESS,
    ATTR_TAG,
    ATTR_URL,
    ATTR_WEBHOOK,
    DOMAIN,
    MAX_ACTION_BODY_BYTES,
    MAX_ACTIONS,
    MAX_LABEL_LENGTH,
    MAX_TAG_LENGTH,
    METHODS,
    PRIORITIES,
)


def _priority(value: Any) -> str:
    """Accept the three names, or a boolean where true means urgent."""
    if isinstance(value, bool):
        return "urgent" if value else "normal"
    if isinstance(value, str) and (name := value.strip().lower()) in PRIORITIES:
        return name
    raise vol.Invalid(f"must be one of {', '.join(PRIORITIES)}")


def _action_body(value: Any) -> str:
    """Accept text, or a mapping or list to be sent as JSON."""
    text = json.dumps(value) if isinstance(value, dict | list) else cv.string(value)
    if len(text.encode()) > MAX_ACTION_BODY_BYTES:
        raise vol.Invalid(f"must be at most {MAX_ACTION_BODY_BYTES} bytes")
    return text


def _action_target(action: dict[str, Any]) -> dict[str, Any]:
    """Require exactly one place for a button to go."""
    if (ATTR_URL in action) == (ATTR_WEBHOOK in action):
        raise vol.Invalid("each button needs either a url or a webhook")
    return action


def _without_blanks(value: Any) -> Any:
    """Drop fields left empty, as a template or an untouched form field is."""
    if isinstance(value, dict):
        return {k: v for k, v in value.items() if v is not None and v != ""}
    return value


ACTION_SCHEMA = vol.All(
    _without_blanks,
    vol.Schema(
        {
            vol.Required(ATTR_LABEL): vol.All(
                cv.string, vol.Strip, vol.Length(min=1, max=MAX_LABEL_LENGTH)
            ),
            vol.Optional(ATTR_URL): cv.string,
            vol.Optional(ATTR_WEBHOOK): cv.string,
            vol.Optional(ATTR_METHOD): vol.All(cv.string, vol.Lower, vol.In(METHODS)),
            vol.Optional(ATTR_BODY): _action_body,
        }
    ),
    _action_target,
)

EXTRA_FIELDS = {
    vol.Optional(ATTR_URL): cv.string,
    vol.Optional(ATTR_PRIORITY): _priority,
    vol.Optional(ATTR_IMAGE): cv.string,
    vol.Optional(ATTR_ACTIONS): vol.All(
        cv.ensure_list,
        vol.Length(max=MAX_ACTIONS, msg=f"at most {MAX_ACTIONS} buttons are allowed"),
        [ACTION_SCHEMA],
    ),
    vol.Optional(ATTR_TAG): vol.All(
        cv.string, vol.Strip, vol.Length(max=MAX_TAG_LENGTH)
    ),
    vol.Optional(ATTR_PROGRESS): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
}

# Automations often pass one `data` block to several kinds of phone, so fields
# meant for another notifier are ignored rather than refused.
_EXTRA_SCHEMA = vol.Schema(EXTRA_FIELDS, extra=vol.REMOVE_EXTRA)


def _absolute(hass: HomeAssistant, address: str) -> str:
    """Complete an address that is a path on this Home Assistant."""
    address = address.strip()
    if not address.startswith("/") or address.startswith("//"):
        return address
    try:
        return get_url(hass, prefer_external=True) + address
    except NoURLAvailableError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="no_url",
            translation_placeholders={"path": address.partition("?")[0]},
        ) from err


def _absolute_image(hass: HomeAssistant, address: str) -> str:
    """Complete a picture's address.

    The phones load pictures over plain http from the local network only.
    """
    address = address.strip()
    if not address.startswith("/") or address.startswith("//"):
        return address
    for options in (
        {"prefer_external": True, "require_ssl": True},
        {"allow_external": False, "allow_cloud": False},
    ):
        try:
            return get_url(hass, **options) + address
        except NoURLAvailableError:
            continue
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="no_image_url",
        translation_placeholders={"path": address.partition("?")[0]},
    )


def _build_action(hass: HomeAssistant, action: dict[str, Any]) -> dict[str, Any]:
    """Describe one button the way the service wants it."""
    result = {ATTR_LABEL: action[ATTR_LABEL]}
    if webhook_id := action.get(ATTR_WEBHOOK):
        result[ATTR_URL] = _absolute(hass, webhook.async_generate_path(webhook_id))
        result[ATTR_METHOD] = "post"
    else:
        result[ATTR_URL] = _absolute(hass, action[ATTR_URL])
        result[ATTR_METHOD] = action.get(ATTR_METHOD, "open")
    if ATTR_BODY in action:
        if result[ATTR_METHOD] != "post":
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="body_needs_post"
            )
        result[ATTR_BODY] = action[ATTR_BODY]
    return result


def build_payload(
    hass: HomeAssistant, title: str, message: str, extra: Any
) -> dict[str, Any]:
    """Validate a notification and return the request body for it."""
    try:
        fields = _EXTRA_SCHEMA(
            _without_blanks(extra) if isinstance(extra, dict) else {}
        )
    except vol.Invalid as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_data",
            translation_placeholders={"error": humanize_error(extra, err)},
        ) from err

    if ATTR_PROGRESS in fields and not fields.get(ATTR_TAG):
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="progress_needs_tag"
        )
    if ATTR_URL in fields:
        fields[ATTR_URL] = _absolute(hass, fields[ATTR_URL])
    if ATTR_IMAGE in fields:
        fields[ATTR_IMAGE] = _absolute_image(hass, fields[ATTR_IMAGE])
    if ATTR_ACTIONS in fields:
        fields[ATTR_ACTIONS] = [
            _build_action(hass, action) for action in fields[ATTR_ACTIONS]
        ]
    return {"title": title, "body": message, **fields}
