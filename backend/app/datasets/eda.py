"""Exploratory statistics for a measurement dataset (JSON-serialisable)."""
from __future__ import annotations

import numpy as np
import pandas as pd

HIST_COLUMNS = ("rsrp_dbm", "distance_km", "frequency_mhz", "building_density", "obstruction_loss_db")
SUMMARY_COLUMNS = HIST_COLUMNS + ("tx_power_dbm", "antenna_height_m", "antenna_gain_dbi", "rsrq_db", "sinr_db",
                                  "rssi_dbm")


def _clean(v):
    if isinstance(v, (np.floating, float)):
        return None if not np.isfinite(v) else float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    return v


def outlier_summary(s: pd.Series) -> dict:
    s = s.dropna()
    if len(s) < 8:
        return {"iqr_outliers": 0, "zscore_outliers": 0}
    q1, q3 = s.quantile([0.25, 0.75])
    iqr = q3 - q1
    iqr_count = int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum())
    std = s.std()
    z_count = int((np.abs(s - s.mean()) / std > 4).sum()) if std > 0 else 0
    return {"iqr_outliers": iqr_count, "zscore_outliers": z_count}


def dataset_statistics(df: pd.DataFrame, bins: int = 20) -> dict:
    n = len(df)
    stats: dict = {"n_rows": n, "columns": list(df.columns)}
    stats["missing"] = {c: {"count": int(df[c].isna().sum()), "pct": _clean(100.0 * df[c].isna().mean())}
                        for c in df.columns if n}
    stats["numeric_summary"], stats["outliers"], stats["histograms"] = {}, {}, {}
    for col in SUMMARY_COLUMNS:
        if col in df.columns and df[col].notna().any():
            s = df[col].astype(float)
            d = s.describe()
            stats["numeric_summary"][col] = {k: _clean(d[k]) for k in ("count", "mean", "std", "min", "25%", "50%",
                                                                       "75%", "max")}
            stats["outliers"][col] = outlier_summary(s)
            if col in HIST_COLUMNS:
                counts, edges = np.histogram(s.dropna(), bins=bins)
                stats["histograms"][col] = {"counts": counts.tolist(), "edges": [float(e) for e in edges]}
    for col in ("technology", "environment_type", "terrain_category", "indoor_outdoor", "band", "provenance"):
        if col in df.columns:
            stats.setdefault("categories", {})[col] = {str(k): int(v) for k, v in
                                                       df[col].value_counts(dropna=True).items()}
    if {"latitude", "longitude"}.issubset(df.columns) and n:
        stats["bounds"] = {"min_lat": _clean(df["latitude"].min()), "max_lat": _clean(df["latitude"].max()),
                           "min_lon": _clean(df["longitude"].min()), "max_lon": _clean(df["longitude"].max())}
    if "spatial_cell_id" in df.columns:
        stats["n_spatial_groups"] = int(df["spatial_cell_id"].nunique())
    num = df[[c for c in SUMMARY_COLUMNS if c in df.columns]].select_dtypes("number")
    if "rsrp_dbm" in num.columns and len(num) > 2:
        corr = num.corr(numeric_only=True)["rsrp_dbm"].drop("rsrp_dbm").dropna()
        stats["correlation_with_rsrp"] = {k: _clean(v) for k, v in corr.items()}
    return stats
