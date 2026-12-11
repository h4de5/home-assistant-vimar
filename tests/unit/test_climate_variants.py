"""Tests for VIMAR climate variants."""

from __future__ import annotations

import pytest

pytest.importorskip("homeassistant.components.climate.const")

from homeassistant.components.climate.const import (  # noqa: E402
    FAN_HIGH,
    FAN_LOW,
    FAN_MEDIUM,
    FAN_ON,
    HVACMode,
)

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


def fancoil_states(**overrides: str) -> dict[str, str]:
    """Return the state map of a CH_HVAC_NoZonaNeutra fancoil."""
    states = {
        "funzionamento": "1",
        "setpoint": "21.00",
        "temporizzazione": "0",
        "regolazione": "2",
        "modalita_fancoil": "1",
        "velocita_fancoil": "0",
        "temperatura_misurata": "20.50",
        "stato_principale_riscaldamento on/off": "1",
        "stato_principale_condizionamento on/off": "0",
    }
    states.update(overrides)
    return states


def writes_of(plan) -> list[tuple[str, str]]:
    """Return a plan as (state, value) pairs."""
    return [(write.state, write.value) for write in plan]


def test_fancoil_off_writes_only_the_mode() -> None:
    """A setpoint write would switch the fancoil back on, so off sends the mode alone."""
    variant = FancoilClimate(FakeEntity(fancoil_states()))

    assert writes_of(variant.save_plan(hvac_mode=HVACMode.OFF)) == [("funzionamento", "6")]


def test_fancoil_auto_keeps_season_and_skips_setpoint() -> None:
    """Auto keeps the current season and does not resend the setpoint."""
    variant = FancoilClimate(FakeEntity(fancoil_states(regolazione="1")))

    assert writes_of(variant.save_plan(hvac_mode=HVACMode.AUTO)) == [
        ("regolazione", "1"),
        ("funzionamento", "0"),
    ]


@pytest.mark.parametrize(("hvac_mode", "season"), [(HVACMode.HEAT, "2"), (HVACMode.COOL, "1")])
def test_fancoil_heat_cool_select_manual_mode(hvac_mode: HVACMode, season: str) -> None:
    """Heat and cool select manual mode and resend a comfort setpoint without SYNCDB."""
    variant = FancoilClimate(FakeEntity(fancoil_states(funzionamento="6")))
    plan = variant.save_plan(hvac_mode=hvac_mode)

    assert writes_of(plan) == [
        ("regolazione", season),
        ("funzionamento", "1"),
        ("setpoint", "21.00"),
    ]
    assert plan[-1].optionals == "NO-OPTIONALS"


def test_fancoil_heat_skips_antifreeze_setpoint() -> None:
    """While off the web server reports the antifreeze setpoint; it is not written back."""
    variant = FancoilClimate(FakeEntity(fancoil_states(funzionamento="6", setpoint="4.50")))

    assert writes_of(variant.save_plan(hvac_mode=HVACMode.HEAT)) == [
        ("regolazione", "2"),
        ("funzionamento", "1"),
    ]


def test_fancoil_heat_reads_back_as_heat() -> None:
    """Manual mode reads back as the selected season, not as auto."""
    variant = FancoilClimate(FakeEntity(fancoil_states(funzionamento="1", regolazione="2")))

    assert variant.hvac_mode == HVACMode.HEAT
    assert variant.is_on


def test_fancoil_temperature_change_writes_setpoint_and_timer() -> None:
    """A new setpoint is sent without SYNCDB and followed by temporizzazione=1."""
    variant = FancoilClimate(FakeEntity(fancoil_states()))
    plan = variant.save_plan(target_temperature=21.5)

    assert writes_of(plan) == [("setpoint", "21.5"), ("temporizzazione", "1")]
    assert plan[0].optionals == "NO-OPTIONALS"
    assert plan[1].optionals is None


def test_fancoil_fan_change_writes_only_fan_states() -> None:
    """A fan change does not resend setpoint, season or mode."""
    variant = FancoilClimate(FakeEntity(fancoil_states(funzionamento="6", setpoint="4.50")))

    assert writes_of(variant.fan_plan(FAN_MEDIUM)) == [
        ("modalita_fancoil", "1"),
        ("velocita_fancoil", "66"),
    ]


@pytest.mark.parametrize(
    ("speed", "fan_mode"),
    [
        ("0", FAN_ON),
        ("33", FAN_LOW),
        ("34", FAN_LOW),
        ("66", FAN_MEDIUM),
        ("67", FAN_MEDIUM),
        ("100", FAN_HIGH),
    ],
)
def test_fancoil_fan_speed_read_back(speed: str, fan_mode: str) -> None:
    """The bus rounds the written speed (66 comes back as 67)."""
    variant = FancoilClimate(FakeEntity(fancoil_states(velocita_fancoil=speed)))

    assert variant.fan_mode == fan_mode


def test_fancoil_automatic_fan_is_not_reported_as_off() -> None:
    """modalita_fancoil=0 is automatic speed in Interblocco mode, not off."""
    variant = FancoilClimate(
        FakeEntity(fancoil_states(modalita_fancoil="0", velocita_fancoil="33"))
    )

    assert variant.fan_mode == FAN_LOW
