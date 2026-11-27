"""Every open Hepta app or linked TV is a media player."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components import media_source
from homeassistant.components.media_player import (
    BrowseError,
    BrowseMedia,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .api import HeptaError, HeptaNotFoundError
from .browse import KIND, tree
from .const import DOMAIN, MANUFACTURER
from .coordinator import HeptaConfigEntry, HeptaCoordinator

PARALLEL_UPDATES = 0
STATES = {
    "playing": MediaPlayerState.PLAYING,
    "paused": MediaPlayerState.PAUSED,
    "buffering": MediaPlayerState.BUFFERING,
    "idle": MediaPlayerState.IDLE,
    "off": MediaPlayerState.OFF,
}
FEATURES = (
    MediaPlayerEntityFeature.PLAY
    | MediaPlayerEntityFeature.PAUSE
    | MediaPlayerEntityFeature.STOP
    | MediaPlayerEntityFeature.SEEK
    | MediaPlayerEntityFeature.VOLUME_SET
    | MediaPlayerEntityFeature.VOLUME_MUTE
    | MediaPlayerEntityFeature.NEXT_TRACK
    | MediaPlayerEntityFeature.PREVIOUS_TRACK
    | MediaPlayerEntityFeature.PLAY_MEDIA
    | MediaPlayerEntityFeature.BROWSE_MEDIA
)


async def async_setup_entry(hass: HomeAssistant, entry: HeptaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add a media player for each Hepta app/TV, including ones that appear later."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def _add_new() -> None:
        new = [p["id"] for p in (coordinator.data or {}).get("players", []) if p["id"] not in known]
        if new:
            known.update(new)
            async_add_entities(HeptaMediaPlayer(coordinator, pid) for pid in new)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class HeptaMediaPlayer(CoordinatorEntity[HeptaCoordinator], MediaPlayerEntity):
    """A browser, phone or TV running Hepta."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_media_image_remotely_accessible = False
    _attr_translation_key = "player"

    def __init__(self, coordinator: HeptaCoordinator, player_id: str) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self.player_id = player_id
        p = coordinator.player(player_id) or {}
        self._attr_unique_id = f"{coordinator.server_id}_player_{player_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{coordinator.server_id}_{player_id}")},
            name=p.get("name") or "Hepta player",
            manufacturer=MANUFACTURER,
            model=f"Hepta on {p.get('platform') or 'the web'}",
            via_device=(DOMAIN, coordinator.server_id),
        )

    @property
    def _p(self) -> dict[str, Any]:
        return self.coordinator.player(self.player_id) or {}

    @property
    def _media(self) -> dict[str, Any]:
        return self._p.get("media") or {}

    @property
    def available(self) -> bool:
        """Known to the server (an offline app shows as off)."""
        return super().available and bool(self._p)

    @property
    def state(self) -> MediaPlayerState | None:
        """Playing, paused, idle or off."""
        return STATES.get(self._p.get("state", "off"), MediaPlayerState.IDLE)

    @property
    def supported_features(self) -> MediaPlayerEntityFeature:
        """Commands need the app to be open."""
        return FEATURES if self._p.get("online") else MediaPlayerEntityFeature.BROWSE_MEDIA | MediaPlayerEntityFeature.PLAY_MEDIA

    @property
    def volume_level(self) -> float | None:
        """0..1."""
        return self._p.get("volume")

    @property
    def is_volume_muted(self) -> bool | None:
        """Muted."""
        return self._p.get("muted")

    @property
    def media_content_id(self) -> str | None:
        """Hepta item id."""
        return self._media.get("id")

    @property
    def media_content_type(self) -> MediaType | str | None:
        """Movie, episode, track..."""
        kind = self._media.get("kind")
        return KIND[kind][1] if kind in KIND else None

    @property
    def media_title(self) -> str | None:
        """Title."""
        return self._media.get("title")

    @property
    def media_series_title(self) -> str | None:
        """Show name for episodes."""
        return self._media.get("series")

    @property
    def media_season(self) -> str | None:
        """Season."""
        s = self._media.get("season")
        return None if s is None else str(s)

    @property
    def media_episode(self) -> str | None:
        """Episode."""
        e = self._media.get("episode")
        return None if e is None else str(e)

    @property
    def media_artist(self) -> str | None:
        """Artist for music."""
        return self._media.get("artist")

    @property
    def media_album_name(self) -> str | None:
        """Album for music."""
        return self._media.get("album")

    @property
    def media_duration(self) -> int | None:
        """Seconds."""
        d = self._p.get("duration") or self._media.get("duration")
        return int(d) if d and self._media else None

    @property
    def media_position(self) -> int | None:
        """Seconds, as of media_position_updated_at."""
        return int(self._p.get("position") or 0) if self._media else None

    @property
    def media_position_updated_at(self) -> datetime | None:
        """When the app last reported its position."""
        at = self._p.get("positionAt")
        return dt_util.utc_from_timestamp(at / 1000) if at and self._media else None

    @property
    def media_image_url(self) -> str | None:
        """Artwork (fetched through async_get_media_image, which adds the token)."""
        img = self._media.get("image")
        return self.coordinator.client.absolute(img) if img else None

    async def async_get_media_image(self) -> tuple[bytes | None, str | None]:
        """Fetch artwork with the integration token."""
        img = self._media.get("image")
        if not img:
            return None, None
        try:
            return await self.coordinator.client.image(img)
        except HeptaError:
            return None, None

    async def _send(self, command: str, optimistic: str | None = None, **args: Any) -> None:
        try:
            await self.coordinator.client.command(self.player_id, command, **args)
        except HeptaNotFoundError as err:
            raise HomeAssistantError(f"{self.device_info and self.device_info.get('name')} is not open right now: {err}") from err
        except HeptaError as err:
            raise HomeAssistantError(f"Hepta could not do that: {err}") from err
        if optimistic and self._p:
            self._p["state"] = optimistic
            self.async_write_ha_state()
        self.coordinator.refresh_soon()

    async def async_media_play(self) -> None:
        """Play."""
        await self._send("play", "playing")

    async def async_media_pause(self) -> None:
        """Pause."""
        await self._send("pause", "paused")

    async def async_media_stop(self) -> None:
        """Stop and go back."""
        await self._send("stop", "idle")

    async def async_media_seek(self, position: float) -> None:
        """Seek to seconds."""
        await self._send("seek", position=position)

    async def async_set_volume_level(self, volume: float) -> None:
        """Volume 0..1."""
        await self._send("volume", level=volume)

    async def async_mute_volume(self, mute: bool) -> None:
        """Mute."""
        await self._send("mute", muted=mute)

    async def async_media_next_track(self) -> None:
        """Next episode or song."""
        await self._send("next")

    async def async_media_previous_track(self) -> None:
        """Previous song / start over."""
        await self._send("previous")

    async def async_play_media(self, media_type: MediaType | str, media_id: str, **kwargs: Any) -> None:
        """Play a Hepta title: an item id, "hepta:<id>", or a Hepta media-source id."""
        if media_source.is_media_source_id(media_id):
            prefix = f"media-source://{DOMAIN}/"
            if not media_id.startswith(prefix):
                raise HomeAssistantError("Hepta players can only play titles from a Hepta library")
            media_id = media_id[len(prefix):].partition("/")[2]
        item = media_id.removeprefix("hepta:").removeprefix("hepta://")
        if not item or item.startswith("lib:"):
            raise HomeAssistantError("Choose a movie, episode, show, album or song to play")
        extra = kwargs.get("extra") or {}
        args: dict[str, Any] = {"itemId": item}
        if "position" in extra:
            args["position"] = extra["position"]
        await self._send("play_media", **args)

    async def async_browse_media(self, media_content_type: MediaType | str | None = None, media_content_id: str | None = None) -> BrowseMedia:
        """Browse the Hepta libraries."""
        try:
            data = await self.coordinator.client.browse(media_content_id or None)
        except HeptaError as err:
            raise BrowseError(str(err)) from err

        def make(node_id: str, **kw: Any) -> BrowseMedia:
            return BrowseMedia(media_content_id=node_id, **kw)

        return tree(self.hass, self.coordinator.config_entry.entry_id, data, make)
