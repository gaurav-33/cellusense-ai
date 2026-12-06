"""Synthetic (SIMULATED) dataset generator built on the propagation engine.

Every row is labelled ``provenance='simulated'``. Labels are produced by:
  link budget (propagation engine, randomly drawn LOS state) + log-normal shadow fading.
A model trained on this data learns the simulator; its metrics measure *simulator fidelity*, not
accuracy on a real network. RSRQ/SINR/RSSI are deliberately left empty: there is no interference
or load model, so inventing them would fabricate measurements.

``baseline_rsrp_dbm`` is the propagation engine's median prediction using only observable inputs
(no random LOS draw, no fading, default building type/depth). It is a reference for comparison
and must never be used as an ML feature.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.geo.spatial import M_PER_DEG, destination_point
from app.propagation import LinkScenario, compute_link
from app.propagation.exceptions import PropagationError
from app.propagation.geo import haversine_distance_array_m
from app.propagation.link_budget import classify_rsrp  # noqa: F401  (re-exported for convenience)
from app.propagation.tr38901 import Scenario, los_probability
from .preprocessing import finalize_measurements
from .schema import BAND_CATALOG

GENERATOR_VERSION = "1"
ZONE_PARAMS = {  # distance-from-centre zones -> (environment, mean building density)
    "dense_urban": 0.80, "urban": 0.55, "suburban": 0.28, "rural": 0.06,
}
TERRAIN_EXTRA_LOSS_DB = {"flat": 0.0, "rolling": 1.5, "hilly": 4.0}


@dataclass(frozen=True)
class SyntheticConfig:
    n_sites: int = 8
    n_points: int = 4000
    center_lat: float = 28.6139   # arbitrary demo region; no relation to any real network
    center_lon: float = 77.2090
    region_radius_km: float = 8.0
    bands: tuple = ("B3", "B5", "B40", "n78")
    seed: int = 42
    min_site_spacing_km: float = 1.5
    max_link_km: float = 4.5
    missing_rate: float = 0.0   # inject MCAR missingness in context features to exercise the pipeline

    def __post_init__(self):
        if not 1 <= self.n_sites <= 200:
            raise ValueError("n_sites must be within 1-200")
        if not 10 <= self.n_points <= 200_000:
            raise ValueError("n_points must be within 10-200000")
        if not 1.0 <= self.region_radius_km <= 50.0:
            raise ValueError("region_radius_km must be within 1-50")
        if not 0.0 <= self.missing_rate < 0.5:
            raise ValueError("missing_rate must be within [0, 0.5)")
        unknown = [b for b in self.bands if b not in BAND_CATALOG]
        if unknown or not self.bands:
            raise ValueError(f"bands must be a non-empty subset of {sorted(BAND_CATALOG)}")
        if not -90 <= self.center_lat <= 90 or not -180 <= self.center_lon <= 180:
            raise ValueError("invalid centre coordinates")
        if not 0.2 <= self.max_link_km <= 5.0:
            raise ValueError("max_link_km must be within 0.2-5 km (TR 38.901 validity limit)")


def _zone(dist_km: float, radius_km: float) -> str:
    frac = dist_km / radius_km
    return "dense_urban" if frac < 0.2 else "urban" if frac < 0.45 else "suburban" if frac < 0.75 else "rural"


def _elevation_m(lat, lon):
    """Smooth synthetic terrain (metres AMSL) used only to give terrain categories and site heights."""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    return (220.0 + 35.0 * np.sin(lat * 38.0) * np.cos(lon * 31.0) + 18.0 * np.sin(lat * 120.0 + lon * 90.0)
            + 10.0 * np.cos(lat * 260.0 - lon * 210.0))


def _place_sites(cfg: SyntheticConfig, rng: np.random.Generator) -> list[tuple[float, float]]:
    sites: list[tuple[float, float]] = []
    attempts = 0
    while len(sites) < cfg.n_sites and attempts < 20_000:
        attempts += 1
        r = cfg.region_radius_km * 1000.0 * math.sqrt(rng.uniform(0, 1))
        lat, lon = destination_point(cfg.center_lat, cfg.center_lon, rng.uniform(0, 360), r)
        lat, lon = float(lat), float(lon)
        if all(haversine_distance_array_m(lat, lon, s[0], s[1]) >= cfg.min_site_spacing_km * 1000.0 for s in sites):
            sites.append((lat, lon))
    if len(sites) < cfg.n_sites:
        raise ValueError("could not place all sites with the requested spacing; reduce n_sites or spacing")
    return sites


def generate_synthetic_dataset(cfg: SyntheticConfig = SyntheticConfig()) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (stations_df, measurements_df). Deterministic for a given ``cfg.seed``."""
    rng = np.random.default_rng(cfg.seed)
    sites = _place_sites(cfg, rng)
    source = (f"CelluSense synthetic generator v{GENERATOR_VERSION} (seed={cfg.seed}) - SIMULATED data, "
              "not real network measurements")

    stations = []
    for i, (lat, lon) in enumerate(sites):
        dist_c = float(haversine_distance_array_m(cfg.center_lat, cfg.center_lon, lat, lon)) / 1000.0
        env = _zone(dist_c, cfg.region_radius_km)
        height = float(rng.uniform(30.0, 55.0))
        power = float(rng.uniform(43.0, 49.0))
        gain = float(rng.uniform(15.0, 18.0))
        elev = float(_elevation_m(lat, lon))
        for band in cfg.bands:
            spec = BAND_CATALOG[band]
            stations.append(dict(
                station_id=f"SIM-S{i:02d}-{band}", site_id=f"SIM-S{i:02d}", latitude=lat, longitude=lon,
                technology=spec["technology"], band=band, frequency_mhz=spec["frequency_mhz"],
                bandwidth_mhz=spec["bandwidth_mhz"], scs_khz=spec["scs_khz"], tx_power_dbm=power - (2.0 if spec["technology"] == "NR" else 0.0),
                antenna_height_m=height, antenna_gain_dbi=gain, environment_type=env, base_station_height=elev,
                provenance="simulated", source=source))
    stations_df = pd.DataFrame(stations)

    rows, skipped = [], 0
    max_attempts = cfg.n_points * 5
    attempts = 0
    while len(rows) < cfg.n_points and attempts < max_attempts:
        attempts += 1
        st = stations[int(rng.integers(len(stations)))]
        r = 30.0 + (cfg.max_link_km * 1000.0 - 30.0) * math.sqrt(rng.uniform(0, 1))
        u_lat, u_lon = destination_point(st["latitude"], st["longitude"], rng.uniform(0, 360), r)
        u_lat, u_lon = float(u_lat), float(u_lon)
        if abs(u_lat) > 90 or abs(u_lon) > 180:
            continue
        dist_c = float(haversine_distance_array_m(cfg.center_lat, cfg.center_lon, u_lat, u_lon)) / 1000.0
        env = _zone(dist_c, cfg.region_radius_km)
        density = float(np.clip(ZONE_PARAMS[env] + rng.normal(0, 0.08), 0.0, 1.0))
        elev_ue, elev_bs = float(_elevation_m(u_lat, u_lon)), st["base_station_height"]
        slope = abs(elev_ue - elev_bs) / max(r, 1.0)
        terrain = "flat" if slope < 0.02 else "rolling" if slope < 0.05 else "hilly"
        obstruction = float(rng.uniform(0, 1) * density * 10.0 + TERRAIN_EXTRA_LOSS_DB[terrain])
        indoor = bool(rng.uniform(0, 1) < 0.15 + 0.45 * density)
        building_type = "low_loss" if rng.uniform(0, 1) < 0.6 else "high_loss"
        depth = float(rng.uniform(1.0, 15.0))

        base = dict(bs_lat=st["latitude"], bs_lon=st["longitude"], ue_lat=u_lat, ue_lon=u_lon,
                    frequency_mhz=st["frequency_mhz"], tx_power_dbm=st["tx_power_dbm"],
                    bs_height_m=st["antenna_height_m"], bs_antenna_gain_dbi=st["antenna_gain_dbi"],
                    technology=st["technology"], bandwidth_mhz=st["bandwidth_mhz"], scs_khz=st["scs_khz"],
                    environment=env, indoor=indoor, obstruction_loss_db=obstruction)
        try:
            d2d = float(haversine_distance_array_m(st["latitude"], st["longitude"], u_lat, u_lon))
            p_los = float(los_probability(Scenario.UMA, d2d, 1.5))
            truth = compute_link(
                LinkScenario(**base, building_type=building_type, indoor_depth_m=depth, los=bool(rng.uniform() < p_los)),
                shadow_fading=True, rng=rng)
            baseline = compute_link(LinkScenario(**base))
        except PropagationError:
            skipped += 1
            continue
        if not -140.0 <= truth.rsrp_dbm <= -44.0:
            skipped += 1
            continue
        rows.append(dict(
            cell_id=st["station_id"], latitude=u_lat, longitude=u_lon, bs_latitude=st["latitude"],
            bs_longitude=st["longitude"], distance_km=truth.distance_2d_m / 1000.0, technology=st["technology"],
            band=st["band"], frequency_mhz=st["frequency_mhz"], tx_power_dbm=st["tx_power_dbm"],
            antenna_height_m=st["antenna_height_m"], antenna_gain_dbi=st["antenna_gain_dbi"],
            base_station_height=elev_bs, building_density=density, indoor_outdoor="indoor" if indoor else "outdoor",
            environment_type=env, terrain_category=terrain, obstruction_loss_db=obstruction,
            rsrp_dbm=truth.rsrp_dbm, baseline_rsrp_dbm=baseline.rsrp_dbm, propagation_model=truth.propagation_model,
            provenance="simulated", source=source))

    if len(rows) < cfg.n_points:
        raise ValueError(f"only {len(rows)} valid points generated ({skipped} rejected as out of model validity)")
    meas = pd.DataFrame(rows)
    if cfg.missing_rate > 0:
        for col in ("building_density", "terrain_category", "obstruction_loss_db", "base_station_height"):
            meas.loc[rng.uniform(size=len(meas)) < cfg.missing_rate, col] = np.nan
    return stations_df, finalize_measurements(meas)
