"""Geodesy helpers: coordinate validation and great-circle distance.

Haversine on a spherical Earth (R = 6371.0088 km) has < 0.5 % error versus the WGS84
ellipsoid, which is far below the uncertainty of any statistical path-loss model. The
geospatial module (M4) uses pyproj/PostGIS geography for exact geodesics where needed.
"""
from __future__ import annotations

import math

import numpy as np

from .exceptions import InvalidInputError

EARTH_MEAN_RADIUS_M = 6_371_008.8


def validate_lat_lon(latitude: float, longitude: float, name: str = "point") -> None:
    for label, value, limit in (("latitude", latitude, 90.0), ("longitude", longitude, 180.0)):
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            raise InvalidInputError(f"{name} {label} must be a finite number")
        if abs(value) > limit:
            raise InvalidInputError(f"{name} {label}={value} is outside [-{limit:g}, {limit:g}] degrees")


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres between two WGS84 points."""
    validate_lat_lon(lat1, lon1, "first point")
    validate_lat_lon(lat2, lon2, "second point")
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_MEAN_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def haversine_distance_array_m(lat1, lon1, lat2, lon2) -> np.ndarray:
    """Vectorised haversine distance in metres (inputs broadcast against each other)."""
    lat1, lon1, lat2, lon2 = (np.asarray(v, dtype=float) for v in (lat1, lon1, lat2, lon2))
    if not all(np.all(np.isfinite(v)) for v in (lat1, lon1, lat2, lon2)):
        raise InvalidInputError("coordinates must be finite")
    if np.any(np.abs(lat1) > 90) or np.any(np.abs(lat2) > 90) or np.any(np.abs(lon1) > 180) or np.any(np.abs(lon2) > 180):
        raise InvalidInputError("coordinates outside valid latitude/longitude ranges")
    phi1, phi2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((phi2 - phi1) / 2) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 2 * EARTH_MEAN_RADIUS_M * np.arcsin(np.minimum(1.0, np.sqrt(a)))


def distance_3d_m(distance_2d_m: float, bs_height_m: float, ue_height_m: float) -> float:
    """Slant range between antenna phase centres."""
    return math.hypot(distance_2d_m, bs_height_m - ue_height_m)
