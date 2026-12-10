"""Thermostats with heating and cooling - the 01945/01946 generation I family."""

from __future__ import annotations

import logging

from homeassistant.components.climate.const import HVACAction

from ..const import (
    VIMAR_CLIMATE_AUTO_I,
    VIMAR_CLIMATE_COOL_I,
    VIMAR_CLIMATE_HEAT_I,
    VIMAR_CLIMATE_MANUAL_I,
    VIMAR_CLIMATE_OFF_I,
)
from .base import (
    STATE_OUTPUT,
    STATE_SEASON,
    ClimateVariant,
)

_LOGGER = logging.getLogger(__name__)


class ThermostatClimate(ClimateVariant):
    """A thermostat that separates the operating mode from the season.

    Mode codes of the generation I template: 0 off, 2 off with timer, 3 frost
    protection, 4 night, 5 night with timer, 6 manual, 7 manual with timer, 8 auto.
    ``stagione`` selects heating (0) or cooling (1).
    """

    name = "thermostat"

    mode_off = VIMAR_CLIMATE_OFF_I
    mode_auto = VIMAR_CLIMATE_AUTO_I
    mode_manual = VIMAR_CLIMATE_MANUAL_I

    season_heat = VIMAR_CLIMATE_HEAT_I
    season_cool = VIMAR_CLIMATE_COOL_I

    timed_modes = ("2", "5", "7")

    @property
    def season_state(self):
        """Return the state that selects the season, if the device has one.

        Thermostats that can only heat expose no ``stagione``. Offering a cooling mode
        for them is what issue #66 is about.
        """
        return STATE_SEASON if self.has(STATE_SEASON) else None

    @property
    def hvac_action(self):
        """Return what the device is currently doing."""
        if self.value("funzionamento") == self.mode_off:
            return HVACAction.OFF
        if self.has(STATE_OUTPUT) and not self.is_true(STATE_OUTPUT):
            return HVACAction.IDLE
        if self.season_state is None:
            return HVACAction.HEATING
        return (HVACAction.HEATING, HVACAction.COOLING)[self.is_cooling]
