"""Small shared input-validation helpers (scalar or numpy-array friendly)."""
from __future__ import annotations

from typing import Any

import numpy as np

from .exceptions import InvalidInputError, OutOfRangeError


def finalize(value: Any) -> Any:
    """Return a Python float for 0-d results, otherwise an ndarray."""
    return float(value) if np.ndim(value) == 0 else np.asarray(value, dtype=float)


def as_finite(name: str, value: Any) -> np.ndarray:
    arr = np.asarray(value, dtype=float)
    if not np.all(np.isfinite(arr)):
        raise InvalidInputError(f"{name} must be finite (got NaN/inf)")
    return arr


def check_positive(name: str, value: Any) -> np.ndarray:
    arr = as_finite(name, value)
    if np.any(arr <= 0):
        raise InvalidInputError(f"{name} must be > 0")
    return arr


def check_range(name: str, value: Any, low: float, high: float, unit: str, model: str) -> np.ndarray:
    arr = as_finite(name, value)
    if np.any(arr < low) or np.any(arr > high):
        raise OutOfRangeError(
            f"{name} is outside the {model} validity range [{low}, {high}] {unit}".replace("  ", " ")
        )
    return arr
