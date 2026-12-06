"""Geospatial helpers: geodesics (WGS84 via pyproj), grids, spatial-group ids.

Distances: haversine is used inside the propagation engine (fast, <0.5 % error); exact WGS84
geodesics (``geodesic_distance_m``) are used where reported to users.
"""
from __future__ import annotations

import math

import numpy as np
from pyproj import Geod

from app.propagation.geo import EARTH_MEAN_RADIUS_M, haversine_distance_array_m

M_PER_DEG = EARTH_MEAN_RADIUS_M * math.pi / 180.0
_GEOD = Geod(ellps="WGS84")

__all__ = ["M_PER_DEG", "haversine_distance_array_m", "geodesic_distance_m", "destination_point",
           "bbox_from_center", "make_grid", "grid_cell_ids"]


def geodesic_distance_m(lat1, lon1, lat2, lon2) -> np.ndarray:
    a, b, c, d = np.broadcast_arrays(*(np.asarray(v, dtype=float) for v in (lat1, lon1, lat2, lon2)))
    return np.asarray(_GEOD.inv(b, a, d, c)[2])


def destination_point(lat, lon, bearing_deg, distance_m):
    """Return (lat, lon) arrays reached from a start point along a geodesic."""
    a, b, c, d = np.broadcast_arrays(*(np.asarray(v, dtype=float) for v in (lat, lon, bearing_deg, distance_m)))
    lon2, lat2, _ = _GEOD.fwd(b, a, c, d)
    return np.asarray(lat2), np.asarray(lon2)


def bbox_from_center(lat: float, lon: float, radius_km: float) -> tuple[float, float, float, float]:
    """(min_lat, min_lon, max_lat, max_lon) of a square around a centre."""
    dlat = radius_km * 1000.0 / M_PER_DEG
    dlon = dlat / max(math.cos(math.radians(lat)), 1e-6)
    return lat - dlat, lon - dlon, lat + dlat, lon + dlon


def make_grid(min_lat: float, min_lon: float, max_lat: float, max_lon: float, resolution_m: float,
              max_cells: int | None = None):
    """Cell-centre grid. Returns (lat[N], lon[N], (ny, nx), (dlat, dlon)) in row-major order.

    ``max_cells`` is enforced from the bounds BEFORE any array is allocated, so an oversized request
    fails fast instead of exhausting memory."""
    if resolution_m <= 0 or max_lat <= min_lat or max_lon <= min_lon:
        raise ValueError("invalid grid bounds or resolution")
    lat0 = (min_lat + max_lat) / 2.0
    dlat = resolution_m / M_PER_DEG
    dlon = resolution_m / (M_PER_DEG * math.cos(math.radians(lat0)))
    if max_cells is not None:
        n_est = math.ceil((max_lat - min_lat) / dlat) * math.ceil((max_lon - min_lon) / dlon)
        if n_est > max_cells:
            raise ValueError(f"grid would have about {n_est:,} cells (max {max_cells:,}); increase resolution_m "
                             "or shrink the area")
    lats = np.arange(min_lat + dlat / 2.0, max_lat, dlat)
    lons = np.arange(min_lon + dlon / 2.0, max_lon, dlon)
    lon_g, lat_g = np.meshgrid(lons, lats)
    return lat_g.ravel(), lon_g.ravel(), (len(lats), len(lons)), (dlat, dlon)


def grid_cell_ids(lat, lon, cell_size_m: float = 500.0, origin: tuple[float, float] | None = None) -> np.ndarray:
    """Group ids for spatial cross-validation: whole grid squares are held out together."""
    lat, lon = np.asarray(lat, dtype=float), np.asarray(lon, dtype=float)
    olat, olon = origin if origin is not None else (float(np.nanmin(lat)), float(np.nanmin(lon)))
    y = (lat - olat) * M_PER_DEG
    x = (lon - olon) * M_PER_DEG * math.cos(math.radians(olat))
    gx = np.floor(x / cell_size_m).astype(int)
    gy = np.floor(y / cell_size_m).astype(int)
    return np.array([f"{a}_{b}" for a, b in zip(gx, gy)], dtype=object)
