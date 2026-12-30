"""Client for the PocketNotifier service."""

from __future__ import annotations

from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import API_KEY_HEADER, API_URL, DOMAIN

_TIMEOUT = aiohttp.ClientTimeout(total=10)


class InvalidApiKey(HomeAssistantError):
    """The service does not know the API key."""


class CannotConnect(HomeAssistantError):
    """The service could not be reached."""


async def _async_post(
    hass: HomeAssistant, api_key: str, payload: dict[str, Any]
) -> tuple[int, dict[str, Any]]:
    """Post to the service and return the status and the decoded answer."""
    try:
        # A redirect would take the API key along to wherever it points.
        async with async_get_clientsession(hass).post(
            API_URL,
            headers={API_KEY_HEADER: api_key},
            json=payload,
            timeout=_TIMEOUT,
            allow_redirects=False,
        ) as response:
            try:
                answer = await response.json(content_type=None)
            except ValueError:
                answer = None
            return response.status, answer if isinstance(answer, dict) else {}
    except (aiohttp.ClientError, TimeoutError) as err:
        raise CannotConnect(
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={"error": str(err) or type(err).__name__},
        ) from err


async def async_check_api_key(hass: HomeAssistant, api_key: str) -> None:
    """Raise unless the service accepts the API key.

    An empty message is refused with a 400, but only once the key has been
    accepted, so this neither notifies anyone nor counts as a notification.
    """
    status, _ = await _async_post(hass, api_key, {})
    if status == 401:
        raise InvalidApiKey(translation_domain=DOMAIN, translation_key="invalid_auth")
    if status != 400:
        raise CannotConnect(
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={"error": f"HTTP {status}"},
        )


async def async_send(
    hass: HomeAssistant, api_key: str, payload: dict[str, Any]
) -> None:
    """Send a notification."""
    status, answer = await _async_post(hass, api_key, payload)
    if 200 <= status < 300:
        return
    if status == 401:
        raise InvalidApiKey(translation_domain=DOMAIN, translation_key="invalid_auth")
    if status == 429:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="rate_limited"
        )
    raise HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key="refused",
        translation_placeholders={
            "status": str(status),
            "reason": str(answer.get("error") or "no reason given"),
        },
    )
