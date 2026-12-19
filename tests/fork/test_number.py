"""Tests for the fork's hOn number entities."""

from unittest.mock import AsyncMock, MagicMock

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pyhon.parameter.range import HonParameterRange
from pytest_homeassistant.common import MockConfigEntry

from custom_components.hon.const import DOMAIN

from .conftest import FakeAppliance, FakeHon

KEY = "settings.prTime"
RANGE = {"minimumValue": "1", "maximumValue": "240", "incrementValue": "1"}


async def test_running_program_duration(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    fake_hon: FakeHon,
    appliances: list[FakeAppliance],
) -> None:
    oven = FakeAppliance("OV", {"onOffStatus": 1, "prTime": 40})
    duration = HonParameterRange("prTime", RANGE, "parameters")
    oven.settings[KEY] = duration
    oven.available_settings.append(KEY)
    oven.commands["settings"] = MagicMock(send_specific=AsyncMock())
    appliances.append(oven)

    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    entity_id = er.async_get(hass).async_get_entity_id(
        "number", DOMAIN, f"ov_test{KEY}"
    )
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == "40.0"
    assert (state.attributes["min"], state.attributes["max"]) == (1, 240)
    assert state.attributes["mode"] == "box"

    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": 45}, blocking=True
    )
    assert duration.value == 45
    oven.commands["settings"].send_specific.assert_awaited_once_with(["prTime"])

    oven.data["onOffStatus"] = 0
    assert fake_hon.notify is not None
    fake_hon.notify(None)
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == "unavailable"
