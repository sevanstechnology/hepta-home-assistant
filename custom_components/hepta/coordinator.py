"""Polls the Hepta server."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import HeptaAuthError, HeptaClient, HeptaError
from .const import DOMAIN, LOGGER, SCAN_INTERVAL

type HeptaConfigEntry = ConfigEntry[HeptaCoordinator]


class HeptaCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetches /api/ha/status."""

    config_entry: HeptaConfigEntry

    def __init__(self, hass: HomeAssistant, entry: HeptaConfigEntry, client: HeptaClient) -> None:
        """Initialize."""
        super().__init__(hass, LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL)
        self.client = client
        self.server_id: str = entry.unique_id or entry.entry_id
        self._soon: Any = None

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.client.status()
        except HeptaAuthError as err:
            raise ConfigEntryAuthFailed("Hepta no longer accepts this link") from err
        except HeptaError as err:
            raise UpdateFailed(str(err)) from err

    def player(self, player_id: str) -> dict[str, Any] | None:
        """One player from the last update."""
        return next((p for p in (self.data or {}).get("players", []) if p["id"] == player_id), None)

    @callback
    def refresh_soon(self, delay: float = 1.0) -> None:
        """Refresh shortly after a command, once the app has reported back."""
        if self._soon:
            self._soon()

        @callback
        def _go(_now: Any) -> None:
            self._soon = None
            self.hass.async_create_task(self.async_request_refresh())

        self._soon = async_call_later(self.hass, delay, _go)
