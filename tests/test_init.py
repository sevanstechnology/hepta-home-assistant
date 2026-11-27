"""Entities, commands, media browsing, media source, artwork and diagnostics."""

from __future__ import annotations

from http import HTTPStatus

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.components.media_player import (
    ATTR_MEDIA_CONTENT_ID,
    ATTR_MEDIA_CONTENT_TYPE,
    ATTR_MEDIA_SEEK_POSITION,
    ATTR_MEDIA_TITLE,
    ATTR_MEDIA_VOLUME_LEVEL,
    DOMAIN as MP_DOMAIN,
    SERVICE_PLAY_MEDIA,
)
from homeassistant.components.media_source import async_browse_media, async_resolve_media
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, SERVICE_MEDIA_PAUSE, SERVICE_MEDIA_SEEK, SERVICE_VOLUME_SET, STATE_OFF, STATE_ON, STATE_PLAYING
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component

from custom_components.hepta.const import DOMAIN
from custom_components.hepta.diagnostics import async_get_config_entry_diagnostics

from .conftest import SERVER_ID, TOKEN, URL

TV = "media_player.living_room_tv"


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Set up the integration."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def commands(mock: AiohttpClientMocker) -> list[dict]:
    """Commands sent to Hepta players."""
    return [c[2] for c in mock.mock_calls if "/command" in str(c[1])]


