"""Okumura-Hata (150-1500 MHz) and COST-231 Hata (1500-2000 MHz) macrocell models.

Both are empirical, for *macro* base stations well above rooftops. Inputs outside the
validity ranges raise ``OutOfRangeError`` instead of silently extrapolating.

Okumura-Hata (urban, small/medium city):
  PL = 69.55 + 26.16 log f - 13.82 log hb - a(hm) + (44.9 - 6.55 log hb) log d
COST-231 Hata:
  PL = 46.3 + 33.9 log f - 13.82 log hb - a(hm) + (44.9 - 6.55 log hb) log d + Cm
with f in MHz, hb/hm in m, d in km, Cm = 0 dB (medium city / suburban), 3 dB (metropolitan).
"""
from __future__ import annotations

import numpy as np

from .exceptions import InvalidInputError
from .validation import check_range, finalize

OKUMURA_ENVIRONMENTS = ("urban_large", "urban", "suburban", "open")
COST231_ENVIRONMENTS = ("urban", "suburban", "metropolitan")


def _check_geometry(model, f_range, distance_km, frequency_mhz, bs_height_m, ue_height_m):
    f = check_range("frequency_mhz", frequency_mhz, f_range[0], f_range[1], "MHz", model)
    d = check_range("distance_km", distance_km, 1.0, 20.0, "km", model)
    hb = check_range("bs_height_m", bs_height_m, 30.0, 200.0, "m", model)
    hm = check_range("ue_height_m", ue_height_m, 1.0, 10.0, "m", model)
    return f, d, hb, hm


def _mobile_correction(f, hm, large_city: bool):
    if large_city:
        return np.where(
            f >= 300,
            3.2 * np.log10(11.75 * hm) ** 2 - 4.97,
            8.29 * np.log10(1.54 * hm) ** 2 - 1.1,
        )
    return (1.1 * np.log10(f) - 0.7) * hm - (1.56 * np.log10(f) - 0.8)


def okumura_hata_path_loss_db(distance_km, frequency_mhz, bs_height_m, ue_height_m=1.5, environment="urban"):
    if environment not in OKUMURA_ENVIRONMENTS:
        raise InvalidInputError(f"environment must be one of {OKUMURA_ENVIRONMENTS}")
    f, d, hb, hm = _check_geometry(
        "Okumura-Hata", (150.0, 1500.0), distance_km, frequency_mhz, bs_height_m, ue_height_m
    )
    a_hm = _mobile_correction(f, hm, environment == "urban_large")
    pl = (
        69.55 + 26.16 * np.log10(f) - 13.82 * np.log10(hb) - a_hm
        + (44.9 - 6.55 * np.log10(hb)) * np.log10(d)
    )
    if environment == "suburban":
        pl = pl - 2.0 * np.log10(f / 28.0) ** 2 - 5.4
    elif environment == "open":
        pl = pl - 4.78 * np.log10(f) ** 2 + 18.33 * np.log10(f) - 40.94
    return finalize(pl)


def cost231_hata_path_loss_db(distance_km, frequency_mhz, bs_height_m, ue_height_m=1.5, environment="urban"):
    """COST-231 Hata. Rural/open terrain is not part of the model and is rejected."""
    if environment not in COST231_ENVIRONMENTS:
        raise InvalidInputError(
            f"COST-231 Hata supports environments {COST231_ENVIRONMENTS}; "
            f"'{environment}' is not covered by the model"
        )
    f, d, hb, hm = _check_geometry(
        "COST-231 Hata", (1500.0, 2000.0), distance_km, frequency_mhz, bs_height_m, ue_height_m
    )
    metropolitan = environment == "metropolitan"
    a_hm = _mobile_correction(f, hm, metropolitan)
    cm = 3.0 if metropolitan else 0.0
    pl = (
        46.3 + 33.9 * np.log10(f) - 13.82 * np.log10(hb) - a_hm
        + (44.9 - 6.55 * np.log10(hb)) * np.log10(d) + cm
    )
    return finalize(pl)
