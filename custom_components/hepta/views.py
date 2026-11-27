"""Serves Hepta artwork through Home Assistant, so the media browser works away from home too."""

from __future__ import annotations

from datetime import timedelta
from http import HTTPStatus
import re

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.components.http.auth import async_sign_path
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .api import IMAGE_PATH, HeptaError
from .const import DOMAIN, IMAGE_KINDS

_ID = re.compile(r"^[\w-]{1,40}$")


def signed_image_url(hass: HomeAssistant, entry_id: str, path: str | None) -> str | None:
    """A signed Home Assistant URL for Hepta artwork such as /api/img/<id>/poster."""
    if not path or not (m := IMAGE_PATH.match(path)):
        return None
    return async_sign_path(hass, f"/api/hepta/{entry_id}/image/{m[1]}/{m[2]}", timedelta(hours=24))


class HeptaImageView(HomeAssistantView):
    """GET /api/hepta/<entry>/image/<item>/<kind> (requires a signed URL or a signed-in user)."""

    url = "/api/hepta/{entry_id}/image/{item_id}/{kind}"
    name = "api:hepta:image"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize."""
        self.hass = hass

    async def get(self, request: web.Request, entry_id: str, item_id: str, kind: str) -> web.Response:
        """Proxy one image."""
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
            or not _ID.match(item_id)
            or kind not in IMAGE_KINDS
        ):
            return web.Response(status=HTTPStatus.NOT_FOUND)
        try:
            body, content_type = await entry.runtime_data.client.image(f"/api/img/{item_id}/{kind}")
        except HeptaError:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.Response(body=body, content_type=content_type or "image/jpeg", headers={"cache-control": "private, max-age=3600"})
