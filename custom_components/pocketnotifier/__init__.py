"""The PocketNotifier integration.

Each config entry is one notification group: an API key and a name. It is
offered both as the legacy ``notify.<name>`` action, whose ``data`` block carries
the extra fields, and as a notify entity, which ``notify.send_message`` and
``pocketnotifier.send`` target.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import voluptuous as vol

from homeassistant.components.notify import (
    ATTR_MESSAGE,
    ATTR_TITLE,
    DOMAIN as NOTIFY_DOMAIN,
    BaseNotificationService,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, CONF_NAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, discovery, service
from homeassistant.helpers.typing import ConfigType

from .api import InvalidApiKey, async_send
from .const import DATA_HASS_CONFIG, DOMAIN, SERVICE_SEND
from .payload import EXTRA_FIELDS, build_payload, or_blank

PLATFORMS = [Platform.NOTIFY]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SEND_FIELDS = {
    field: or_blank(validator)
    for field, validator in {
        vol.Optional(ATTR_TITLE): cv.string,
        vol.Optional(ATTR_MESSAGE): cv.string,
        **EXTRA_FIELDS,
    }.items()
}


@dataclass
class PocketNotifierData:
    """What a loaded config entry holds."""

    notify_service: BaseNotificationService | None = None


type PocketNotifierConfigEntry = ConfigEntry[PocketNotifierData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the PocketNotifier component."""
    hass.data[DATA_HASS_CONFIG] = config
    service.async_register_platform_entity_service(
        hass,
        DOMAIN,
        SERVICE_SEND,
        entity_domain=NOTIFY_DOMAIN,
        schema=SEND_FIELDS,
        func="async_send",
    )
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: PocketNotifierConfigEntry
) -> bool:
    """Set up PocketNotifier from a config entry."""
    entry.runtime_data = PocketNotifierData()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    hass.async_create_task(
        discovery.async_load_platform(
            hass,
            Platform.NOTIFY,
            DOMAIN,
            {CONF_NAME: entry.data[CONF_NAME], "entry_id": entry.entry_id},
            hass.data[DATA_HASS_CONFIG],
        )
    )
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: PocketNotifierConfigEntry
) -> bool:
    """Unload a config entry."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    if notify_service := entry.runtime_data.notify_service:
        await notify_service.async_unregister_services()
    return True


async def async_notify(
    hass: HomeAssistant,
    entry: PocketNotifierConfigEntry,
    title: str,
    message: str,
    extra: Any = None,
) -> None:
    """Send a notification through a group."""
    payload = build_payload(hass, title, message, extra)
    try:
        await async_send(hass, entry.data[CONF_API_KEY], payload)
    except InvalidApiKey:
        entry.async_start_reauth(hass)
        raise
