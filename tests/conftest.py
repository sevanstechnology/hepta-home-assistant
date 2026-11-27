"""Fixtures: a stand-in Hepta server via aioclient_mock."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.hepta.const import CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL, DOMAIN

URL = "http://hepta.local:7777"
SERVER_ID = "0123456789abcdef"
TOKEN = "hpi_abcdefghijkl_" + "x" * 40

STATUS: dict[str, Any] = {
    "server": {"id": SERVER_ID, "name": "Home Media", "version": "0.1.0", "ffmpeg": True, "storage": True},
    "counts": {"movies": 12, "shows": 3, "episodes": 40, "albums": 5, "tracks": 61, "photos": 300},
    "libraries": [{"id": "L1", "name": "Movies", "type": "movies", "scanning": False, "items": 12}],
    "streams": {"active": 1, "converting": 0, "remuxing": 0},
    "players": [
        {"id": "tv0000000001", "name": "Living room TV", "platform": "Fire TV", "user": "Steve", "online": True, "state": "playing",
         "volume": 0.4, "muted": False, "position": 120, "duration": 5400, "positionAt": 1767225600000, "tv": True,
         "media": {"id": "m1", "kind": "movie", "title": "Big Test", "year": 2020, "image": "/api/img/m1/poster", "duration": 5400, "playable": True}},
        {"id": "web000000002", "name": "Chrome on Windows", "platform": "Web", "user": "Steve", "online": False, "state": "off",
         "volume": None, "muted": False, "position": 0, "duration": 0, "positionAt": None, "tv": False, "media": None},
    ],
    "agents": [{"id": "A1", "name": "QNAP", "online": True, "lastSeen": 1, "status": "Up to date"}],
    "users": 2,
}
BROWSE_ROOT = {"id": "", "title": "Home Media", "children": [{"id": "lib:L1", "kind": "library", "libraryType": "movies", "title": "Movies", "expandable": True, "playable": False, "image": "/api/img/m1/poster"}]}
BROWSE_LIB = {"id": "lib:L1", "title": "Movies", "kind": "library", "libraryType": "movies",
              "children": [{"id": "m1", "kind": "movie", "title": "Big Test", "image": "/api/img/m1/poster", "playable": True, "expandable": False}]}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: Any) -> None:
    """Load custom_components/hepta."""


@pytest.fixture
def hepta(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """A Hepta server that answers everything."""
    aioclient_mock.get(f"{URL}/api/integrations/discover", json={"serverId": SERVER_ID, "name": "Home Media", "version": "0.1.0", "product": "hepta"})
    aioclient_mock.post(f"{URL}/api/integrations/register", json={"id": "link1", "code": "ABC234", "pollKey": "k" * 24, "serverId": SERVER_ID})
    aioclient_mock.post(f"{URL}/api/integrations/poll", json={"claimed": True, "token": TOKEN, "serverId": SERVER_ID, "name": "Home Media"})
    aioclient_mock.get(f"{URL}/api/ha/info", json={"serverId": SERVER_ID, "name": "Home Media", "version": "0.1.0"})
    aioclient_mock.get(f"{URL}/api/ha/status", json=STATUS)
    aioclient_mock.post(f"{URL}/api/ha/players/tv0000000001/command", json={"ok": True})
    aioclient_mock.post(f"{URL}/api/ha/players/web000000002/command", status=404, json={"error": "That player is not online"})
    aioclient_mock.get(f"{URL}/api/ha/browse?id=lib:L1", json=BROWSE_LIB)
    aioclient_mock.get(f"{URL}/api/ha/browse", json=BROWSE_ROOT)
    aioclient_mock.get(f"{URL}/api/ha/media/m1/stream", json={"id": "m1", "url": "/api/file/m1?st=abc", "mime": "video/mp4"})
    aioclient_mock.post(f"{URL}/api/ha/scan", json={"ok": True})
    aioclient_mock.get(f"{URL}/api/img/m1/poster", content=b"\xff\xd8jpeg", headers={"content-type": "image/jpeg"})
    return aioclient_mock


@pytest.fixture
def entry() -> MockConfigEntry:
    """A configured Hepta server."""
    return MockConfigEntry(domain=DOMAIN, title="Home Media", unique_id=SERVER_ID,
                           data={CONF_URL: URL, CONF_TOKEN: TOKEN, CONF_VERIFY_SSL: True})
