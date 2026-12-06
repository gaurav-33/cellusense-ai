"""Preliminary greedy site-placement suggestions that reduce weak-coverage area.

Method: candidate positions are the centroids of weak-coverage clusters plus a seeded sample of
weak cells. Sites are added greedily; each step picks the candidate that turns the most weak cells
into cells at or above the threshold. This is a coverage-only heuristic.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.geo.coverage import AreaSpec, CoverageContext, build_grid, cell_area_km2, compute_coverage
from app.geo.spatial import geodesic_distance_m
from app.optimization.analysis import find_gaps
from app.propagation.vectorized import StationSpec, median_link

RECOMMEND_ASSUMPTIONS = [
    "Suggestions maximise the number of weak grid cells lifted above the threshold using the median propagation estimate.",
    "No terrain, clutter, interference, capacity/traffic, backhaul, site availability, zoning or cost constraints are modelled.",
    "A new site uses the parameters you provide (technology, band, power, height); real deployments need a site survey and drive test.",
    "Candidate locations are limited to a sample of weak cells, so the greedy result is not a global optimum.",
    "Predicted gains are model estimates, not measured improvements.",
]


@dataclass(frozen=True)
class NewSiteSpec:
    technology: str = "LTE"
    frequency_mhz: float = 1800.0
    tx_power_dbm: float = 46.0
    antenna_height_m: float = 35.0
    antenna_gain_dbi: float = 17.0
    bandwidth_mhz: float = 20.0
    scs_khz: int = 15
    environment: str = "urban"


def recommend_sites(stations: list[StationSpec], area: AreaSpec, *, k: int = 3, weak_threshold_dbm: float = -100.0,
                    new_site: NewSiteSpec = NewSiteSpec(), ctx: CoverageContext = CoverageContext(),
                    max_candidates: int = 40, min_separation_m: float = 300.0, seed: int = 0) -> dict:
    if not 1 <= k <= 10:
        raise ValueError("k must be within 1-10")
    grid = build_grid(area)
    lat, lon = grid[0], grid[1]
    base = compute_coverage(stations, area, weak_threshold_dbm=weak_threshold_dbm, ctx=ctx, grid=grid)
    best = np.where(base.valid, base.rsrp_dbm, -np.inf)
    weak = base.weak.copy()
    cell_area = cell_area_km2(base)
    result = {"assumptions": RECOMMEND_ASSUMPTIONS, "weak_area_before_km2": float(weak.sum() * cell_area),
              "suggestions": [], "new_site_parameters": new_site.__dict__}
    if not weak.any():
        result["message"] = "No weak-coverage cells under the current assumptions; no new sites suggested."
        result["weak_area_after_km2"] = 0.0
        return result

    rng = np.random.default_rng(seed)
    gaps = find_gaps(base, min_cells=1)
    cand = [(g["centroid_lat"], g["centroid_lon"]) for g in gaps[:15]]
    weak_idx = np.flatnonzero(weak)
    pick = rng.choice(weak_idx, size=min(max_candidates - len(cand), weak_idx.size), replace=False) if len(cand) < max_candidates else []
    cand += [(float(lat[i]), float(lon[i])) for i in pick]

    chosen: list[tuple[float, float]] = []
    for step in range(k):
        best_choice = None
        for ci, (clat, clon) in enumerate(cand):
            if any(float(geodesic_distance_m(clat, clon, s.lat, s.lon)) < min_separation_m for s in stations) or \
               any(float(geodesic_distance_m(clat, clon, a, b)) < min_separation_m for a, b in chosen):
                continue
            spec = StationSpec(f"NEW-{step + 1}", clat, clon, new_site.technology, new_site.frequency_mhz,
                               new_site.tx_power_dbm, new_site.antenna_height_m, new_site.antenna_gain_dbi,
                               new_site.bandwidth_mhz, new_site.scs_khz, new_site.environment)
            r = median_link(spec, lat, lon, ue_height_m=ctx.ue_height_m, indoor=ctx.indoor,
                            building_type=ctx.building_type, indoor_depth_m=ctx.indoor_depth_m,
                            obstruction_loss_db=ctx.obstruction_loss_db).rsrp_dbm
            r = np.where(np.isfinite(r), r, -np.inf)
            recovered = weak & (r >= weak_threshold_dbm)
            n_rec = int(recovered.sum())
            gain = float(np.mean(np.maximum(r[weak] - best[weak], 0)[np.isfinite(r[weak])])) if n_rec else 0.0
            if best_choice is None or (n_rec, gain) > (best_choice["n"], best_choice["gain"]):
                best_choice = {"n": n_rec, "gain": gain, "lat": clat, "lon": clon, "rsrp": r, "recovered": recovered}
        if best_choice is None or best_choice["n"] == 0:
            result["message"] = (f"Stopped after {step} site(s): no remaining candidate lifts additional weak cells "
                                 "above the threshold under these assumptions.")
            break
        before = float(weak.sum() * cell_area)
        best = np.maximum(best, best_choice["rsrp"])
        weak &= ~best_choice["recovered"]
        chosen.append((best_choice["lat"], best_choice["lon"]))
        result["suggestions"].append({
            "rank": step + 1, "latitude": best_choice["lat"], "longitude": best_choice["lon"],
            "cells_recovered": best_choice["n"], "area_recovered_km2": best_choice["n"] * cell_area,
            "weak_area_after_km2": float(weak.sum() * cell_area), "weak_area_before_step_km2": before,
            "mean_rsrp_gain_db_in_weak_cells": best_choice["gain"],
        })
    result["weak_area_after_km2"] = float(weak.sum() * cell_area)
    result["weak_area_reduction_pct"] = float(100 * (1 - result["weak_area_after_km2"] / result["weak_area_before_km2"])) \
        if result["weak_area_before_km2"] else 0.0
    return result
