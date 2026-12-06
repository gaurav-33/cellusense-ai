"""Network analysis: weak areas, coverage gaps, band / antenna height / power what-if comparisons.

All results are PHYSICS-MODEL estimates on a grid under uniform environment assumptions. They are
not measurements of any real network and ignore terrain, clutter maps, interference, load and
capacity. Use them to compare scenarios relative to each other, not as absolute coverage claims.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Optional

import numpy as np
from scipy import ndimage

from app.datasets.schema import BAND_CATALOG
from app.geo.coverage import (AreaSpec, CoverageContext, CoverageResult, build_grid, cell_area_km2,
                              compute_coverage, station_comparison, summarize)
from app.geo.spatial import geodesic_distance_m
from app.propagation.vectorized import StationSpec

ASSUMPTIONS = [
    "RSRP is the propagation-engine median (no random shadow fading) with a single environment assumption for the whole area.",
    "No terrain/DEM, clutter map, interference (SINR), traffic load or capacity data is used.",
    "Cells where no propagation model is valid are excluded, not counted as weak.",
    "Scenarios keep total transmit power fixed; wider channel bandwidth spreads power over more resource elements and lowers per-RE RSRP.",
    "Results rank scenarios against each other; they are not validated against real network measurements.",
]

SCENARIO_LIMIT = 8


def find_gaps(result: CoverageResult, min_cells: int = 3) -> list[dict]:
    """Connected clusters (8-neighbour) of weak cells."""
    ny, nx = result.shape
    mask2d = result.weak.reshape(ny, nx)
    labels, n = ndimage.label(mask2d, structure=np.ones((3, 3)))
    area = cell_area_km2(result)
    lat2d, lon2d = result.lat.reshape(ny, nx), result.lon.reshape(ny, nx)
    rsrp2d = result.rsrp_dbm.reshape(ny, nx)
    gaps = []
    for lab in range(1, n + 1):
        m = labels == lab
        cnt = int(m.sum())
        if cnt < min_cells:
            continue
        # Representative point = the weak cell closest to the cluster centroid. A plain centroid of a
        # ring-shaped gap would fall on the tower in the middle, which is not a weak location.
        mlat, mlon = lat2d[m], lon2d[m]
        k = int(np.argmin((mlat - mlat.mean()) ** 2 + ((mlon - mlon.mean()) * np.cos(np.radians(mlat.mean()))) ** 2))
        clat, clon = float(mlat[k]), float(mlon[k])
        nearest = min(float(geodesic_distance_m(clat, clon, s.lat, s.lon)) for s in result.stations)
        gaps.append({"centroid_lat": clat, "centroid_lon": clon, "n_cells": cnt, "area_km2": cnt * area,
                     "mean_rsrp_dbm": float(rsrp2d[m].mean()), "min_rsrp_dbm": float(rsrp2d[m].min()),
                     "nearest_station_m": nearest})
    return sorted(gaps, key=lambda g: -g["n_cells"])


def _scenario_row(label: str, stations: list[StationSpec], area: AreaSpec, grid, weak: float, ctx: CoverageContext,
                  extra: Optional[dict] = None) -> dict:
    res = compute_coverage(stations, area, weak_threshold_dbm=weak, ctx=ctx, grid=grid)
    s = summarize(res)
    row = {"scenario": label, "mean_rsrp_dbm": s["mean_rsrp_dbm"], "pct_strong": s["pct_strong"],
           "pct_moderate": s["pct_moderate"], "pct_weak": s["pct_weak"], "weak_area_km2": s["weak_area_km2"],
           "n_cells_outside_model_validity": s["n_cells_outside_model_validity"],
           "models_used": s["model_usage_cell_station_pairs"]}
    if extra:
        row.update(extra)
    return row


def _check_list(name: str, values) -> list:
    if len(values) > SCENARIO_LIMIT:
        raise ValueError(f"{name}: at most {SCENARIO_LIMIT} scenarios per request")
    return list(values)


def analyze_network(stations: list[StationSpec], area: AreaSpec, *, weak_threshold_dbm: float = -100.0,
                    ctx: CoverageContext = CoverageContext(), bands: Optional[list[str]] = None,
                    antenna_heights_m: Optional[list[float]] = None, tx_powers_dbm: Optional[list[float]] = None,
                    min_gap_cells: int = 3) -> dict:
    grid = build_grid(area)
    base = compute_coverage(stations, area, weak_threshold_dbm=weak_threshold_dbm, ctx=ctx, grid=grid)
    out = {"baseline": summarize(base), "station_comparison": station_comparison(base),
           "coverage_gaps": find_gaps(base, min_gap_cells), "assumptions": ASSUMPTIONS}

    if bands:
        rows = []
        for band in _check_list("bands", bands):
            if band not in BAND_CATALOG:
                raise ValueError(f"unknown band '{band}', expected one of {sorted(BAND_CATALOG)}")
            spec = BAND_CATALOG[band]
            retuned = [replace(s, technology=spec["technology"], frequency_mhz=spec["frequency_mhz"],
                               bandwidth_mhz=spec["bandwidth_mhz"], scs_khz=spec["scs_khz"]) for s in stations]
            rows.append(_scenario_row(band, retuned, area, grid, weak_threshold_dbm, ctx,
                                      {"technology": spec["technology"], "frequency_mhz": spec["frequency_mhz"],
                                       "bandwidth_mhz": spec["bandwidth_mhz"]}))
        out["band_comparison"] = rows
        out["band_comparison_note"] = (
            "Different bands can be evaluated with different propagation models where validity ranges differ "
            "(see 'models_used'): e.g. Okumura-Hata (incl. its optimistic open-area correction for rural sites) below "
            "1.5 GHz, COST-231 Hata at 1.5-2.0 GHz for non-rural sites, and TR 38.901 UMa/UMi elsewhere. Band differences "
            "therefore mix frequency effects with model differences; treat them as indicative. Total power is also "
            "spread over each band's resource elements, so wide carriers show lower per-RE RSRP.")
    if antenna_heights_m:
        rows = []
        for h in _check_list("antenna_heights_m", antenna_heights_m):
            rows.append(_scenario_row(f"{h:g} m", [replace(s, antenna_height_m=float(h)) for s in stations], area,
                                      grid, weak_threshold_dbm, ctx, {"antenna_height_m": float(h)}))
        out["antenna_height_comparison"] = rows
        out["antenna_height_note"] = ("Hata models require 30-200 m antennas; below that the engine switches to "
                                      "TR 38.901, so check 'models_used' before comparing heights.")
    if tx_powers_dbm:
        rows = []
        for p in _check_list("tx_powers_dbm", tx_powers_dbm):
            rows.append(_scenario_row(f"{p:g} dBm", [replace(s, tx_power_dbm=float(p)) for s in stations], area, grid,
                                      weak_threshold_dbm, ctx, {"tx_power_dbm": float(p)}))
        out["tx_power_comparison"] = rows
    return out
