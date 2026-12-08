"""Automatic location, altitude/elevation, and base-station parameter resolution."""
from __future__ import annotations

import logging
import re
from functools import lru_cache
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.datasets.schema import BAND_CATALOG
from app.db.models import BaseStation
from app.geo.spatial import destination_point, geodesic_distance_m

log = logging.getLogger("cellusense.location")

DEFAULT_LAT = 28.6139
DEFAULT_LON = 77.2090
DEFAULT_BAND_BY_TECH = {"LTE": "B3", "NR": "n78"}
HTTP_TIMEOUT_S = 2.5
_COORD_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*[,;\s]\s*(-?\d+(?:\.\d+)?)\s*$")
_ABBREVS = (
    (re.compile(r"\biiit\b", re.I), "Indian Institute of Information Technology"),
    (re.compile(r"\biit\b", re.I), "Indian Institute of Technology"),
    (re.compile(r"\bnit\b", re.I), "National Institute of Technology"),
)


def _expand_query(q: str) -> str:
    out = q
    for pat, repl in _ABBREVS:
        out = pat.sub(repl, out)
    return out


def _nominatim_search(q: str, limit: int) -> list[dict]:
    resp = httpx.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": q, "format": "jsonv2", "limit": limit},
        headers={"User-Agent": "CelluSenseAI/1.0"},
        timeout=3.5,
    )
    resp.raise_for_status()
    return [
        {
            "name": it.get("display_name", q),
            "latitude": float(it["lat"]),
            "longitude": float(it["lon"]),
            "type": it.get("type"),
            "source": "nominatim",
        }
        for it in resp.json()
        if "lat" in it and "lon" in it
    ]


def _open_meteo_geocode(q: str, limit: int) -> list[dict]:
    resp = httpx.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": q, "count": limit},
        timeout=3.0,
    )
    resp.raise_for_status()
    items = resp.json().get("results") or []
    return [
        {
            "name": ", ".join(p for p in (it.get("name"), it.get("admin1"), it.get("country")) if p),
            "latitude": float(it["latitude"]),
            "longitude": float(it["longitude"]),
            "type": it.get("feature_code"),
            "source": "open_meteo_geocoding",
        }
        for it in items
        if "latitude" in it and "longitude" in it
    ]


def search_locations(query: str, *, limit: int = 5, enable_external: bool = True) -> list[dict]:
    """Search for a place name via OpenStreetMap Nominatim (with smart fallbacks), or parse 'lat, lon'."""
    q = (query or "").strip()
    if not q:
        return []
    m = _COORD_RE.match(q)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            return [{"name": f"{lat:.5f}, {lon:.5f}", "latitude": lat, "longitude": lon, "type": "coordinates",
                     "source": "coordinates"}]
    if not enable_external:
        return []

    expanded = _expand_query(q)
    candidates = [q]
    if expanded.lower() != q.lower():
        candidates.insert(0, expanded)
    words = q.split()
    if len(words) >= 3:
        candidates.append(" ".join(words[:-1]))
        candidates.append(" ".join(words[1:]))
    if len(words) >= 2:
        candidates.append(words[-1])

    seen_queries: set[str] = set()
    for cand in candidates:
        key = cand.lower()
        if key in seen_queries:
            continue
        seen_queries.add(key)
        try:
            res = _nominatim_search(cand, limit)
            if res:
                return res
        except Exception as exc:
            log.debug("nominatim search failed for %r: %s", cand, exc)

    for cand in (q, words[-1] if words else q):
        try:
            res = _open_meteo_geocode(cand, limit)
            if res:
                return res
        except Exception as exc:
            log.debug("open-meteo geocode failed for %r: %s", cand, exc)
    return []


@lru_cache(maxsize=2048)
def _cached_elevation(lat_r: float, lon_r: float) -> Optional[float]:
    resp = httpx.get(
        "https://api.open-meteo.com/v1/elevation",
        params={"latitude": lat_r, "longitude": lon_r},
        timeout=HTTP_TIMEOUT_S,
    )
    resp.raise_for_status()
    elev = resp.json().get("elevation")
    if isinstance(elev, list) and elev:
        return float(elev[0])
    if isinstance(elev, (int, float)):
        return float(elev)
    return None


def lookup_altitude_m(latitude: float, longitude: float, *, enable_external: bool = True) -> tuple[Optional[float], str]:
    """Return terrain elevation in meters above sea level and its source."""
    if not enable_external:
        return None, "external_lookup_disabled"
    try:
        alt = _cached_elevation(round(float(latitude), 4), round(float(longitude), 4))
        if alt is not None:
            return round(alt, 2), "open_meteo_elevation"
    except Exception as exc:
        log.debug("elevation lookup failed for (%.4f, %.4f): %s", latitude, longitude, exc)
    return None, "unavailable"


