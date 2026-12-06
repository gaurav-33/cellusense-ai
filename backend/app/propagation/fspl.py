"""Free Space Path Loss.

FSPL(dB) = 32.45 + 20 log10(d_km) + 20 log10(f_MHz)

Idealised line-of-sight with no obstructions: a *lower bound* on loss, used as a
baseline and for sanity checks, not as a realistic urban model.
"""
from __future__ import annotations

import numpy as np

from .validation import check_positive, finalize


def free_space_path_loss_db(distance_km, frequency_mhz):
    d = check_positive("distance_km", distance_km)
    f = check_positive("frequency_mhz", frequency_mhz)
    return finalize(32.45 + 20.0 * np.log10(d) + 20.0 * np.log10(f))
