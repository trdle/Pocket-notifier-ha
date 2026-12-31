"""Tests for setup."""

import pytest

from custom_components.pocketnotifier.const import API_URL, DOMAIN
from homeassistant.data_entry_flow import FlowResultType

REFUSED_EMPTY_MESSAGE = {"status": 400, "json": {"error": "title or body required"}}


async def start(hass, name="Kitchen", key=" pn_new "):
    """Fill in the first form."""
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert flow["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"name": name, "api_key": key}
    )
    await hass.async_block_till_done()
    return result


async def test_add(hass, aioclient_mock) -> None:
    aioclient_mock.post(API_URL, **REFUSED_EMPTY_MESSAGE)
    result = await start(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"name": "Kitchen", "api_key": "pn_new"}
    assert aioclient_mock.mock_calls[0][2] == {}
    assert hass.services.has_service("notify", "kitchen")


@pytest.mark.parametrize(
    ("status", "errors"),
    [(401, {"api_key": "invalid_auth"}), (503, {"base": "cannot_connect"})],
)
async def test_key_not_accepted(hass, aioclient_mock, status, errors) -> None:
    aioclient_mock.post(API_URL, status=status)
    result = await start(hass)
    assert result["errors"] == errors
    aioclient_mock.clear_requests()
    aioclient_mock.post(API_URL, **REFUSED_EMPTY_MESSAGE)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "Kitchen", "api_key": "pn_new"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(
    ("name", "error"),
    [("!!!", "invalid_name"), ("", "invalid_name"), ("living room", "name_in_use")],
)
async def test_bad_name(hass, entry, name, error) -> None:
    result = await start(hass, name)
    assert result["errors"] == {"name": error}


async def test_reconfigure_renames_the_action(hass, entry, aioclient_mock) -> None:
    aioclient_mock.post(API_URL, **REFUSED_EMPTY_MESSAGE)
    flow = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"name": "Hall", "api_key": "pn_new"}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.title == "Hall"
    assert entry.data == {"name": "Hall", "api_key": "pn_new"}
    assert hass.services.has_service("notify", "hall")
    assert not hass.services.has_service("notify", "living_room")


async def test_reauth(hass, entry, aioclient_mock) -> None:
    aioclient_mock.post(API_URL, **REFUSED_EMPTY_MESSAGE)
    flow = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"api_key": "pn_new"}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.data == {"name": "Living Room", "api_key": "pn_new"}
    assert hass.services.has_service("notify", "living_room")


async def test_key_of_another_group(hass, entry, aioclient_mock) -> None:
    aioclient_mock.post(API_URL, **REFUSED_EMPTY_MESSAGE)
    result = await start(hass, key="pn_test")
    assert result["errors"] == {"api_key": "key_in_use"}
    flow = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"name": "Hall", "api_key": "pn_test"}
    )
    assert result["reason"] == "reconfigure_successful"