def detect_user_location(*, enable_external: bool = True) -> dict:
    """Detect approximate user coordinates via IP geolocation, with a deterministic fallback."""
    if enable_external:
        try:
            resp = httpx.get("https://ipapi.co/json/", timeout=HTTP_TIMEOUT_S)
            resp.raise_for_status()
            data = resp.json()
            lat, lon = data.get("latitude"), data.get("longitude")
            if lat is not None and lon is not None:
                return {
                    "latitude": float(lat),
                    "longitude": float(lon),
                    "city": data.get("city"),
                    "region": data.get("region"),
                    "country": data.get("country_name"),
                    "source": "ip_geolocation",
                }
        except Exception as exc:
            log.debug("IP geolocation failed: %s", exc)
    return {
        "latitude": DEFAULT_LAT,
        "longitude": DEFAULT_LON,
        "city": None,
        "region": None,
        "country": None,
        "source": "default_fallback",
    }


def _infer_terrain(user_alt: Optional[float], bs_alt: Optional[float]) -> str:
    if user_alt is None or bs_alt is None:
        return "flat"
    diff = abs(user_alt - bs_alt)
    if diff >= 40.0:
        return "hilly"
    if diff >= 15.0:
        return "rolling"
    return "flat"


def _station_to_info(s: BaseStation, distance_m: float, *, enable_external: bool = True) -> dict:
    band = s.band or DEFAULT_BAND_BY_TECH.get(s.technology, "B3")
    spec = BAND_CATALOG.get(band, BAND_CATALOG["B3"])
    alt, alt_src = lookup_altitude_m(s.latitude, s.longitude, enable_external=enable_external)
    return {
        "station_id": s.external_cell_id or f"BS-{s.id}",
        "dataset_id": s.dataset_id,
        "latitude": float(s.latitude),
        "longitude": float(s.longitude),
        "altitude_m": alt,
        "altitude_source": alt_src,
        "technology": s.technology,
        "band": s.band,
        "frequency_mhz": float(s.frequency_mhz),
        "bandwidth_mhz": float(s.bandwidth_mhz) if s.bandwidth_mhz is not None else float(spec["bandwidth_mhz"]),
        "scs_khz": int(s.scs_khz) if s.scs_khz is not None else int(spec["scs_khz"]),
        "tx_power_dbm": float(s.tx_power_dbm) if s.tx_power_dbm is not None else 46.0,
        "antenna_height_m": float(s.antenna_height_m) if s.antenna_height_m is not None else 30.0,
        "antenna_gain_dbi": float(s.antenna_gain_dbi) if s.antenna_gain_dbi is not None else 17.0,
        "environment_type": s.environment_type or "urban",
        "cell_type": "macro",
        "distance_m": round(float(distance_m), 2),
        "distance_km": round(float(distance_m) / 1000.0, 4),
        "is_simulated": bool(s.is_simulated),
        "source": "dataset_base_station",
    }


def _estimated_station(user_lat: float, user_lon: float, *, technology: str = "LTE", band: Optional[str] = None,
                       enable_external: bool = True) -> dict:
    chosen_band = band if band in BAND_CATALOG else DEFAULT_BAND_BY_TECH.get(technology, "B3")
    spec = BAND_CATALOG[chosen_band]
    bs_lat_arr, bs_lon_arr = destination_point(user_lat, user_lon, 45.0, 800.0)
    bs_lat, bs_lon = round(float(bs_lat_arr), 6), round(float(bs_lon_arr), 6)
    dist_m = float(geodesic_distance_m(user_lat, user_lon, bs_lat, bs_lon))
    alt, alt_src = lookup_altitude_m(bs_lat, bs_lon, enable_external=enable_external)
    return {
        "station_id": f"EST-{chosen_band}-01",
        "dataset_id": None,
        "latitude": bs_lat,
        "longitude": bs_lon,
        "altitude_m": alt,
        "altitude_source": alt_src,
        "technology": spec["technology"],
        "band": chosen_band,
        "frequency_mhz": float(spec["frequency_mhz"]),
        "bandwidth_mhz": float(spec["bandwidth_mhz"]),
        "scs_khz": int(spec["scs_khz"]),
        "tx_power_dbm": 46.0,
        "antenna_height_m": 30.0,
        "antenna_gain_dbi": 17.0,
        "environment_type": "urban",
        "cell_type": "macro",
        "distance_m": round(dist_m, 2),
        "distance_km": round(dist_m / 1000.0, 4),
        "is_simulated": True,
        "source": "estimated_default",
        "note": "No base stations in database yet; using estimated default macro site parameters until a dataset is uploaded.",
    }


