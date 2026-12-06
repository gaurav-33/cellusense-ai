"""Log-distance path loss model.

PL(d) = FSPL(d0) + 10 n log10(d / d0),  d >= d0

The exponent ``n`` is environment dependent. The defaults below are *illustrative
textbook-range values* (Rappaport-style ranges), not calibrated to any network. Fit ``n``
to measured data before trusting absolute numbers.
"""
from __future__ import annotations

import numpy as np

from .exceptions import InvalidInputError
from .fspl import free_space_path_loss_db
from .validation import check_positive, check_range, finalize

ENVIRONMENT_EXPONENTS = {
    "free_space": 2.0,
    "rural": 2.5,
    "suburban": 3.0,
    "urban": 3.5,
    "dense_urban": 4.0,
}
DEFAULT_SHADOW_SIGMA_DB = 8.0


def log_distance_path_loss_db(
    distance_m,
    frequency_mhz,
    exponent: float | None = None,
    environment: str = "urban",
    reference_distance_m: float = 1.0,
):
    if exponent is None:
        if environment not in ENVIRONMENT_EXPONENTS:
            raise InvalidInputError(
                f"unknown environment '{environment}', expected one of {sorted(ENVIRONMENT_EXPONENTS)}"
            )
        exponent = ENVIRONMENT_EXPONENTS[environment]
    check_range("exponent", exponent, 1.5, 6.0, "", "log-distance")
    d0 = float(check_positive("reference_distance_m", reference_distance_m))
    d = check_positive("distance_m", distance_m)
    if np.any(d < d0):
        raise InvalidInputError(f"distance_m must be >= reference distance ({d0} m)")
    pl0 = free_space_path_loss_db(d0 / 1000.0, frequency_mhz)
    return finalize(pl0 + 10.0 * exponent * np.log10(d / d0))
