"""Shared fixtures."""

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.pocketnotifier.const import API_URL, DOMAIN
from homeassistant.core import HomeAssistant


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration under test."""


@pytest.fixture
def service(aioclient_mock):
    """Answer as the service does when it accepts a notification."""
    aioclient_mock.post(API_URL, json={"id": "1", "recipients": 1})
    return aioclient_mock


@pytest.fixture
async def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Set up one group."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Living Room",
        data={"name": "Living Room", "api_key": "pn_test"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
