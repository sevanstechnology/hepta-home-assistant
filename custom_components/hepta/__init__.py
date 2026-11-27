"""Hepta media server for Home Assistant.

Every open Hepta app and linked TV becomes a media player (pause the movie when the doorbell rings, dim the
lights when playback starts, start a title from an automation). Your libraries show up in the Media panel
and play on any speaker or TV Home Assistant knows.
"""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import HeptaClient
from .const import CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL, DOMAIN
from .coordinator import HeptaConfigEntry, HeptaCoordinator
from .entity import server_device
from .views import HeptaImageView

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.MEDIA_PLAYER, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: HeptaConfigEntry) -> bool:
    """Connect to a Hepta server."""
    verify = entry.data.get(CONF_VERIFY_SSL, True)
    client = HeptaClient(async_get_clientsession(hass, verify_ssl=verify), entry.data[CONF_URL], entry.data[CONF_TOKEN], verify)
    coordinator = HeptaCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    # The server device first, so TVs and browsers can point at it (via_device) whichever platform loads first.
    dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, **server_device(coordinator))
    if not hass.data.get(f"{DOMAIN}_view"):
        hass.http.register_view(HeptaImageView(hass))
        hass.data[f"{DOMAIN}_view"] = True
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HeptaConfigEntry) -> bool:
    """Disconnect."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
