"""PocketNotifier platform for the notify component."""

from __future__ import annotations

from typing import Any

from homeassistant.components.notify import (
    ATTR_DATA,
    ATTR_TITLE,
    ATTR_TITLE_DEFAULT,
    BaseNotificationService,
    NotifyEntity,
    NotifyEntityFeature,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from . import PocketNotifierConfigEntry, async_notify
from .const import DOMAIN, WEB_URL

PARALLEL_UPDATES = 0


async def async_get_service(
    hass: HomeAssistant,
    config: ConfigType,
    discovery_info: DiscoveryInfoType | None = None,
) -> PocketNotifierNotificationService | None:
    """Get the PocketNotifier notification service."""
    if discovery_info is None:
        return None
    entry: PocketNotifierConfigEntry | None = hass.config_entries.async_get_entry(
        discovery_info["entry_id"]
    )
    if entry is None:
        return None
    notify_service = PocketNotifierNotificationService(entry)
    entry.runtime_data.notify_service = notify_service
    return notify_service


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PocketNotifierConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the notify entity."""
    async_add_entities([PocketNotifierEntity(entry)])


class PocketNotifierNotificationService(BaseNotificationService):
    """The ``notify.<name>`` action of a group."""

    def __init__(self, entry: PocketNotifierConfigEntry) -> None:
        """Initialize the service."""
        self._entry = entry

    async def async_send_message(self, message: str = "", **kwargs: Any) -> None:
        """Send a notification."""
        await async_notify(
            self.hass,
            self._entry,
            kwargs.get(ATTR_TITLE) or ATTR_TITLE_DEFAULT,
            message,
            kwargs.get(ATTR_DATA),
        )


class PocketNotifierEntity(NotifyEntity):
    """The notify entity of a group."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_translation_key = "group"
    _attr_supported_features = NotifyEntityFeature.TITLE

    def __init__(self, entry: PocketNotifierConfigEntry) -> None:
        """Initialize the entity."""
        self._entry = entry
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            entry_type=DeviceEntryType.SERVICE,
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.data[CONF_NAME],
            manufacturer="PocketNotifier",
            configuration_url=WEB_URL,
        )

    async def async_send_message(
        self, message: str, title: str | None = None, extra: Any = None
    ) -> None:
        """Send a notification."""
        if title is None:
            title = ATTR_TITLE_DEFAULT
        await async_notify(self.hass, self._entry, title, message, extra)

    async def async_send(
        self, title: str | None = None, message: str | None = None, **extra: Any
    ) -> None:
        """Send a notification from pocketnotifier.send."""
        title, message = title or "", message or ""
        if not title and not message:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="nothing_to_send"
            )
        # Goes through the base class, which records when it was last used.
        await self._async_send_message(message=message, title=title, extra=extra)
