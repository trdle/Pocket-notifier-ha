"""Tests for sending."""

import pytest
import voluptuous as vol

from custom_components.pocketnotifier.const import API_URL, DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import translation

ENTITY = "notify.living_room"


async def legacy(hass: HomeAssistant, data=None, **fields) -> None:
    """Call notify.living_room."""
    call = {"message": "Hi", **fields}
    if data is not None:
        call["data"] = data
    await hass.services.async_call("notify", "living_room", call, blocking=True)


async def send(hass: HomeAssistant, **fields) -> None:
    """Call pocketnotifier.send."""
    await hass.services.async_call(
        DOMAIN, "send", {"entity_id": ENTITY, **fields}, blocking=True
    )


def sent(service) -> dict:
    """Return the only request made."""
    assert service.call_count == 1
    _, _, body, headers = service.mock_calls[0]
    assert headers["X-Api-Key"] == "pn_test"
    return body


async def test_plain_message(hass, entry, service) -> None:
    await legacy(hass)
    assert sent(service) == {"title": "Home Assistant", "body": "Hi"}


async def test_version_1_fields(hass, entry, service) -> None:
    await legacy(
        hass, {"url": "https://a.se", "priority": True, "channel": "x"}, title="T"
    )
    assert sent(service) == {
        "title": "T",
        "body": "Hi",
        "url": "https://a.se",
        "priority": "urgent",
    }


async def test_blank_fields_are_left_out(hass, entry, service) -> None:
    await legacy(hass, {"url": "", "priority": None, "image": "", "progress": ""})
    assert sent(service) == {"title": "Home Assistant", "body": "Hi"}


@pytest.mark.parametrize("call", ["legacy", "send"])
async def test_everything(hass, entry, service, call) -> None:
    hass.config.external_url = "https://home.example"
    fields = {
        "url": "/lovelace/cameras",
        "image": "/api/camera_proxy/camera.door?token=1",
        "actions": [
            {"label": "Unlock", "webhook": "unlock", "body": {"door": 1}},
            {"label": "Open", "url": "/lovelace/0"},
            {"label": "Ping", "url": "http://10.0.0.2/x", "method": "GET"},
        ],
        "tag": "door",
        "progress": "40",
    }
    if call == "legacy":
        await legacy(hass, fields, title="T")
    else:
        await send(hass, title="T", message="Hi", **fields)
    assert sent(service) == {
        "title": "T",
        "body": "Hi",
        "url": "https://home.example/lovelace/cameras",
        "image": "https://home.example/api/camera_proxy/camera.door?token=1",
        "actions": [
            {
                "label": "Unlock",
                "url": "https://home.example/api/webhook/unlock",
                "method": "post",
                "body": '{"door": 1}',
            },
            {
                "label": "Open",
                "url": "https://home.example/lovelace/0",
                "method": "open",
            },
            {"label": "Ping", "url": "http://10.0.0.2/x", "method": "get"},
        ],
        "tag": "door",
        "progress": 40.0,
    }


async def test_local_address_only(hass, entry, service) -> None:
    hass.config.internal_url = "http://192.168.1.5:8123"
    await send(
        hass,
        message="Hi",
        image="/local/a.png",
        actions=[{"label": "Go", "webhook": "go"}],
    )
    payload = sent(service)
    assert payload["actions"][0]["url"] == "http://192.168.1.5:8123/api/webhook/go"
    assert payload["image"] == "http://192.168.1.5:8123/local/a.png"


async def test_picture_never_from_a_public_http_address(hass, entry, service) -> None:
    hass.config.external_url = "http://home.example:8123"
    hass.config.internal_url = "http://192.168.1.5:8123"
    await send(hass, message="Hi", image="/local/a.png")
    assert sent(service)["image"] == "http://192.168.1.5:8123/local/a.png"


async def test_picture_without_any_address(hass, entry, service) -> None:
    hass.config.internal_url = None
    hass.config.external_url = "http://home.example:8123"
    hass.config.api = None
    with pytest.raises(ServiceValidationError) as err:
        await send(hass, message="Hi", image="/local/a.png")
    assert err.value.translation_key == "no_image_url"


@pytest.mark.parametrize(
    ("data", "key"),
    [
        ({"priority": "loud"}, "invalid_data"),
        ({"progress": 101, "tag": "a"}, "invalid_data"),
        ({"progress": 10}, "progress_needs_tag"),
        ({"actions": [{"label": "A", "url": "https://a.se"}] * 4}, "invalid_data"),
        ({"actions": [{"label": "A"}]}, "invalid_data"),
        (
            {"actions": [{"label": "A", "url": "https://a.se", "webhook": "b"}]},
            "invalid_data",
        ),
        (
            {"actions": [{"label": "A", "url": "https://a.se", "body": "b"}]},
            "body_needs_post",
        ),
    ],
)
async def test_mistakes_are_caught(hass, entry, service, data, key) -> None:
    with pytest.raises(ServiceValidationError) as err:
        await legacy(hass, data)
    assert err.value.translation_key == key
    assert service.call_count == 0
    with pytest.raises((ServiceValidationError, vol.Invalid)):
        await send(hass, message="Hi", **data)


async def test_title_or_message_required(hass, entry, service) -> None:
    await send(hass, title="Only a title")
    assert sent(service) == {"title": "Only a title", "body": ""}
    with pytest.raises(ServiceValidationError):
        await send(hass, priority="quiet")


async def test_send_message_entity(hass, entry, service) -> None:
    await hass.services.async_call(
        "notify", "send_message", {"entity_id": ENTITY, "message": "Hi"}, blocking=True
    )
    assert sent(service) == {"title": "Home Assistant", "body": "Hi"}
    assert hass.states.get(ENTITY).state != "unknown"


async def test_rejected_key_asks_for_a_new_one(hass, entry, aioclient_mock) -> None:
    aioclient_mock.post(API_URL, status=401)
    with pytest.raises(HomeAssistantError):
        await legacy(hass)
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert [f["step_id"] for f in flows] == ["reauth_confirm"]


async def test_refusal_gives_the_reason(hass, entry, aioclient_mock) -> None:
    aioclient_mock.post(API_URL, status=402, json={"error": "Free plan limit reached"})
    await translation.async_load_integrations(hass, {DOMAIN})
    with pytest.raises(HomeAssistantError, match="402.*Free plan limit reached"):
        await legacy(hass)


async def test_unreachable(hass, entry, aioclient_mock) -> None:
    aioclient_mock.post(API_URL, exc=TimeoutError)
    with pytest.raises(HomeAssistantError) as err:
        await legacy(hass)
    assert err.value.translation_key == "cannot_connect"


async def test_removing_a_group_removes_its_action(hass, entry) -> None:
    assert hass.services.has_service("notify", "living_room")
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not hass.services.has_service("notify", "living_room")
    assert hass.states.get(ENTITY) is None
