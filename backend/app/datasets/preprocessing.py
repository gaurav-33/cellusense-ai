"""Dataset finalisation: derived columns shared by importer and generator."""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.geo.spatial import grid_cell_ids
from app.propagation.geo import haversine_distance_array_m
from .schema import MEASUREMENT_COLUMNS

SPATIAL_CELL_SIZE_M = 500.0


def finalize_measurements(df: pd.DataFrame, cell_size_m: float = SPATIAL_CELL_SIZE_M) -> pd.DataFrame:
    """Add derived columns (distance_km, spatial_cell_id), ensure canonical column set and order."""
    out = df.copy()
    for col in MEASUREMENT_COLUMNS:
        if col not in out.columns:
            out[col] = np.nan if col not in ("technology", "band", "indoor_outdoor", "environment_type",
                                             "terrain_category", "cell_id", "propagation_model") else None
    has_bs = out["bs_latitude"].notna() & out["bs_longitude"].notna()
    need = has_bs & out["distance_km"].isna()
    if need.any():
        out.loc[need, "distance_km"] = haversine_distance_array_m(
            out.loc[need, "bs_latitude"].to_numpy(float), out.loc[need, "bs_longitude"].to_numpy(float),
            out.loc[need, "latitude"].to_numpy(float), out.loc[need, "longitude"].to_numpy(float)) / 1000.0
    if len(out):
        out["spatial_cell_id"] = grid_cell_ids(out["latitude"].to_numpy(float), out["longitude"].to_numpy(float),
                                               cell_size_m)
    extra = [c for c in out.columns if c not in MEASUREMENT_COLUMNS]
    return out[list(MEASUREMENT_COLUMNS) + extra].reset_index(drop=True)
