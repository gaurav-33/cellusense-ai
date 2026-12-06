"""Feature definitions and feature-frame construction (shared by training and prediction)."""
from __future__ import annotations

import numpy as np
import pandas as pd

NUMERIC_FEATURES = [
    "distance_km", "log10_distance_km", "frequency_mhz", "tx_power_dbm", "antenna_height_m", "antenna_gain_dbi",
    "building_density", "obstruction_loss_db", "base_station_height",
    "user_location_latitude", "user_location_longitude",
]
CATEGORICAL_FEATURES = ["indoor_outdoor", "environment_type", "terrain_category"]
COORDINATE_FEATURES = ("user_location_latitude", "user_location_longitude")
ALL_FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
UNKNOWN_CATEGORY = "unknown"


def feature_lists(include_coordinates: bool = True) -> tuple[list[str], list[str]]:
    num = [c for c in NUMERIC_FEATURES if include_coordinates or c not in COORDINATE_FEATURES]
    return num, list(CATEGORICAL_FEATURES)


def build_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Map a canonical measurement frame onto model input features. Missing categoricals become the
    explicit category 'unknown'; missing numerics stay NaN and are imputed inside the model pipeline."""
    out = pd.DataFrame(index=df.index)
    out["distance_km"] = pd.to_numeric(df.get("distance_km"), errors="coerce")
    out["log10_distance_km"] = np.log10(out["distance_km"].clip(lower=1e-3))
    for col in ("frequency_mhz", "tx_power_dbm", "antenna_height_m", "antenna_gain_dbi", "building_density",
                "obstruction_loss_db", "base_station_height"):
        out[col] = pd.to_numeric(df.get(col), errors="coerce") if col in df else np.nan
    out["user_location_latitude"] = pd.to_numeric(df.get("latitude"), errors="coerce")
    out["user_location_longitude"] = pd.to_numeric(df.get("longitude"), errors="coerce")
    for col in CATEGORICAL_FEATURES:
        s = df[col] if col in df else pd.Series(None, index=df.index, dtype=object)
        out[col] = s.astype(object).where(s.notna(), UNKNOWN_CATEGORY)
    return out[ALL_FEATURES]


REQUIRED_FOR_TRAINING = ("distance_km", "frequency_mhz", "latitude", "longitude")


def training_mask(df: pd.DataFrame, target: str) -> tuple[pd.Series, dict]:
    """Rows usable for training and counts of why others are excluded."""
    reasons, ok = {}, pd.Series(True, index=df.index)
    for col in (target,) + REQUIRED_FOR_TRAINING:
        bad = df[col].isna() if col in df else pd.Series(True, index=df.index)
        if col == "distance_km" and col in df:
            bad = bad | (df[col] <= 0)
        if bad.any():
            reasons[f"missing/invalid {col}"] = int(bad.sum())
        ok &= ~bad
    return ok, reasons
