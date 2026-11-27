"""Rescan the libraries; start a tidy-up of movie files."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import HeptaError
from .coordinator import HeptaConfigEntry, HeptaCoordinator
from .entity import HeptaEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(hass: HomeAssistant, entry: HeptaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add the scan button."""
    async_add_entities([HeptaScanButton(entry.runtime_data), HeptaTidyButton(entry.runtime_data)])


class HeptaScanButton(HeptaEntity, ButtonEntity):
    """Look for new files on the NAS now instead of waiting for the half-hourly scan."""

    _attr_translation_key = "scan_libraries"

    def __init__(self, coordinator: HeptaCoordinator) -> None:
        """Initialize."""
        super().__init__(coordinator, "scan_libraries")

    async def async_press(self) -> None:
        """Start a scan."""
        try:
            await self.coordinator.client.scan()
        except HeptaError as err:
            raise HomeAssistantError(f"Hepta could not start a scan: {err}") from err
        self.coordinator.refresh_soon(2.0)


class HeptaTidyButton(HeptaEntity, ButtonEntity):
    """Fix names, turn MKVs into MP4s, clear duplicates and move movies (Hepta's Tidy up files)."""

    _attr_translation_key = "tidy_up"
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: HeptaCoordinator) -> None:
        """Initialize."""
        super().__init__(coordinator, "tidy_up")

    async def async_press(self) -> None:
        """Start a tidy-up with the settings saved in Hepta."""
        try:
            await self.coordinator.client.tidy()
        except HeptaError as err:
            raise HomeAssistantError(f"Hepta could not start a tidy-up: {err}") from err
