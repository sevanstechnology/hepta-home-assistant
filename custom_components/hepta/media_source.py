"""Hepta as a media source: browse your libraries in Home Assistant and play them on any speaker or TV
(Chromecast, Sonos, Apple TV...). The player streams straight from the Hepta server."""

from __future__ import annotations

from typing import Any

from homeassistant.components.media_player import BrowseError, MediaClass, MediaType
from homeassistant.components.media_source import BrowseMediaSource, MediaSource, MediaSourceItem, PlayMedia, Unresolvable
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .api import HeptaError
from .browse import tree
from .const import DOMAIN


async def async_get_media_source(hass: HomeAssistant) -> HeptaMediaSource:
    """Set up the Hepta media source."""
    return HeptaMediaSource(hass)


class HeptaMediaSource(MediaSource):
    """Identifiers are "<config entry id>/<hepta node>"."""

    name = "Hepta"

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize."""
        super().__init__(DOMAIN)
        self.hass = hass

    def _entries(self) -> list[Any]:
        return [e for e in self.hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED]

    def _entry(self, entry_id: str) -> Any:
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
            raise BrowseError("That Hepta server is not available")
        return entry

    async def async_resolve_media(self, item: MediaSourceItem) -> PlayMedia:
        """A direct stream URL from the Hepta server."""
        entry_id, _, node = (item.identifier or "").partition("/")
        try:
            entry = self._entry(entry_id)
            if not node or node.startswith("lib:"):
                raise Unresolvable("Choose a title to play")
            s = await entry.runtime_data.client.stream(node)
        except (HeptaError, BrowseError) as err:
            raise Unresolvable(str(err)) from err
        return PlayMedia(entry.runtime_data.client.absolute(s["url"]), s.get("mime") or "video/mp4")

    async def async_browse_media(self, item: MediaSourceItem) -> BrowseMediaSource:
        """Servers, then libraries, then titles."""
        entries = self._entries()
        if not item.identifier:
            if len(entries) == 1:
                return await self._browse(entries[0], "")
            return BrowseMediaSource(
                domain=DOMAIN, identifier=None, media_class=MediaClass.DIRECTORY, media_content_type=MediaType.VIDEO,
                title="Hepta", can_play=False, can_expand=True, children_media_class=MediaClass.DIRECTORY,
                children=[
                    BrowseMediaSource(domain=DOMAIN, identifier=f"{e.entry_id}/", media_class=MediaClass.DIRECTORY,
                                      media_content_type=MediaType.VIDEO, title=e.title, can_play=False, can_expand=True)
                    for e in entries
                ],
            )
        entry_id, _, node = item.identifier.partition("/")
        return await self._browse(self._entry(entry_id), node)

    async def _browse(self, entry: Any, node: str) -> BrowseMediaSource:
        try:
            data = await entry.runtime_data.client.browse(node or None)
        except HeptaError as err:
            raise BrowseError(str(err)) from err
        if not node:
            data = {**data, "title": f"Hepta · {data.get('title') or entry.title}"}

        def make(node_id: str, **kw: Any) -> BrowseMediaSource:
            return BrowseMediaSource(domain=DOMAIN, identifier=f"{entry.entry_id}/{node_id}", **kw)

        return tree(self.hass, entry.entry_id, data, make)
