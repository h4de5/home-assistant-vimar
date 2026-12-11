"""Platform for climate integration."""

import logging

from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate.const import ClimateEntityFeature
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature

from .climate_variants import detect_variant
from .const import DEVICE_TYPE_CLIMATES as CURR_PLATFORM
from .vimar_entity import VimarEntity, vimar_setup_entry

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry, async_add_devices):
    """Set up the Vimar Climate platform."""
    vimar_setup_entry(VimarClimate, CURR_PLATFORM, hass, entry, async_add_devices)


class VimarClimate(VimarEntity, ClimateEntity):
    """Provides a Vimar climate."""

    def __init__(self, coordinator, device_id: int):
        """Initialize the climate."""
        VimarEntity.__init__(self, coordinator, device_id)
        self._variant = detect_variant(self)
        _LOGGER.info(
            "Vimar climate %s uses variant '%s' (states: %s)",
            self.name,
            self._variant.name,
            ", ".join(sorted((self._device.get("status") or {}).keys())),
        )

    @property
    def entity_platform(self):
        """Return the platform of the entity."""
        return CURR_PLATFORM

    @property
    def is_on(self):
        """Return True if the device is on or completely off."""
        return self._variant.is_on

    @property
    def supported_features(self):
        """Flag supported features."""
        flags = (
            ClimateEntityFeature.TARGET_TEMPERATURE
            | ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.TURN_ON
        )
        if self._variant.supports_fan:
            flags |= ClimateEntityFeature.FAN_MODE
        return flags

    @property
    def native_current_temperature(self):
        """Return current temperature."""
        for key in ("temperatura", "temperatura_misurata"):
            if self.has_state(key):
                value = self.get_state(key)
                if value not in (None, ""):
                    return float(value)
        return None

    @property
    def current_humidity(self):
        """Return current humidity."""
        if self.has_state("umidita"):
            value = self.get_state("umidita")
            if value not in (None, ""):
                return float(value)
        return None

    @property
    def native_target_temperature(self):
        """Return the temperature we try to reach."""
        value = self.get_state("setpoint")
        return float(value) if value not in (None, "") else None

    @property
    def native_target_temperature_step(self):
        """Return the supported step of target temperature."""
        return 0.1

    @property
    def target_temperature_step(self):
        """Return the supported step of target temperature.

        Home Assistant reads this name, not the native_ variant; without it the frontend
        falls back to 0.5 °C steps.
        """
        return self.native_target_temperature_step

    @property
    def native_temperature_unit(self):
        """Return unit of temperature measurement for the system."""
        if self.has_state("unita"):
            return (UnitOfTemperature.FAHRENHEIT, UnitOfTemperature.CELSIUS)[
                self.get_state("unita") == "0"
            ]
        return UnitOfTemperature.CELSIUS

    @property
    def hvac_mode(self):
        """Return current hvac mode."""
        return self._variant.hvac_mode

    @property
    def hvac_modes(self):
        """Return available hvac modes for this device variant."""
        return self._variant.hvac_modes

    @property
    def hvac_action(self):
        """Return current HVAC action."""
        return self._variant.hvac_action

    @property
    def fan_modes(self):
        """Return available fan modes."""
        return self._variant.fan_modes

    @property
    def fan_mode(self):
        """Return current fan mode."""
        return self._variant.fan_mode

    async def async_set_fan_mode(self, fan_mode):
        """Set new target fan mode."""
        _LOGGER.info("Vimar Climate setting fan_mode: %s", fan_mode)
        plan = self._variant.fan_plan(fan_mode)
        if plan:
            await self.async_change_state_sequence(plan)

    async def async_set_hvac_mode(self, hvac_mode):
        """Set new target hvac mode."""
        _LOGGER.info(
            "Vimar Climate %s set_hvac_mode=%s (variant=%s)",
            self.name,
            hvac_mode,
            self._variant.name,
        )
        plan = self._variant.save_plan(hvac_mode=hvac_mode)
        if plan:
            await self.async_change_state_sequence(plan)

    async def async_set_temperature(self, **kwargs) -> None:
        """Set new target temperature."""
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        temperature = float(temperature)
        _LOGGER.info(
            "Vimar Climate %s set_temperature=%s (variant=%s, current_hvac=%s)",
            self.name,
            temperature,
            self._variant.name,
            self.hvac_mode,
        )
        plan = self._variant.save_plan(target_temperature=temperature)
        if plan:
            await self.async_change_state_sequence(plan)

    # helpers (kept for compatibility with existing code paths)
    @property
    def climate_type(self):
        """Return type name of the active climate variant."""
        return self._variant.name

    def get_const_value(self, const):
        """Compatibility shim. Prefer variant.save_plan()."""
        return const
