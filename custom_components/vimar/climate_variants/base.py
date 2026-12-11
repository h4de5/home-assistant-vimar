"""Shared behaviour of the VIMAR climate variants.

A variant describes one family of climate devices: which states carry which aspect,
which numeric codes belong to which Home Assistant mode, and in which order a change
has to be written back to the bus.

See docs/climate-variants.md for the state lists and mode tables.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from homeassistant.components.climate.const import (
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import UnitOfTemperature

_LOGGER = logging.getLogger(__name__)

# state names as they appear in the VIMAR profile - never use object ids here,
# they differ per installation
STATE_MODE = "funzionamento"
STATE_SETPOINT = "setpoint"
STATE_TIMER = "temporizzazione"
STATE_UNIT = "unita"
STATE_CENTRALIZED = "centralizzato"
STATE_OUTPUT = "on/off"
STATE_HUMIDITY = "umidita"
STATE_SEASON = "stagione"
STATE_MEASURED = ("temperatura", "temperatura_misurata")
STATE_FAN_MODE = "modalita_fancoil"
STATE_FAN_SPEED = "velocita_fancoil"
STATE_REGULATION = "regolazione"
STATE_CONDITIONING = "stato_principale_condizionamento on/off"
STATE_HEATING = "stato_principale_riscaldamento on/off"

# pacing of a full save, taken from the web UI (byme_thermostat template)
SAVE_GAP = 0.2
MODE_GAP = 0.5

UNAVAILABLE = ("", "None", "none")


@dataclass(frozen=True)
class StateWrite:
    """One SETVALUE request of a save sequence.

    ``pause`` is the delay *before* the request is sent, ``value`` of ``None`` keeps
    whatever the device reports right now. ``optionals`` overrides the SOAP optionals
    that ``VimarLink.get_optionals_param()`` would pick for the state.
    """

    state: str
    value: str | None = None
    pause: float = 0.0
    optionals: str | None = None


class ClimateVariant:
    """Base class for a family of climate devices."""

    name = "generic"

    # numeric codes of this family, set by the subclasses
    mode_off: str = "0"
    mode_auto: str = "0"
    mode_manual: str = "0"
    season_heat: str = "0"
    season_cool: str = "1"

    #: state that carries heating/cooling, ``None`` for heating-only devices
    season_state: str | None = None
    #: modes that keep their timer value instead of resetting it to zero
    timed_modes: tuple[str, ...] = ()
    #: gen I devices expect the centralized flag to be written with every save
    centralized_value: str | None = "1"

    def __init__(self, entity):
        """Wrap the climate entity that owns the device."""
        self._entity = entity

    def matches(self) -> bool:
        """Return True if this variant describes the device of the entity."""
        return True

    # state access

    def has(self, state: str) -> bool:
        """Return True if the device exposes the given state."""
        return state is not None and self._entity.has_state(state)

    def value(self, state: str, default=None):
        """Return the raw value of a state, or default if it does not exist."""
        if not self.has(state):
            return default
        raw = self._entity.get_state(state)
        if raw is None or str(raw) in UNAVAILABLE:
            return default
        return raw

    def number(self, state: str, default: float = 0.0) -> float:
        """Return the numeric value of a state."""
        try:
            return float(self.value(state, default))
        except (TypeError, ValueError):
            return default

    def is_true(self, state: str) -> bool:
        """Return True if a binary state is set."""
        return str(self.value(state, "0")) not in ("0", "None", "")

    def _measured_state(self):
        for state in STATE_MEASURED:
            if self.has(state):
                return state
        return None

    # climate properties

    @property
    def supported_features(self):
        """Return the features this device supports."""
        flags = (
            ClimateEntityFeature.TARGET_TEMPERATURE
            | ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.TURN_ON
        )
        if self.has(STATE_FAN_SPEED):
            flags |= ClimateEntityFeature.FAN_MODE
        return flags

    @property
    def current_temperature(self):
        """Return the measured temperature."""
        state = self._measured_state()
        if state is None:
            return None
        return self.number(state)

    @property
    def current_humidity(self):
        """Return the measured humidity."""
        if not self.has(STATE_HUMIDITY):
            return None
        return self.number(STATE_HUMIDITY)

    @property
    def target_temperature(self):
        """Return the temperature the device tries to reach."""
        return self.number(STATE_SETPOINT)

    @property
    def target_temperature_step(self):
        """Return the supported step of the target temperature."""
        return 0.1

    @property
    def temperature_unit(self):
        """Return the unit the device reports in."""
        return (UnitOfTemperature.CELSIUS, UnitOfTemperature.FAHRENHEIT)[
            self.value(STATE_UNIT, "0") == "1"
        ]

    @property
    def is_on(self) -> bool:
        """Return True unless the device is off."""
        return self.value(STATE_MODE) != self.mode_off

    @property
    def hvac_mode(self):
        """Return the current operation mode."""
        mode = self.value(STATE_MODE)
        if mode == self.mode_off:
            return HVACMode.OFF
        if mode == self.mode_auto:
            return HVACMode.AUTO
        return (HVACMode.HEAT, HVACMode.COOL)[self.is_cooling]

    @property
    def is_cooling(self) -> bool:
        """Return True if the device is currently in its cooling season."""
        if self.season_state is None:
            return False
        return self.value(self.season_state) == self.season_cool

    @property
    def hvac_modes(self):
        """Return the modes this device supports.

        Heating-only devices without a season state get no cooling mode - see issue #66.
        """
        if self.season_state is None:
            return [HVACMode.HEAT, HVACMode.OFF, HVACMode.AUTO]
        return [HVACMode.HEAT, HVACMode.COOL, HVACMode.OFF, HVACMode.AUTO]

    @property
    def hvac_action(self):
        """Return what the device is currently doing."""
        if self.value(STATE_MODE) == self.mode_off:
            return HVACAction.OFF
        if self.has(STATE_OUTPUT) and not self.is_true(STATE_OUTPUT):
            return HVACAction.IDLE
        if self.season_state is None:
            # heating-only device: it runs whenever it is not off
            return HVACAction.HEATING
        return (HVACAction.HEATING, HVACAction.COOLING)[self.is_cooling]

    @property
    def supports_fan(self) -> bool:
        """Return True if the device exposes a fan."""
        return False

    @property
    def fan_modes(self):
        """Return available fan modes."""
        return None

    @property
    def fan_mode(self):
        """Return current fan mode."""
        return None

    def fan_plan(self, fan_mode) -> list[StateWrite]:
        """Return writes for a fan mode change."""
        return []

    # writing

    def mode_value(self, hvac_mode):
        """Return the mode code to write for a Home Assistant mode."""
        if hvac_mode == HVACMode.OFF:
            return self.mode_off
        if hvac_mode in (HVACMode.AUTO, HVACMode.HEAT_COOL):
            return self.mode_auto
        if hvac_mode in (HVACMode.HEAT, HVACMode.COOL):
            return self.mode_auto
        return None

    def season_value(self, hvac_mode):
        """Return the season/regulation code to write for a Home Assistant mode."""
        if hvac_mode == HVACMode.HEAT:
            return self.season_heat
        if hvac_mode == HVACMode.COOL:
            return self.season_cool
        return None

    def timer_write(self, mode=None) -> StateWrite:
        """Return the timer value the web UI would send.

        Timed modes keep their timer (at least one minute), every other mode clears it.
        """
        if mode is None:
            mode = self.value(STATE_MODE, "0")
        if str(mode) in self.timed_modes:
            timer = self.value(STATE_TIMER, "0")
            return StateWrite(STATE_TIMER, "1" if timer in ("0", "0.0") else str(timer))
        return StateWrite(STATE_TIMER, "0")

    def save_plan(
        self, *, hvac_mode=None, target_temperature=None, temperature=None, fan_mode=None
    ):
        """Return the ordered writes that make the requested change on the bus.

        The web UI never writes a single field: it sends the whole tuple with the mode
        last, so the device cannot act on a new mode with stale parameters.
        """
        if target_temperature is None:
            target_temperature = temperature

        mode = self.value(STATE_MODE)
        if hvac_mode is not None:
            mode = self.mode_value(hvac_mode)
        if target_temperature is not None:
            # temperature changes fall back to manual mode
            mode = self.mode_manual

        writes = []
        if self.has(STATE_TIMER):
            writes.append(self.timer_write(mode))

        if self.has(STATE_SETPOINT):
            point = self.value(STATE_SETPOINT, "0")
            if target_temperature is not None:
                point = f"{float(target_temperature):.1f}"
            writes.append(StateWrite(STATE_SETPOINT, str(point), SAVE_GAP))

        if self.has(STATE_UNIT):
            writes.append(StateWrite(STATE_UNIT, str(self.value(STATE_UNIT, "0")), SAVE_GAP))

        if self.season_state is not None:
            season = self.season_value(hvac_mode)
            if season is None:
                season = self.value(self.season_state, self.season_heat)
            writes.append(StateWrite(self.season_state, str(season), SAVE_GAP))

        if self.centralized_value is not None and self.has(STATE_CENTRALIZED):
            writes.append(StateWrite(STATE_CENTRALIZED, self.centralized_value, SAVE_GAP))

        writes.append(StateWrite(STATE_MODE, None if mode is None else str(mode), MODE_GAP))

        return [write for write in writes if write.value is not None]

    def __repr__(self):
        """Return the variant name for logs."""
        return f"<ClimateVariant {self.name}>"
