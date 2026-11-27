"""Library sizes and what is streaming right now."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HeptaConfigEntry
from .entity import HeptaEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class HeptaSensorDescription(SensorEntityDescription):
    """Describes a Hepta sensor."""

    value_fn: Callable[[dict[str, Any]], int | None]


def _count(key: str) -> Callable[[dict[str, Any]], int | None]:
    return lambda d: d.get("counts", {}).get(key)


SENSORS: tuple[HeptaSensorDescription, ...] = (
    HeptaSensorDescription(key="active_streams", translation_key="active_streams", state_class=SensorStateClass.MEASUREMENT,
                           value_fn=lambda d: d.get("streams", {}).get("active")),
    HeptaSensorDescription(key="converting", translation_key="converting", state_class=SensorStateClass.MEASUREMENT,
                           value_fn=lambda d: d.get("streams", {}).get("converting")),
    HeptaSensorDescription(key="movies", translation_key="movies", state_class=SensorStateClass.MEASUREMENT, value_fn=_count("movies")),
    HeptaSensorDescription(key="shows", translation_key="shows", state_class=SensorStateClass.MEASUREMENT, value_fn=_count("shows")),
    HeptaSensorDescription(key="episodes", translation_key="episodes", state_class=SensorStateClass.MEASUREMENT, value_fn=_count("episodes")),
    HeptaSensorDescription(key="albums", translation_key="albums", state_class=SensorStateClass.MEASUREMENT, value_fn=_count("albums")),
    HeptaSensorDescription(key="tracks", translation_key="tracks", state_class=SensorStateClass.MEASUREMENT, value_fn=_count("tracks"), entity_registry_enabled_default=False),
    HeptaSensorDescription(key="photos", translation_key="photos", state_class=SensorStateClass.MEASUREMENT, value_fn=_count("photos"), entity_registry_enabled_default=False),
)


async def async_setup_entry(hass: HomeAssistant, entry: HeptaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    """Add sensors."""
    async_add_entities(HeptaSensor(entry.runtime_data, d) for d in SENSORS)


class HeptaSensor(HeptaEntity, SensorEntity):
    """A number from the Hepta server."""

    entity_description: HeptaSensorDescription

    def __init__(self, coordinator: Any, description: HeptaSensorDescription) -> None:
        """Initialize."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> int | None:
        """Current value."""
        return self.entity_description.value_fn(self.coordinator.data or {})