async def test_entities(hass: HomeAssistant, hepta: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """Players, sensors and binary sensors."""
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    tv = hass.states.get(TV)
    assert tv.state == STATE_PLAYING
    assert tv.attributes[ATTR_MEDIA_TITLE] == "Big Test"
    assert tv.attributes[ATTR_MEDIA_VOLUME_LEVEL] == 0.4
    assert tv.attributes["media_position"] == 120
    assert tv.attributes["entity_picture"].startswith("/api/media_player_proxy/")
    assert hass.states.get("media_player.chrome_on_windows").state == STATE_OFF
    assert hass.states.get("sensor.home_media_movies").state == "12"
    assert hass.states.get("sensor.home_media_playing_now").state == "1"
    assert hass.states.get("binary_sensor.home_media_hepta_sync_qnap").state == STATE_ON
    devices = dr.async_get(hass)
    server = devices.async_get_device(identifiers={(DOMAIN, SERVER_ID)})
    assert server.manufacturer == "Sevans Technology"
    assert devices.async_get_device(identifiers={(DOMAIN, f"{SERVER_ID}_tv0000000001")}).via_device_id == server.id


async def test_commands(hass: HomeAssistant, hepta: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """Pause, seek, volume and play a title."""
    await setup(hass, entry)
    await hass.services.async_call(MP_DOMAIN, SERVICE_MEDIA_PAUSE, {ATTR_ENTITY_ID: TV}, blocking=True)
    assert hass.states.get(TV).state == "paused"
    await hass.services.async_call(MP_DOMAIN, SERVICE_MEDIA_SEEK, {ATTR_ENTITY_ID: TV, ATTR_MEDIA_SEEK_POSITION: 300}, blocking=True)
    await hass.services.async_call(MP_DOMAIN, SERVICE_VOLUME_SET, {ATTR_ENTITY_ID: TV, ATTR_MEDIA_VOLUME_LEVEL: 0.2}, blocking=True)
    await hass.services.async_call(MP_DOMAIN, SERVICE_PLAY_MEDIA, {ATTR_ENTITY_ID: TV, ATTR_MEDIA_CONTENT_TYPE: "movie", ATTR_MEDIA_CONTENT_ID: "m1"}, blocking=True)
    await hass.services.async_call(MP_DOMAIN, SERVICE_PLAY_MEDIA,
                                   {ATTR_ENTITY_ID: TV, ATTR_MEDIA_CONTENT_TYPE: "movie", ATTR_MEDIA_CONTENT_ID: f"media-source://hepta/{entry.entry_id}/m1"}, blocking=True)
    assert commands(hepta) == [
        {"command": "pause"}, {"command": "seek", "position": 300}, {"command": "volume", "level": 0.2},
        {"command": "play_media", "itemId": "m1"}, {"command": "play_media", "itemId": "m1"},
    ]
    with pytest.raises(HomeAssistantError, match="not open"):
        await hass.services.async_call(MP_DOMAIN, SERVICE_PLAY_MEDIA,
                                       {ATTR_ENTITY_ID: "media_player.chrome_on_windows", ATTR_MEDIA_CONTENT_TYPE: "movie", ATTR_MEDIA_CONTENT_ID: "m1"}, blocking=True)
    with pytest.raises(HomeAssistantError, match="Hepta library"):
        await hass.services.async_call(MP_DOMAIN, SERVICE_PLAY_MEDIA,
                                       {ATTR_ENTITY_ID: TV, ATTR_MEDIA_CONTENT_TYPE: "music", ATTR_MEDIA_CONTENT_ID: "media-source://radio_browser/abc"}, blocking=True)


async def test_scan_button(hass: HomeAssistant, hepta: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """The button starts a scan."""
    await setup(hass, entry)
    await hass.services.async_call("button", "press", {ATTR_ENTITY_ID: "button.home_media_scan_libraries"}, blocking=True)
    assert any(str(c[1]).endswith("/api/ha/scan") for c in hepta.mock_calls)


async def test_browse_and_media_source(hass: HomeAssistant, hepta: AiohttpClientMocker, entry: MockConfigEntry, hass_ws_client) -> None:
    """Browse from the player and from the Media panel; resolve a stream for another speaker/TV."""
    assert await async_setup_component(hass, "media_source", {})
    await setup(hass, entry)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "media_player/browse_media", "entity_id": TV})
    root = (await client.receive_json())["result"]
    assert root["children"][0]["title"] == "Movies"
    assert root["children"][0]["thumbnail"].startswith(f"/api/hepta/{entry.entry_id}/image/m1/poster?authSig=")
    await client.send_json({"id": 2, "type": "media_player/browse_media", "entity_id": TV, "media_content_type": "library", "media_content_id": "lib:L1"})
    lib = (await client.receive_json())["result"]
    assert lib["children"][0]["media_content_id"] == "m1" and lib["children"][0]["can_play"]

    src = await async_browse_media(hass, "media-source://hepta")
    assert src.title.startswith("Hepta")
    assert src.children[0].media_content_id == f"media-source://hepta/{entry.entry_id}/lib:L1"
    lib2 = await async_browse_media(hass, src.children[0].media_content_id)
    assert lib2.children[0].can_play
    play = await async_resolve_media(hass, lib2.children[0].media_content_id, None)
    assert play.url == f"{URL}/api/file/m1?st=abc"
    assert play.mime_type == "video/mp4"


async def test_artwork_proxy(hass: HomeAssistant, hepta: AiohttpClientMocker, entry: MockConfigEntry, hass_client) -> None:
    """Artwork is fetched with the token and served to the signed-in user."""
    await setup(hass, entry)
    client = await hass_client()
    r = await client.get(f"/api/hepta/{entry.entry_id}/image/m1/poster")
    assert r.status == HTTPStatus.OK
    assert await r.read() == b"\xff\xd8jpeg"
    assert (await client.get(f"/api/hepta/{entry.entry_id}/image/m1/secret")).status == HTTPStatus.NOT_FOUND
    assert (await client.get("/api/hepta/nope/image/m1/poster")).status == HTTPStatus.NOT_FOUND
    image_calls = [c for c in hepta.mock_calls if "/api/img/" in str(c[1])]
    assert image_calls and image_calls[0][3]["authorization"] == f"Bearer {TOKEN}"


async def test_unlinked_starts_reauth(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """A 401 from Hepta asks the user to link again."""
    aioclient_mock.get(f"{URL}/api/ha/status", status=401, json={"error": "A Hepta integration token is required"})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert flows and flows[0]["context"]["source"] == "reauth"


async def test_offline_retries(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """Server down: Home Assistant retries later."""
    aioclient_mock.get(f"{URL}/api/ha/status", status=502, json={"error": "Bad gateway"})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_diagnostics(hass: HomeAssistant, hepta: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """No token or names in diagnostics."""
    await setup(hass, entry)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    text = str(diag)
    assert TOKEN not in text and "Steve" not in text
    assert diag["status"]["counts"]["movies"] == 12


async def test_unload(hass: HomeAssistant, hepta: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """Unload cleanly."""
    await setup(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
