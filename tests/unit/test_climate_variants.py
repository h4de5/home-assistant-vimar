"""Tests for VIMAR climate variants."""

from __future__ import annotations

import pytest

pytest.importorskip("homeassistant.components.climate.const")

from homeassistant.components.climate.const import HVACMode  # noqa: E402

from custom_components.vimar.climate_variants.fancoil import FancoilClimate  # noqa: E402
from custom_components.vimar.climate_variants.thermostat import ThermostatClimate  # noqa: E402


class FakeEntity:
    """Minimal entity exposing VIMAR state."""

    def __init__(self, states: dict[str, str]) -> None:
        """Store available states."""
        self.states = states

    def has_state(self, state: str) -> bool:
        """Return whether a state exists."""
        return state in self.states

    def get_state(self, state: str):
        """Return a state value."""
        return self.states.get(state)


def thermostat_states(**overrides: str) -> dict[str, str]:
    """Return a complete old-generation thermostat state map."""
    states = {
        "funzionamento": "0",
        "setpoint": "15.7",
        "temporizzazione": "0",
        "unita": "0",
        "stagione": "0",
        "centralizzato": "1",
        "temperatura": "19.1",
    }
    states.update(overrides)
    return states


@pytest.mark.parametrize(
    ("hvac_mode", "mode", "season"),
    [
        (HVACMode.HEAT, "8", "0"),
        (HVACMode.COOL, "8", "1"),
        (HVACMode.AUTO, "8", "1"),
        (HVACMode.OFF, "0", "1"),
    ],
)
def test_thermostat_modes_match_vimar_save_plan(
    hvac_mode: HVACMode, mode: str, season: str
) -> None:
    """HA modes produce the same VIMAR fields as the webserver."""
    variant = ThermostatClimate(FakeEntity(thermostat_states(stagione="1")))
    plan_list = variant.save_plan(hvac_mode=hvac_mode)
    plan = {write.state: write.value for write in plan_list}
    ordered_states = [write.state for write in plan_list]

    assert plan["funzionamento"] == mode
    assert plan["stagione"] == season
    assert plan["centralizzato"] == "1"
    assert ordered_states[-1] == "funzionamento"
    assert ordered_states.index("setpoint") < ordered_states.index("funzionamento")
    assert ordered_states.index("stagione") < ordered_states.index("funzionamento")
    assert ordered_states.index("centralizzato") < ordered_states.index("funzionamento")


def test_thermostat_plain_temperature_change_uses_manual_without_changing_season() -> None:
    """A setpoint-only change preserves season and writes setpoint before mode last."""
    variant = ThermostatClimate(FakeEntity(thermostat_states(stagione="1", funzionamento="8")))
    plan_list = variant.save_plan(target_temperature=16.1)
    plan = {write.state: write.value for write in plan_list}

    assert plan["funzionamento"] == "6"
    assert plan["stagione"] == "1"
    assert plan["centralizzato"] == "1"
    assert plan["setpoint"] == "16.1"
    assert plan_list[-1].state == "funzionamento"


def test_thermostat_reads_modes_from_vimar_state() -> None:
    """The HA mode follows funzionamento and stagione."""
    for hvac_mode, season in ((HVACMode.HEAT, "0"), (HVACMode.COOL, "1")):
        variant = ThermostatClimate(
            FakeEntity(thermostat_states(funzionamento="6", stagione=season))
        )
        assert variant.hvac_mode == hvac_mode

    assert (
        ThermostatClimate(FakeEntity(thermostat_states(funzionamento="8"))).hvac_mode
        == HVACMode.AUTO
    )
    assert (
        ThermostatClimate(FakeEntity(thermostat_states(funzionamento="0"))).hvac_mode
        == HVACMode.OFF
    )


@pytest.mark.parametrize(
    ("hvac_mode", "mode", "season"),
    [
        (HVACMode.HEAT, "0", "2"),
        (HVACMode.COOL, "0", "1"),
        (HVACMode.AUTO, "0", "1"),
        (HVACMode.OFF, "6", "1"),
    ],
)
def test_fancoil_modes_match_vimar_save_plan(hvac_mode: HVACMode, mode: str, season: str) -> None:
    """Fancoil heat/cool/auto/off retain its generation-II mode mapping."""
    variant = FancoilClimate(FakeEntity(thermostat_states(regolazione="1", funzionamento="6")))
    plan = {write.state: write.value for write in variant.save_plan(hvac_mode=hvac_mode)}

    assert plan["funzionamento"] == mode
    assert plan["regolazione"] == season
    assert plan["centralizzato"] == "1"
