"""Turns Hepta's library tree into Home Assistant media browser nodes."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.components.media_player import BrowseMedia, MediaClass, MediaType
from homeassistant.core import HomeAssistant

from .views import signed_image_url

LIBRARY_CHILD = {"movies": MediaClass.MOVIE, "shows": MediaClass.TV_SHOW, "music": MediaClass.ALBUM, "photos": MediaClass.IMAGE}
KIND = {
    "movie": (MediaClass.MOVIE, MediaType.MOVIE),
    "show": (MediaClass.TV_SHOW, MediaType.TVSHOW),
    "episode": (MediaClass.EPISODE, MediaType.EPISODE),
    "album": (MediaClass.ALBUM, MediaType.ALBUM),
    "track": (MediaClass.TRACK, MediaType.TRACK),
    "photo": (MediaClass.IMAGE, MediaType.IMAGE),
}
CHILD_OF = {"show": MediaClass.EPISODE, "album": MediaClass.TRACK}

type NodeFactory = Callable[..., BrowseMedia]


def title_of(n: dict[str, Any]) -> str:
    """Readable title, e.g. "S1 · E2 · Pilot" for episodes."""
    if n.get("kind") == "episode":
        return f"S{n.get('season')} · E{n.get('episode')} · {n.get('title')}"
    if n.get("kind") == "track" and n.get("track"):
        return f"{n['track']}. {n.get('title')}"
    return str(n.get("title") or "")


def node(hass: HomeAssistant, entry_id: str, n: dict[str, Any], make: NodeFactory, children: list[BrowseMedia] | None = None) -> BrowseMedia:
    """One node. `make` builds a BrowseMedia (media player) or BrowseMediaSource (media source)."""
    if n.get("kind") == "library":
        cls, ctype, child_cls = MediaClass.DIRECTORY, "library", LIBRARY_CHILD.get(n.get("libraryType", ""), MediaClass.DIRECTORY)
    elif not n.get("id"):
        cls, ctype, child_cls = MediaClass.DIRECTORY, "root", MediaClass.DIRECTORY
    else:
        cls, ctype = KIND.get(n.get("kind", ""), (MediaClass.VIDEO, MediaType.VIDEO))
        child_cls = CHILD_OF.get(n.get("kind", ""))
    return make(
        node_id=n.get("id") or "",
        media_class=cls,
        media_content_type=ctype,
        title=title_of(n),
        can_play=bool(n.get("playable")),
        can_expand=bool(n.get("expandable") or n.get("kind") == "library" or not n.get("id")),
        children=children,
        children_media_class=child_cls,
        thumbnail=signed_image_url(hass, entry_id, n.get("image")),
    )


def tree(hass: HomeAssistant, entry_id: str, data: dict[str, Any], make: NodeFactory) -> BrowseMedia:
    """A node with its children."""
    kids = [node(hass, entry_id, c, make) for c in data.get("children", [])]
    return node(hass, entry_id, data, make, kids)
