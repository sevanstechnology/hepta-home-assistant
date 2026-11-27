"""Base entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import HeptaCoordinator


def server_device(coordinator: HeptaCoordinator) -> DeviceInfo:
    """The Hepta server as a device."""
    server = (coordinator.data or {}).get("server", {})
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator.server_id)},
        name=server.get("name") or coordinator.config_entry.title,
        manufacturer=MANUFACTURER,
        model="Hepta media server",
        sw_version=server.get("version"),
        configuration_url=f"{coordinator.client.url}/admin/",
    )


class HeptaEntity(CoordinatorEntity[HeptaCoordinator]):
    """Entity on the Hepta server device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HeptaCoordinator, key: str) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.server_id}_{key}"
        self._attr_device_info = server_device(coordinator)
