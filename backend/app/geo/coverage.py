"""Coverage engine: best-server RSRP grids, weak-area polygons, tower distances, 4G/5G comparison.

Two prediction methods:
  * ``physics`` - propagation-engine median RSRP (vectorised, works for any in-range band)
  * ``ml``      - the active trained model; refuses to extrapolate outside its training support

Cells where no propagation model is valid (too close / too far for every applicable model) get NaN
and are reported as ``outside model validity``; they are never silently counted as covered or weak.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Optional

import numpy as np
import pandas as pd

from app.propagation.geo import haversine_distance_array_m
from app.propagation.vectorized import MODEL_NAMES, StationSpec, median_link
from .spatial import M_PER_DEG, geodesic_distance_m, make_grid

MAX_CELLS = 12_000
STRONG_DBM = -90.0
DEFAULT_WEAK_DBM = -100.0


@dataclass(frozen=True)
class AreaSpec:
    min_lat: float
    min_lon: float
    max_lat: float
    max_lon: float
    resolution_m: float = 250.0


@dataclass(frozen=True)
class CoverageContext:
    """Environment assumptions applied uniformly to every grid cell."""
    ue_height_m: float = 1.5
    indoor: bool = False
    building_type: str = "low_loss"
    indoor_depth_m: float = 5.0
    obstruction_loss_db: float = 0.0
    building_density: float = 0.5   # used by the ML method only
    terrain_category: str = "flat"  # used by the ML method only


@dataclass
class CoverageResult:
    lat: np.ndarray
    lon: np.ndarray
    rsrp_dbm: np.ndarray            # best-server RSRP, NaN where no model is valid
    serving_index: np.ndarray       # index into stations, -1 where invalid
    per_station_rsrp: np.ndarray    # shape (S, N)
    shape: tuple
    cell_deg: tuple
    stations: list
    method: str
    weak_threshold_dbm: float
    model_counts: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)

    @property
    def valid(self) -> np.ndarray:
        return np.isfinite(self.rsrp_dbm)

    @property
    def weak(self) -> np.ndarray:
        return self.valid & (self.rsrp_dbm < self.weak_threshold_dbm)


def build_grid(area: AreaSpec):
    lat, lon, shape, cell_deg = make_grid(area.min_lat, area.min_lon, area.max_lat, area.max_lon, area.resolution_m,
                                          max_cells=MAX_CELLS)
    if lat.size < 4:
        raise ValueError("grid too small; decrease resolution_m or enlarge the area")
    return lat, lon, shape, cell_deg


def _ml_rsrp(station: StationSpec, lat, lon, ctx: CoverageContext, bundle: dict) -> np.ndarray:
    from app.ml.registry import predict_frame, support_issue
    issue = support_issue(bundle, station.frequency_mhz)
    if issue:
        raise ValueError(f"ML method unavailable for station {station.station_id}: {issue}. Use method='physics'.")
    d_km = haversine_distance_array_m(station.lat, station.lon, lat, lon) / 1000.0
    lo, hi = bundle["training_support"]["distance_km"]
    inside = (d_km >= lo) & (d_km <= hi)
    out = np.full(lat.shape, np.nan)
    if inside.any():
        n = int(inside.sum())
        df = pd.DataFrame({
            "latitude": lat[inside], "longitude": lon[inside], "bs_latitude": station.lat, "bs_longitude": station.lon,
            "distance_km": d_km[inside], "frequency_mhz": station.frequency_mhz, "tx_power_dbm": station.tx_power_dbm,
            "antenna_height_m": station.antenna_height_m, "antenna_gain_dbi": station.antenna_gain_dbi,
            "base_station_height": np.nan, "building_density": ctx.building_density,
            "indoor_outdoor": "indoor" if ctx.indoor else "outdoor", "environment_type": station.environment,
            "terrain_category": ctx.terrain_category, "obstruction_loss_db": ctx.obstruction_loss_db}, index=range(n))
        out[inside] = predict_frame(bundle, df)["rsrp_dbm"]
    return out


def compute_coverage(stations: list[StationSpec], area: AreaSpec, *, method: str = "physics",
                     weak_threshold_dbm: float = DEFAULT_WEAK_DBM, ctx: CoverageContext = CoverageContext(),
                     ml_bundle: Optional[dict] = None, grid=None) -> CoverageResult:
    if not stations:
        raise ValueError("at least one base station is required")
    if len(stations) > 60:
        raise ValueError("at most 60 base stations per analysis")
    if method not in ("physics", "ml"):
        raise ValueError("method must be 'physics' or 'ml'")
    if method == "ml" and ml_bundle is None:
        raise ValueError("method='ml' requires a trained model")
    lat, lon, shape, cell_deg = grid if grid is not None else build_grid(area)

    per_station = np.full((len(stations), lat.size), np.nan)
    counts: dict[str, int] = {}
    for i, st in enumerate(stations):
        if method == "physics":
            link = median_link(st, lat, lon, ue_height_m=ctx.ue_height_m, indoor=ctx.indoor,
                               building_type=ctx.building_type, indoor_depth_m=ctx.indoor_depth_m,
                               obstruction_loss_db=ctx.obstruction_loss_db)
            per_station[i] = link.rsrp_dbm
            for k, v in link.model_counts().items():
                counts[k] = counts.get(k, 0) + v
        else:
            per_station[i] = _ml_rsrp(st, lat, lon, ctx, ml_bundle)
    filled = np.where(np.isnan(per_station), -np.inf, per_station)
    serving = filled.argmax(axis=0)
    best = filled.max(axis=0)
    invalid = ~np.isfinite(best)
    best = np.where(invalid, np.nan, best)
    serving = np.where(invalid, -1, serving)
    notes = []
    if method == "ml":
        notes.append("ML method: cells beyond the trained distance range are reported as outside model validity")
    return CoverageResult(lat=lat, lon=lon, rsrp_dbm=best, serving_index=serving, per_station_rsrp=per_station,
                          shape=shape, cell_deg=cell_deg, stations=list(stations), method=method,
                          weak_threshold_dbm=weak_threshold_dbm, model_counts=counts, notes=notes)


def cell_area_km2(result: CoverageResult) -> float:
    dlat, dlon = result.cell_deg
    lat0 = float(np.mean(result.lat))
    return (dlat * M_PER_DEG) * (dlon * M_PER_DEG * math.cos(math.radians(lat0))) / 1e6


def summarize(result: CoverageResult) -> dict:
    n = int(result.lat.size)
    valid = result.valid
    nv = int(valid.sum())
    r = result.rsrp_dbm[valid]
    a = cell_area_km2(result)
    thr = result.weak_threshold_dbm
    pct = lambda m: float(100.0 * m.sum() / nv) if nv else None  # noqa: E731
    strong, weak = r >= STRONG_DBM, r < thr
    summary = {
        "method": result.method, "n_cells": n, "n_evaluated_cells": nv, "n_cells_outside_model_validity": n - nv,
        "cell_area_km2": a, "area_km2": a * n, "weak_threshold_dbm": thr,
        "mean_rsrp_dbm": float(r.mean()) if nv else None, "median_rsrp_dbm": float(np.median(r)) if nv else None,
        "min_rsrp_dbm": float(r.min()) if nv else None, "max_rsrp_dbm": float(r.max()) if nv else None,
        "pct_strong": pct(strong), "pct_moderate": pct(~strong & ~weak), "pct_weak": pct(weak),
        "strong_definition": f"RSRP >= {STRONG_DBM:g} dBm", "weak_definition": f"RSRP < {thr:g} dBm",
        "weak_area_km2": float(weak.sum() * a), "model_usage_cell_station_pairs": result.model_counts,
        "serving_cells_per_station": {st.station_id: int(np.sum(result.serving_index == i))
                                      for i, st in enumerate(result.stations)},
        "notes": result.notes,
    }
    return summary


def weak_area_geojson(result: CoverageResult) -> dict:
    """Union of weak grid cells as a GeoJSON geometry, with area computed in a local UTM projection."""
    import geopandas as gpd
    import shapely

    mask = result.weak
    if not mask.any():
        return {"geometry": None, "area_km2": 0.0, "n_polygons": 0}
    dlat, dlon = result.cell_deg
    lat, lon = result.lat[mask], result.lon[mask]
    boxes = shapely.box(lon - dlon / 2, lat - dlat / 2, lon + dlon / 2, lat + dlat / 2)
    union = shapely.union_all(boxes)
    gdf = gpd.GeoDataFrame(geometry=[union], crs="EPSG:4326")
    area_km2 = float(gdf.to_crs(gdf.estimate_utm_crs()).area.iloc[0] / 1e6)
    geom = shapely.geometry.mapping(union)
    return {"geometry": geom, "area_km2": area_km2, "n_polygons": len(union.geoms) if hasattr(union, "geoms") else 1}


def distance_to_stations(lat: float, lon: float, stations: list[StationSpec]) -> list[dict]:
    """Geodesic (WGS84) distance from a point to each tower, nearest first."""
    out = [{"station_id": s.station_id, "technology": s.technology, "frequency_mhz": s.frequency_mhz,
            "distance_m": float(geodesic_distance_m(lat, lon, s.lat, s.lon))} for s in stations]
    return sorted(out, key=lambda d: d["distance_m"])


def station_comparison(result: CoverageResult) -> list[dict]:
    """Per-station footprint: cells served, standalone coverage and exclusive coverage."""
    thr = result.weak_threshold_dbm
    nv = max(int(result.valid.sum()), 1)
    covered_by = np.nan_to_num(result.per_station_rsrp, nan=-np.inf) >= thr
    n_cov = covered_by.sum(axis=0)
    rows = []
    for i, st in enumerate(result.stations):
        served = result.serving_index == i
        rows.append({
            "station_id": st.station_id, "technology": st.technology, "frequency_mhz": st.frequency_mhz,
            "tx_power_dbm": st.tx_power_dbm, "antenna_height_m": st.antenna_height_m,
            "cells_served": int(served.sum()),
            "mean_rsrp_when_serving_dbm": float(result.rsrp_dbm[served].mean()) if served.any() else None,
            "standalone_coverage_pct": float(100.0 * covered_by[i].sum() / nv),
            "exclusive_coverage_pct": float(100.0 * np.sum(covered_by[i] & (n_cov == 1)) / nv),
        })
    return rows


def compact_grid(result: CoverageResult) -> dict:
    """JSON payload for maps: parallel arrays, RSRP rounded to 0.1 dB, null where not evaluated."""
    return {
        "lat": np.round(result.lat, 6).tolist(), "lon": np.round(result.lon, 6).tolist(),
        "rsrp_dbm": [None if not np.isfinite(v) else round(float(v), 1) for v in result.rsrp_dbm],
        "serving_index": result.serving_index.tolist(), "cell_deg": list(result.cell_deg), "shape": list(result.shape),
    }


def compare_technologies(stations: list[StationSpec], area: AreaSpec, **kwargs) -> dict:
    """4G vs 5G coverage on the same grid, plus per-cell RSRP difference (NR - LTE)."""
    grid = build_grid(area)
    results, summaries = {}, {}
    for tech in ("LTE", "NR"):
        subset = [s for s in stations if s.technology == tech]
        if subset:
            results[tech] = compute_coverage(subset, area, grid=grid, **kwargs)
            summaries[tech] = summarize(results[tech])
    out = {"summaries": summaries, "grid": None, "difference": None}
    if len(results) == 2:
        diff = results["NR"].rsrp_dbm - results["LTE"].rsrp_dbm
        both = np.isfinite(diff)
        out["difference"] = {
            "definition": "NR best-server RSRP minus LTE best-server RSRP (dB), cells valid in both",
            "n_cells": int(both.sum()),
            "mean_db": float(diff[both].mean()) if both.any() else None,
            "pct_cells_nr_stronger": float(100 * np.mean(diff[both] > 0)) if both.any() else None,
            "values_db": [None if not np.isfinite(v) else round(float(v), 1) for v in diff],
        }
        out["grid"] = {"lat": np.round(results["LTE"].lat, 6).tolist(), "lon": np.round(results["LTE"].lon, 6).tolist(),
                       "cell_deg": list(results["LTE"].cell_deg), "shape": list(results["LTE"].shape)}
    return out
