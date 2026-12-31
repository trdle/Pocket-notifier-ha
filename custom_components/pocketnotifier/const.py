"""Constants for the PocketNotifier integration."""

from typing import Final

DOMAIN: Final = "pocketnotifier"

DATA_HASS_CONFIG: Final = "pocketnotifier_hass_config"

DEFAULT_NAME: Final = "PocketNotifier"

WEB_URL: Final = "https://pocketnotifier.vanmo.se"
API_URL: Final = f"{WEB_URL}/api/notify"
API_KEY_HEADER: Final = "X-Api-Key"

SERVICE_SEND: Final = "send"

ATTR_URL: Final = "url"
ATTR_PRIORITY: Final = "priority"
ATTR_IMAGE: Final = "image"
ATTR_ACTIONS: Final = "actions"
ATTR_TAG: Final = "tag"
ATTR_PROGRESS: Final = "progress"

ATTR_LABEL: Final = "label"
ATTR_METHOD: Final = "method"
ATTR_BODY: Final = "body"
ATTR_WEBHOOK: Final = "webhook"

PRIORITIES: Final = ("quiet", "normal", "urgent")
METHODS: Final = ("open", "get", "post")

# The service's own limits, checked here so that the error names the field.
MAX_ACTIONS: Final = 3
MAX_LABEL_LENGTH: Final = 40
MAX_ACTION_BODY_BYTES: Final = 1000
MAX_TAG_LENGTH: Final = 64
# Longer texts are cut, in UTF-16 units.
MAX_TITLE_LENGTH: Final = 200
MAX_MESSAGE_LENGTH: Final = 2000
