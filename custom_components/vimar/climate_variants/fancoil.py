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
    STATE_CENTRALIZED,
    STATE_CONDITIONING,
    STATE_FAN_MODE,
    STATE_FAN_SPEED,
    STATE_HEATING,
    STATE_MODE,
    STATE_OUTPUT,
    STATE_REGULATION,
    ClimateVariant,
    StateWrite,
)

_LOGGER = logging.getLogger(__name__)

FAN_SPEED_BY_MODE = {FAN_LOW: "33", FAN_MEDIUM: "66", FAN_HIGH: "100"}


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
        """Return the current fan mode."""
        if self.has(STATE_FAN_MODE) and self.value(STATE_FAN_MODE) == "0":
            return FAN_OFF

        if not self.has(STATE_FAN_SPEED):
            return None

        speed = self.number(STATE_FAN_SPEED)
        if speed == 0:
            return FAN_ON
        if speed <= 33:
            return FAN_LOW
        if speed <= 66:
            return FAN_MEDIUM
        return FAN_HIGH

    def fan_plan(self, fan_mode) -> list[StateWrite]:
        """Return the complete ordered plan for a fan mode change."""
        return self.save_plan(fan_mode=fan_mode)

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

    def save_plan(self, *, hvac_mode=None, target_temperature=None, fan_mode=None):
        """Return the ordered writes including the fan states."""
        writes = super().save_plan(hvac_mode=hvac_mode, target_temperature=target_temperature)

        fan = self.fan_writes(fan_mode)
        if not fan:
            return writes

        # the fan belongs into the parameter block, the mode stays last
        split = len(writes)
        for index, write in enumerate(writes):
            if write.state in (STATE_CENTRALIZED, STATE_MODE):
                split = index
                break
        return writes[:split] + fan + writes[split:]
