"""Library scanning, and whether each Hepta Sync app (NAS -> cloud) is online."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HeptaConfigEntry, HeptaCoordinator
from .entity import HeptaEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(hass: HomeAssistant, entry: HeptaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add binary sensors, including Sync apps linked later."""
    coordinator = entry.runtime_data
    async_add_entities([HeptaScanning(coordinator)])
    known: set[str] = set()

    @callback
    def _add_agents() -> None:
        new = [a for a in (coordinator.data or {}).get("agents", []) if a["id"] not in known]
        if new:
            known.update(a["id"] for a in new)
            async_add_entities(HeptaSyncOnline(coordinator, a) for a in new)

    _add_agents()
    entry.async_on_unload(coordinator.async_add_listener(_add_agents))


class HeptaScanning(HeptaEntity, BinarySensorEntity):
    """On while a library scan runs."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_translation_key = "scanning"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: HeptaCoordinator) -> None:
        """Initialize."""
        super().__init__(coordinator, "scanning")

    @property
    def is_on(self) -> bool:
        """Any library scanning."""
        return any(lib.get("scanning") for lib in (self.coordinator.data or {}).get("libraries", []))


class HeptaSyncOnline(HeptaEntity, BinarySensorEntity):
    """A Hepta Sync app (QNAP, UNAS Pro, PC) checking in."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "sync_online"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: HeptaCoordinator, agent: dict[str, Any]) -> None:
        """Initialize."""
        super().__init__(coordinator, f"sync_{agent['id']}")
        self.agent_id = agent["id"]
        self._attr_translation_placeholders = {"name": agent.get("name") or "NAS"}

    @property
    def _agent(self) -> dict[str, Any] | None:
        return next((a for a in (self.coordinator.data or {}).get("agents", []) if a["id"] == self.agent_id), None)

    @property
    def available(self) -> bool:
        """Still linked."""
        return super().available and self._agent is not None

    @property
    def is_on(self) -> bool:
        """Checked in within the last few minutes."""
        return bool((self._agent or {}).get("online"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """What the Sync app last said."""
        a = self._agent or {}
        return {"status": a.get("status") or None}
