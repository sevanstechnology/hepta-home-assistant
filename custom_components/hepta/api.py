"""Client for the Hepta server API.

Deliberately free of Home Assistant imports so it can be used and tested on its own.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

import aiohttp
from yarl import URL

IMAGE_PATH = re.compile(r"^/api/img/([\w-]{1,40})/(poster|backdrop|thumb)$")


class HeptaError(Exception):
    """Base error."""


class HeptaConnectionError(HeptaError):
    """The server could not be reached."""


class HeptaAuthError(HeptaError):
    """The token was not accepted."""


class HeptaNotFoundError(HeptaError):
    """The thing asked for does not exist (or the player is offline)."""


APP_PAGES = {"admin", "signage", "control", "link", "api", "index.html"}


def normalize_url(url: str) -> str:
    """Turn what people paste ("192.168.1.20:7777", "https://x/admin/#/") into a base URL."""
    url = url.strip()
    if "://" not in url:
        url = f"http://{url}"
    parsed = URL(url)
    if not parsed.host:
        raise ValueError("No host in URL")
    # Keep the path: a Hepta Cloud portal lives under one (https://app.hepta.stream/cloud/<site>,
    # https://my.hepta.stream/<name>). Drop a page of the app that was pasted with it.
    parts = [p for p in parsed.path.split("/") if p]
    for i, p in enumerate(parts):
        if p.lower() in APP_PAGES:
            parts = parts[:i]
            break
    path = "/" + "/".join(parts)
    return str(parsed.with_path(path).with_query(None).with_fragment(None)).rstrip("/")


class HeptaClient:
    """Talks to one Hepta server."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        url: str,
        token: str | None = None,
        verify_ssl: bool = True,
        timeout: float = 15,
    ) -> None:
        """Initialize."""
        self._session = session
        self.url = url.rstrip("/")
        self.last_url = ""
        self._token = token
        self._verify_ssl = verify_ssl
        self._timeout = timeout

    def absolute(self, path: str) -> str:
        """Full URL for a server path."""
        return f"{self.url}{path}"

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, str] | None = None,
        auth: bool = True,
        raw: bool = False,
    ) -> Any:
        headers = {"accept": "application/json"}
        if auth and self._token:
            headers["authorization"] = f"Bearer {self._token}"
        kwargs: dict[str, Any] = {"headers": headers}
        if json is not None:
            kwargs["json"] = json
        if params:
            kwargs["params"] = params
        if not self._verify_ssl:
            kwargs["ssl"] = False
        try:
            async with asyncio.timeout(self._timeout):
                resp = await self._session.request(method, self.absolute(path), **kwargs)
                self.last_url = str(resp.url)
                if raw and resp.status < 400:
                    return await resp.read(), resp.content_type
                try:
                    data = await resp.json(content_type=None)
                except ValueError as err:
                    raise HeptaError(f"Unexpected reply from {path}") from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise HeptaConnectionError(f"Cannot reach Hepta at {self.url}: {err}") from err
        message = data.get("error") if isinstance(data, dict) else None
        if resp.status == 401:
            raise HeptaAuthError(message or "Not authorized")
        if resp.status == 404:
            raise HeptaNotFoundError(message or "Not found")
        if resp.status >= 400:
            raise HeptaError(message or f"Hepta returned {resp.status}")
        return data

    # Pairing (no token needed)
    async def discover(self) -> dict[str, Any]:
        """Identify the server: {serverId, name, version, product}."""
        data = await self._request("GET", "/api/integrations/discover", auth=False)
        # A short address (my.hepta.stream/<name>) forwards to the portal: keep talking to where it went.
        end = "/api/integrations/discover"
        final = getattr(self, "last_url", "") or ""
        if final.split("?")[0].endswith(end):
            self.url = final.split("?")[0][: -len(end)].rstrip("/")
        return data

    async def register(self, name: str) -> dict[str, Any]:
        """Ask for a link code: {id, code, pollKey}."""
        return await self._request(
            "POST", "/api/integrations/register", json={"name": name, "kind": "homeassistant"}, auth=False
        )

    async def poll(self, link_id: str, poll_key: str) -> dict[str, Any]:
        """Check whether the code was entered: {claimed, token?}."""
        return await self._request(
            "POST", "/api/integrations/poll", json={"id": link_id, "pollKey": poll_key}, auth=False
        )

    # With a token
    async def info(self) -> dict[str, Any]:
        """Server id and name, checks the token."""
        return await self._request("GET", "/api/ha/info")

    async def status(self) -> dict[str, Any]:
        """Everything the entities show."""
        return await self._request("GET", "/api/ha/status")

    async def command(self, player_id: str, command: str, **args: Any) -> dict[str, Any]:
        """Send a command (play, pause, seek, play_media...) to a Hepta app or TV."""
        return await self._request(
            "POST", f"/api/ha/players/{player_id}/command", json={"command": command, **args}
        )

    async def browse(self, node: str | None = None) -> dict[str, Any]:
        """Libraries (no node), a library ("lib:<id>"), or a show/album."""
        return await self._request("GET", "/api/ha/browse", params={"id": node} if node else None)

    async def stream(self, item_id: str) -> dict[str, Any]:
        """A playable URL (path with a 12-hour stream token) and its MIME type."""
        return await self._request("GET", f"/api/ha/media/{item_id}/stream")

    async def scan(self) -> dict[str, Any]:
        """Rescan the server's libraries."""
        return await self._request("POST", "/api/ha/scan", json={})

    async def tidy(self) -> dict[str, Any]:
        """Start a library tidy-up (dry run or live, as set in Hepta's admin console)."""
        return await self._request("POST", "/api/ha/tidy", json={})

    async def image(self, path: str) -> tuple[bytes, str]:
        """Fetch artwork such as /api/img/<id>/poster."""
        if not IMAGE_PATH.match(path):
            raise HeptaNotFoundError("Not an artwork path")
        return await self._request("GET", path, raw=True)
