"""3GPP TR 38.901 path-loss models: Urban Macro (UMa) and Urban Micro street canyon (UMi).

Formulas follow TR 38.901 Table 7.4.1-1 (fc in GHz, distances in m). Implemented
deterministically: the effective environment height h_E is fixed at 1.0 m (the spec draws
it randomly for UMa) and LOS/NLOS is chosen by the caller or by the LOS probability.

Validity enforced here: 0.5-100 GHz, 10 m <= d2D <= 5 km, 1.5 m <= h_UT <= 22.5 m.
The spec fixes h_BS = 25 m (UMa) and 10 m (UMi); other heights are computed but flagged
in ``warnings``. RMa (rural) is NOT implemented.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np

from .validation import check_range, finalize

SPEED_OF_LIGHT = 299_792_458.0
EFFECTIVE_ENV_HEIGHT_M = 1.0
NOMINAL_BS_HEIGHT_M = {"UMa": 25.0, "UMi": 10.0}
SHADOW_SIGMA_DB = {("UMa", True): 4.0, ("UMa", False): 6.0, ("UMi", True): 4.0, ("UMi", False): 7.82}


class Scenario(str, Enum):
    UMA = "UMa"
    UMI = "UMi"


@dataclass(frozen=True)
class PathLoss38901:
    path_loss_db: object  # float or ndarray
    shadow_sigma_db: object
    los: object
    scenario: Scenario
    breakpoint_distance_m: float
    warnings: tuple


def breakpoint_distance_m(bs_height_m: float, ut_height_m: float, frequency_ghz: float) -> float:
    """d'_BP = 4 h'_BS h'_UT fc / c with h' = h - h_E and fc in Hz."""
    h_bs = bs_height_m - EFFECTIVE_ENV_HEIGHT_M
    h_ut = ut_height_m - EFFECTIVE_ENV_HEIGHT_M
    return 4.0 * h_bs * h_ut * frequency_ghz * 1e9 / SPEED_OF_LIGHT


def los_probability(scenario: Scenario, distance_2d_m, ut_height_m: float = 1.5):
    """LOS probability per TR 38.901 Table 7.4.2-1 (UMa, UMi street canyon)."""
    d = np.asarray(distance_2d_m, dtype=float)
    d_safe = np.maximum(d, 18.0)
    if Scenario(scenario) == Scenario.UMA:
        base = 18.0 / d_safe + np.exp(-d_safe / 63.0) * (1.0 - 18.0 / d_safe)
        c_prime = 0.0 if ut_height_m <= 13.0 else ((ut_height_m - 13.0) / 10.0) ** 1.5
        prob = base * (1.0 + c_prime * 1.25 * (d_safe / 100.0) ** 3 * np.exp(-d_safe / 150.0))
    else:
        prob = 18.0 / d_safe + np.exp(-d_safe / 36.0) * (1.0 - 18.0 / d_safe)
    return finalize(np.where(d <= 18.0, 1.0, np.clip(prob, 0.0, 1.0)))


def path_loss_38901(
    scenario: Scenario,
    distance_2d_m,
    frequency_mhz: float,
    bs_height_m: float,
    ut_height_m: float = 1.5,
    los=True,
) -> PathLoss38901:
    scenario = Scenario(scenario)
    model = f"TR 38.901 {scenario.value}"
    d2d = check_range("distance_2d_m", distance_2d_m, 10.0, 5000.0, "m", model)
    fc = float(check_range("frequency_mhz", frequency_mhz, 500.0, 100_000.0, "MHz", model)) / 1000.0
    h_bs = float(check_range("bs_height_m", bs_height_m, 3.0, 150.0, "m", model))
    h_ut = float(check_range("ut_height_m", ut_height_m, 1.5, 22.5, "m", model))

    warnings = []
    nominal = NOMINAL_BS_HEIGHT_M[scenario.value]
    if abs(h_bs - nominal) > 1e-9:
        warnings.append(
            f"TR 38.901 {scenario.value} specifies h_BS = {nominal:g} m; formulas applied with {h_bs:g} m"
        )

    d3d = np.sqrt(d2d**2 + (h_bs - h_ut) ** 2)
    d_bp = breakpoint_distance_m(h_bs, h_ut, fc)
    log_fc = 20.0 * np.log10(fc)

    if scenario == Scenario.UMA:
        pl1 = 28.0 + 22.0 * np.log10(d3d) + log_fc
        pl2 = 28.0 + 40.0 * np.log10(d3d) + log_fc - 9.0 * np.log10(d_bp**2 + (h_bs - h_ut) ** 2)
        pl_los = np.where(d2d <= d_bp, pl1, pl2)
        pl_nlos_prime = 13.54 + 39.08 * np.log10(d3d) + log_fc - 0.6 * (h_ut - 1.5)
    else:
        pl1 = 32.4 + 21.0 * np.log10(d3d) + log_fc
        pl2 = 32.4 + 40.0 * np.log10(d3d) + log_fc - 9.5 * np.log10(d_bp**2 + (h_bs - h_ut) ** 2)
        pl_los = np.where(d2d <= d_bp, pl1, pl2)
        pl_nlos_prime = 35.3 * np.log10(d3d) + 22.4 + 21.3 * np.log10(fc) - 0.3 * (h_ut - 1.5)

    pl_nlos = np.maximum(pl_los, pl_nlos_prime)
    los_arr = np.asarray(los, dtype=bool)
    path_loss = np.where(los_arr, pl_los, pl_nlos)
    sigma = np.where(
        los_arr, SHADOW_SIGMA_DB[(scenario.value, True)], SHADOW_SIGMA_DB[(scenario.value, False)]
    )
    return PathLoss38901(
        path_loss_db=finalize(path_loss),
        shadow_sigma_db=finalize(sigma),
        los=los if np.ndim(los_arr) else bool(los_arr),
        scenario=scenario,
        breakpoint_distance_m=float(d_bp),
        warnings=tuple(warnings),
    )
