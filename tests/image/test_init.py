"""Tests for Efteling image platform setup."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

from custom_components.efteling_park.image import async_setup_entry
from custom_components.efteling_park.sensor.show import EftelingShowSensor

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant.common import MockConfigEntry

    from custom_components.efteling_park.models import Poi


async def test_image_setup_entry_parses_manifest(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """Create the map image entity from runtime map metadata."""
    add_entities = MagicMock()
    await async_setup_entry(hass, loaded_entry, add_entities)

    add_entities.assert_called_once()
    assert len(add_entities.call_args.args[0]) == 1


async def test_image_setup_entry_waits_for_missing_map_metadata(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
) -> None:
    """Create the map image even when an earlier unregistered sensor gets updated."""
    runtime_data = loaded_entry.runtime_data
    metadata = runtime_data.park_map
    assert metadata is not None

    poi: Poi = runtime_data.poi_coordinator.data["aquanura"]
    sensor = EftelingShowSensor(
        coordinator=runtime_data.wait_times_coordinator,
        show_id="aquanura",
        show_name="Aquanura",
        poi=poi,
        map_metadata=metadata,
    )
    updated_metadata = replace(
        metadata,
        rotation_degrees=0 if metadata.rotation_degrees != 0 else 90,
    )

    runtime_data.map_metadata_coordinator.data = None
    runtime_data.map_metadata_listeners.append(sensor.update_map_metadata)

    listeners_before = tuple(runtime_data.map_metadata_listeners)
    add_entities = MagicMock()

    with patch.object(sensor, "async_write_ha_state") as write_state:
        await async_setup_entry(hass, loaded_entry, add_entities)

        add_entities.assert_not_called()
        assert len(runtime_data.map_metadata_listeners) == len(listeners_before) + 1

        image_listener = next(
            item
            for item in runtime_data.map_metadata_listeners
            if item not in listeners_before
        )

        runtime_data.map_metadata_coordinator.async_set_updated_data(updated_metadata)
        await hass.async_block_till_done()

        # The unregistered sensor updates its cached coordinates without writing state.
        write_state.assert_not_called()

        attributes = sensor.extra_state_attributes
        expected_position = updated_metadata.map_position(
            attributes["latitude"],
            attributes["longitude"],
        )

        assert expected_position is not None
        assert attributes["map_x"] == expected_position[0]
        assert attributes["map_y"] == expected_position[1]

        # The earlier sensor listener must not prevent image entity creation.
        add_entities.assert_called_once()
        assert len(add_entities.call_args.args[0]) == 1
        assert image_listener not in runtime_data.map_metadata_listeners

    runtime_data.map_metadata_listeners.remove(sensor.update_map_metadata)