def find_nearest_base_stations(
    db: Session,
    user_lat: float,
    user_lon: float,
    *,
    dataset_id: Optional[int] = None,
    technology: Optional[str] = None,
    band: Optional[str] = None,
    limit: int = 5,
    enable_external: bool = True,
) -> list[dict]:
    """Return up to ``limit`` nearest stored base stations sorted by WGS84 geodesic distance."""
    q = select(BaseStation)
    if dataset_id is not None:
        q = q.where(BaseStation.dataset_id == dataset_id)
    if technology is not None:
        q = q.where(BaseStation.technology == technology)
    if band is not None:
        q = q.where(BaseStation.band == band)
    rows = db.execute(q).scalars().all()
    if not rows:
        return []
    lats = [r.latitude for r in rows]
    lons = [r.longitude for r in rows]
    dists = geodesic_distance_m(user_lat, user_lon, lats, lons)
    ranked = sorted(
        ((r, float(d)) for r, d in zip(rows, dists) if float(d) > 0.0),
        key=lambda item: item[1],
    )[:limit]
    return [_station_to_info(r, d, enable_external=enable_external) for r, d in ranked]


def resolve_prediction_parameters(
    db: Session,
    *,
    user_latitude: Optional[float] = None,
    user_longitude: Optional[float] = None,
    user_altitude_m: Optional[float] = None,
    dataset_id: Optional[int] = None,
    technology: Optional[str] = None,
    band: Optional[str] = None,
    indoor: bool = False,
    enable_external: bool = True,
) -> dict:
    """Automatically resolve user location, altitude, nearest base station, and all prediction parameters."""
    if user_latitude is None or user_longitude is None:
        detected = detect_user_location(enable_external=enable_external)
        u_lat = detected["latitude"] if user_latitude is None else float(user_latitude)
        u_lon = detected["longitude"] if user_longitude is None else float(user_longitude)
        loc_source = detected["source"] if (user_latitude is None and user_longitude is None) else "partial_auto"
        city, region, country = detected.get("city"), detected.get("region"), detected.get("country")
    else:
        u_lat, u_lon = float(user_latitude), float(user_longitude)
        loc_source = "user_provided"
        city = region = country = None

    if user_altitude_m is None:
        u_alt, u_alt_src = lookup_altitude_m(u_lat, u_lon, enable_external=enable_external)
    else:
        u_alt, u_alt_src = float(user_altitude_m), "user_provided"

    nearby = find_nearest_base_stations(
        db, u_lat, u_lon, dataset_id=dataset_id, technology=technology, band=band,
        limit=5, enable_external=enable_external,
    )
    if nearby:
        bs = nearby[0]
    else:
        bs = _estimated_station(
            u_lat, u_lon, technology=technology or "LTE", band=band, enable_external=enable_external,
        )

    env_type = bs["environment_type"] or "urban"
    terrain = _infer_terrain(u_alt, bs.get("altitude_m"))
    building_density = {"rural": 0.15, "suburban": 0.35, "urban": 0.6, "dense_urban": 0.85}.get(env_type, 0.5)

    prediction_payload = {
        "user_latitude": u_lat,
        "user_longitude": u_lon,
        "user_altitude_m": u_alt,
        "bs_latitude": bs["latitude"],
        "bs_longitude": bs["longitude"],
        "base_station_elevation_m": bs.get("altitude_m"),
        "band": bs["band"],
        "technology": bs["technology"],
        "frequency_mhz": bs["frequency_mhz"],
        "bandwidth_mhz": bs["bandwidth_mhz"],
        "scs_khz": bs["scs_khz"],
        "tx_power_dbm": bs["tx_power_dbm"],
        "antenna_height_m": bs["antenna_height_m"],
        "antenna_gain_dbi": bs["antenna_gain_dbi"],
        "ue_height_m": 1.5,
        "environment_type": env_type,
        "cell_type": bs["cell_type"],
        "building_density": building_density,
        "indoor": indoor,
        "building_type": "low_loss",
        "indoor_depth_m": 5.0,
        "terrain_category": terrain,
        "obstruction_loss_db": 0.0,
        "method": "auto",
    }

    return {
        "user_location": {
            "latitude": u_lat,
            "longitude": u_lon,
            "altitude_m": u_alt,
            "altitude_source": u_alt_src,
            "source": loc_source,
            "city": city,
            "region": region,
            "country": country,
        },
        "base_station": bs,
        "nearby_base_stations": nearby,
        "environment": {
            "environment_type": env_type,
            "terrain_category": terrain,
            "building_density": building_density,
            "indoor": indoor,
            "building_type": "low_loss",
            "indoor_depth_m": 5.0,
            "obstruction_loss_db": 0.0,
            "ue_height_m": 1.5,
        },
        "prediction_payload": prediction_payload,
    }
