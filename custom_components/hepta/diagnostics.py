"""Diagnostics (the token and people's names are removed)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_TOKEN
from .coordinator import HeptaConfigEntry

REDACT = {CONF_TOKEN, "user", "name"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: HeptaConfigEntry) -> dict[str, Any]:
    """Config and the last status."""
    return {
        "entry": async_redact_data(dict(entry.data), {CONF_TOKEN}),
        "status": async_redact_data(entry.runtime_data.data or {}, REDACT),
    }
