"""Fancoil devices - the generation II family.

These devices have no ``stagione``. ``regolazione`` carries the season instead
(0 neutral, 1 cooling, 2 heating) and the fan is controlled by ``modalita_fancoil``
and ``velocita_fancoil``.
"""

from __future__ import annotations

import logging

from homeassistant.components.climate.const import (
    FAN_HIGH,
    FAN_LOW,
    FAN_MEDIUM,
    FAN_OFF,
    FAN_ON,
    HVACAction,
    HVACMode,
)

from ..const import (
    VIMAR_CLIMATE_AUTO_II,
    VIMAR_CLIMATE_COOL_II,
    VIMAR_CLIMATE_HEAT_II,
    VIMAR_CLIMATE_MANUAL_II,
    VIMAR_CLIMATE_OFF_II,
)
from .base import (
    SAVE_GAP,
    STATE_CONDITIONING,
    STATE_FAN_MODE,
    STATE_FAN_SPEED,
    STATE_HEATING,
    STATE_MODE,
    STATE_OUTPUT,
    STATE_REGULATION,
    STATE_SETPOINT,
    STATE_TIMER,
    ClimateVariant,
    StateWrite,
)

_LOGGER = logging.getLogger(__name__)

FAN_SPEED_BY_MODE = {FAN_LOW: "33", FAN_MEDIUM: "66", FAN_HIGH: "100"}

# the web UI sends the fancoil setpoint without SYNCDB; with SYNCDB the web server
# stores the value but does not forward it to the physical thermostat
SETPOINT_OPTIONALS = "NO-OPTIONALS"

# while off the web server reports the antifreeze setpoint (e.g. 4.5); below this
# value the setpoint is not a comfort value and is not written back
MIN_COMFORT_SETPOINT = 7.0


class FancoilClimate(ClimateVariant):
    """A fancoil with regulation zone and fan control.

    Mode codes of the generation II template: 0 auto, 1 manual, 2 reduction,
    3 absence, 5 manual with timer, 6 off.
    """

    name = "fancoil"

    mode_off = VIMAR_CLIMATE_OFF_II
    mode_auto = VIMAR_CLIMATE_AUTO_II
    mode_manual = VIMAR_CLIMATE_MANUAL_II

    season_heat = VIMAR_CLIMATE_HEAT_II
    season_cool = VIMAR_CLIMATE_COOL_II

    timed_modes = ("5",)

    def matches(self) -> bool:
        """Return True for fancoil devices."""
        return self.has(STATE_REGULATION) or self.has(STATE_FAN_SPEED) or self.has(STATE_FAN_MODE)

    @property
    def season_state(self):
        """Return the state that selects heating or cooling."""
        return STATE_REGULATION if self.has(STATE_REGULATION) else None

    @property
    def hvac_action(self):
        """Return what the device is currently doing."""
        if self.value(STATE_MODE) == self.mode_off:
            return HVACAction.OFF
        if self.has(STATE_CONDITIONING) and self.is_true(STATE_CONDITIONING):
            return HVACAction.COOLING
        if self.has(STATE_HEATING) and self.is_true(STATE_HEATING):
            return HVACAction.HEATING
        if self.has(STATE_OUTPUT) and not self.is_true(STATE_OUTPUT):
            return HVACAction.IDLE
        return HVACAction.IDLE

    @property
    def supports_fan(self) -> bool:
        """Return True if the device exposes a fan."""
        return self.has(STATE_FAN_SPEED)

    @property
    def fan_modes(self):
        """Return the selectable fan modes."""
        if not self.has(STATE_FAN_SPEED):
            return None
        return [FAN_ON, FAN_OFF, FAN_LOW, FAN_MEDIUM, FAN_HIGH]

    @property
    def fan_mode(self):
        """Return the current fan mode.

        ``modalita_fancoil=0`` is not used for ``off``: in "Interblocco" mode it means
        automatic speed. The speed is read back rounded by the bus (66 comes back as
        67), so the ranges split halfway between the written speeds 33/66/100.
        """
        if not self.has(STATE_FAN_SPEED):
            return None

        speed = self.number(STATE_FAN_SPEED)
        if speed == 0:
            return FAN_ON
        if speed < 50:
            return FAN_LOW
        if speed < 83:
            return FAN_MEDIUM
        return FAN_HIGH

    def fan_plan(self, fan_mode) -> list[StateWrite]:
        """Return the writes for a fan mode change."""
        return self.fan_writes(fan_mode)

    def fan_writes(self, fan_mode) -> list[StateWrite]:
        """Return the fan states to write for a requested fan mode."""
        if fan_mode is None:
            return []

        writes = []
        if fan_mode == FAN_OFF:
            if self.has(STATE_FAN_MODE):
                writes.append(StateWrite(STATE_FAN_MODE, "0"))
            return writes

        speed = FAN_SPEED_BY_MODE.get(fan_mode, "0")
        if self.has(STATE_FAN_MODE):
            writes.append(StateWrite(STATE_FAN_MODE, "1", SAVE_GAP))
        if self.has(STATE_FAN_SPEED):
            writes.append(StateWrite(STATE_FAN_SPEED, speed, SAVE_GAP))
        return writes

    def mode_value(self, hvac_mode):
        """Return the mode code to write for a Home Assistant mode.

        ``heat`` and ``cool`` select manual mode: in auto mode the fancoil follows its
        weekly program and the selected season has no visible effect.
        """
        if hvac_mode in (HVACMode.HEAT, HVACMode.COOL):
            return self.mode_manual
        return super().mode_value(hvac_mode)

    def save_plan(self, *, hvac_mode=None, target_temperature=None, fan_mode=None):
        """Return the ordered writes for one change.

        Unlike the thermostat, the fancoil reacts to every single write, so only the
        states that belong to the requested change are sent:

        * any ``setpoint`` write switches the device back to manual (= on), so
          ``off`` and ``auto`` do not resend it
        * ``heat``/``cool`` resend the setpoint only when it is a comfort value
        * a new setpoint is followed by ``temporizzazione=1``, which makes the web
          server forward it to the physical thermostat
        * a fan change writes only the fan states
        """
        if fan_mode is not None:
            return self.fan_writes(fan_mode)

        if target_temperature is not None:
            return [
                self._setpoint_write(f"{float(target_temperature):.1f}"),
                StateWrite(STATE_TIMER, "1", SAVE_GAP),
            ]

        if hvac_mode == HVACMode.OFF:
            return [StateWrite(STATE_MODE, self.mode_off)]

        if hvac_mode in (HVACMode.AUTO, HVACMode.HEAT_COOL):
            season = (self.season_heat, self.season_cool)[self.is_cooling]
            return [
                StateWrite(STATE_REGULATION, season, SAVE_GAP),
                StateWrite(STATE_MODE, self.mode_auto, SAVE_GAP),
            ]

        if hvac_mode in (HVACMode.HEAT, HVACMode.COOL):
            writes = [
                StateWrite(STATE_REGULATION, self.season_value(hvac_mode), SAVE_GAP),
                StateWrite(STATE_MODE, self.mode_value(hvac_mode), SAVE_GAP),
            ]
            if self.number(STATE_SETPOINT) >= MIN_COMFORT_SETPOINT:
                writes.append(self._setpoint_write(str(self.value(STATE_SETPOINT))))
            return writes

        return []

    def _setpoint_write(self, value: str) -> StateWrite:
        return StateWrite(STATE_SETPOINT, value, SAVE_GAP, optionals=SETPOINT_OPTIONALS)
