"""Climate device variants.

Each variant models one family of VIMAR climate devices. The browser web UI
is the protocol reference; see docs/bus-protocol.md and docs/climate-variants.md.
"""

from .base import ClimateVariant, StateWrite
from .fancoil import FancoilClimate
from .thermostat import ThermostatClimate

VARIANTS = (FancoilClimate, ThermostatClimate)


def detect_variant(entity) -> ClimateVariant:
    """Pick the variant that matches the device state layout."""
    for variant_cls in VARIANTS:
        variant = variant_cls(entity)
        if variant.matches():
            return variant
    return ThermostatClimate(entity)
