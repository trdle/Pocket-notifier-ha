"""Turns what an automation asks for into what the service accepts."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from ipaddress import ip_address, ip_network
import json
import logging
from typing import Any

import voluptuous as vol
from voluptuous.humanize import humanize_error
from yarl import URL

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
    MAX_MESSAGE_LENGTH,
    MAX_TAG_LENGTH,
    MAX_TITLE_LENGTH,
    METHODS,
    PRIORITIES,
)

_LOGGER = logging.getLogger(__name__)

_CARRIER_NAT = ip_network("100.64.0.0/10")


def _priority(value: Any) -> str:
    """Accept the three names, or a boolean where true means urgent."""
    if isinstance(value, bool):
        return "urgent" if value else "normal"
    if isinstance(value, str) and (name := value.strip().lower()) in PRIORITIES:
        return name
    raise vol.Invalid(f"must be one of {', '.join(PRIORITIES)}")


def _action_body(value: Any) -> str:
    """Accept text, or a mapping or list to be sent as JSON."""
    text = (
        json.dumps(value, default=str)
        if isinstance(value, dict | list)
        else cv.string(value)
    )
    if len(text.encode()) > MAX_ACTION_BODY_BYTES:
        raise vol.Invalid(f"must be at most {MAX_ACTION_BODY_BYTES} bytes")
    return text


def _action_target(action: dict[str, Any]) -> dict[str, Any]:
    """Require exactly one place for a button to go."""
    if (ATTR_URL in action) == (ATTR_WEBHOOK in action):
        raise vol.Invalid("each button needs either a url or a webhook")
    return action


def _is_blank(value: Any) -> bool:
    """Tell whether a field was left empty, as a template or a form can leave it."""
    return value is None or (isinstance(value, str) and not value.strip())


def _without_blanks(value: Any) -> Any:
    """Drop fields left empty."""
    if isinstance(value, dict):
        return {k: v for k, v in value.items() if not _is_blank(v)}
    return value


def or_blank(validator: Callable[[Any], Any]) -> Callable[[Any], Any]:
    """Let a field be empty, which means the same as leaving it out."""
    schema = vol.Schema(validator)
    return lambda value: None if _is_blank(value) else schema(value)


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


def _is_path(address: str) -> bool:
    """Tell whether an address is a path on this Home Assistant."""
    return address.startswith("/") and not address.startswith("//")


def _absolute(hass: HomeAssistant, address: str) -> str:
    """Complete an address that is a path on this Home Assistant."""
    address = address.strip()
    if not _is_path(address):
        return address
    try:
        return get_url(hass, prefer_external=True) + address
    except NoURLAvailableError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="no_url",
            translation_placeholders={"path": address.partition("?")[0]},
        ) from err


def _is_local(host: str) -> bool:
    """Tell whether a host is one the phones take to be on the local network."""
    try:
        address = ip_address(host)
    except ValueError:
        host = host.lower().removesuffix(".")
        return host.endswith(".local") or (
            "." not in host and host != "" and not host[0].isdigit()
        )
    address = getattr(address, "ipv4_mapped", None) or address
    return address.is_private or (address.version == 4 and address in _CARRIER_NAT)


def _app_can_reach(address: str) -> bool:
    """Tell whether the apps accept an address they load or call themselves.

    They use plain http on the local network only, so a name such as
    homeassistant.lan needs https.
    """
    try:
        url = URL(address)
    except ValueError:
        return False
    if not url.host:
        return False
    return url.scheme == "https" or (url.scheme == "http" and _is_local(url.host))


def _own_addresses(hass: HomeAssistant) -> Iterator[str]:
    """Go through the addresses of this Home Assistant, the best one first."""
    for options in (
        {"prefer_external": True, "require_ssl": True},
        {"allow_external": False, "allow_cloud": False},
    ):
        try:
            yield get_url(hass, **options)
        except NoURLAvailableError:
            continue
    api = hass.config.api
    if api and api.local_ip and not api.use_ssl:
        yield str(URL.build(scheme="http", host=api.local_ip, port=api.port))


def _for_app(hass: HomeAssistant, address: str) -> str | None:
    """Complete an address for the app itself, or return None if it has no use."""
    address = address.strip()
    if not _is_path(address):
        return address if _app_can_reach(address) else None
    return next(
        (base + address for base in _own_addresses(hass) if _app_can_reach(base)),
        None,
    )


def _build_image(hass: HomeAssistant, address: str) -> str | None:
    """Complete a picture's address.

    A message matters more than its picture, so one that no phone could load is
    left out instead of stopping the message.
    """
    if (complete := _for_app(hass, address)) is None:
        _LOGGER.warning(
            "Sent without the picture %s, which the phone cannot load. Use an https"
            " address, or an http address with an IP address or a .local name. For a"
            " picture on this Home Assistant, set such an address under Settings >"
            " System > Network",
            # What follows may be an access token.
            address.partition("?")[0],
        )
    return complete


def _truncated(text: str, limit: int) -> str:
    """Cut a text where the service would, which counts in UTF-16 units."""
    return text.encode("utf-16-le", "replace")[: limit * 2].decode(
        "utf-16-le", "ignore"
    )


def _build_action(hass: HomeAssistant, action: dict[str, Any]) -> dict[str, Any]:
    """Describe one button the way the service wants it."""
    result = {ATTR_LABEL: action[ATTR_LABEL]}
    if webhook_id := action.get(ATTR_WEBHOOK):
        address = webhook.async_generate_path(webhook_id)
        result[ATTR_METHOD] = "post"
    else:
        address = action[ATTR_URL]
        result[ATTR_METHOD] = action.get(ATTR_METHOD, "open")
    # The app calls it itself, except for one that opens in the browser.
    called = result[ATTR_METHOD] != "open"
    result[ATTR_URL] = (called and _for_app(hass, address)) or _absolute(hass, address)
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
    image = fields.pop(ATTR_IMAGE, None)
    if image and (image := _build_image(hass, image)):
        fields[ATTR_IMAGE] = image
    if ATTR_ACTIONS in fields:
        fields[ATTR_ACTIONS] = [
            _build_action(hass, action) for action in fields[ATTR_ACTIONS]
        ]
    return {
        "title": _truncated(title, MAX_TITLE_LENGTH),
        "body": _truncated(message, MAX_MESSAGE_LENGTH),
        **fields,
    }
