"""Liquid water in the constant-enthalpy approximation specified by docs/03."""
from enum import StrEnum
from math import isfinite, log

from .constants import (GAS_CONSTANT_J_MOL_K, NORMAL_BOILING_TEMP_K, TRIPLE_PRESSURE_ATM,
                        TRIPLE_TEMP_K, VAPORIZATION_J_MOL)


class WaterPhase(StrEnum):
    SUBLIMATION_ZONE = "SUBLIMATION_ZONE"
    FROZEN = "FROZEN"
    LIQUID = "LIQUID"
    BOILING = "BOILING"


def boiling_point_k(pressure_atm: float) -> float | None:
    if not isfinite(pressure_atm) or pressure_atm < 0:
        raise ValueError("Expected finite non-negative pressure in atm")
    if pressure_atm < TRIPLE_PRESSURE_ATM:
        return None
    inverse_temp_per_k = (1 / NORMAL_BOILING_TEMP_K
                          - GAS_CONSTANT_J_MOL_K / VAPORIZATION_J_MOL * log(pressure_atm))
    if inverse_temp_per_k <= 0:
        raise ValueError("Pressure outside boiling-point approximation")
    return 1 / inverse_temp_per_k


def water_phase(pressure_atm: float, temp_k: float) -> WaterPhase:
    if not isfinite(temp_k) or temp_k < 0:
        raise ValueError("Expected finite non-negative temperature in K")
    boiling_temp_k = boiling_point_k(pressure_atm)
    if boiling_temp_k is None:
        return WaterPhase.SUBLIMATION_ZONE
    if temp_k < TRIPLE_TEMP_K:
        return WaterPhase.FROZEN
    if temp_k > boiling_temp_k:
        return WaterPhase.BOILING
    return WaterPhase.LIQUID


def liquid_water_viable(pressure_atm: float, temp_k: float) -> bool:
    return water_phase(pressure_atm, temp_k) == WaterPhase.LIQUID
