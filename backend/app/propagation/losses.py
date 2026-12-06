"""Additional loss terms: shadow fading and outdoor-to-indoor (O2I) building penetration.

O2I follows TR 38.901 Table 7.4.3-1/-2 (f in GHz):
  L_glass = 2 + 0.2 f,  L_IIRglass = 23 + 0.3 f,  L_concrete = 5 + 4 f
  low-loss : PL_tw = 5 - 10 log10(0.3*10^(-L_glass/10)    + 0.7*10^(-L_concrete/10)), sigma 4.4 dB
  high-loss: PL_tw = 5 - 10 log10(0.7*10^(-L_IIRglass/10) + 0.3*10^(-L_concrete/10)), sigma 6.5 dB
  PL_in = 0.5 dB/m * indoor depth
The spec draws the indoor depth randomly; here it is an explicit input.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .exceptions import InvalidInputError
from .validation import check_range

BUILDING_TYPES = ("low_loss", "high_loss")


@dataclass(frozen=True)
class PenetrationLoss:
    mean_db: float
    sigma_db: float


def o2i_penetration_loss(frequency_mhz: float, building_type: str = "low_loss", depth_m: float = 5.0) -> PenetrationLoss:
    if building_type not in BUILDING_TYPES:
        raise InvalidInputError(f"building_type must be one of {BUILDING_TYPES}")
    f = float(check_range("frequency_mhz", frequency_mhz, 500.0, 100_000.0, "MHz", "O2I penetration")) / 1000.0
    depth = float(check_range("indoor depth_m", depth_m, 0.0, 25.0, "m", "O2I penetration"))
    l_glass, l_iir, l_concrete = 2 + 0.2 * f, 23 + 0.3 * f, 5 + 4 * f
    if building_type == "low_loss":
        mix = 0.3 * 10 ** (-l_glass / 10) + 0.7 * 10 ** (-l_concrete / 10)
        sigma = 4.4
    else:
        mix = 0.7 * 10 ** (-l_iir / 10) + 0.3 * 10 ** (-l_concrete / 10)
        sigma = 6.5
    pl_tw = 5.0 - 10.0 * np.log10(mix)
    return PenetrationLoss(mean_db=float(pl_tw + 0.5 * depth), sigma_db=sigma)


def shadow_fading_db(sigma_db: float, size=None, rng: np.random.Generator | None = None):
    """Zero-mean log-normal shadow fading (Gaussian in dB). Pass a seeded ``rng`` for reproducibility."""
    if sigma_db < 0 or not np.isfinite(sigma_db):
        raise InvalidInputError("sigma_db must be a finite, non-negative number")
    rng = rng if rng is not None else np.random.default_rng()
    return rng.normal(0.0, sigma_db, size)
