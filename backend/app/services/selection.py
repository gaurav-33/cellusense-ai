"""Resolve a request's station list, analysis area and environment context."""
from __future__ import annotations

import math

from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.geo.coverage import MAX_CELLS, AreaSpec, CoverageContext
from app.geo.spatial import M_PER_DEG
from app.propagation.vectorized import StationSpec
from . import datastore


def resolve_stations(db: Session, sel) -> tuple[list[StationSpec], list[str]]:
    skipped: list[str] = []
    if sel.dataset_id is not None:
        datastore.get_dataset_or_404(db, sel.dataset_id)
        stations, skipped = datastore.to_station_specs(db, sel.dataset_id, sel.technology, sel.band)
    else:
        stations = [StationSpec(s.station_id, s.latitude, s.longitude, s.technology, s.frequency_mhz, s.tx_power_dbm,
                                s.antenna_height_m, s.antenna_gain_dbi, s.bandwidth_mhz, s.scs_khz, s.environment,
                                s.cell_type) for s in sel.stations]
        if sel.technology:
            stations = [s for s in stations if s.technology == sel.technology]
    if not stations:
        raise ApiError(422, "no_stations", "no usable base stations for this request",
                       {"skipped_incomplete_stations": skipped})
    if len(stations) > 60:
        raise ApiError(422, "too_many_stations", f"{len(stations)} stations selected; the limit is 60. Filter by technology or band.")
    return stations, skipped


def resolve_area(sel, stations: list[StationSpec]) -> tuple[AreaSpec, dict]:
    info = {"auto": sel.area is None, "resolution_adjusted": False}
    if sel.area is not None:
        a = sel.area
        return AreaSpec(a.min_latitude, a.min_longitude, a.max_latitude, a.max_longitude, sel.resolution_m), info
    lats, lons = [s.lat for s in stations], [s.lon for s in stations]
    lat0 = (min(lats) + max(lats)) / 2
    dlat = sel.margin_km * 1000.0 / M_PER_DEG
    dlon = dlat / max(math.cos(math.radians(lat0)), 1e-6)
    min_lat, max_lat = max(-90.0, min(lats) - dlat), min(90.0, max(lats) + dlat)
    min_lon, max_lon = max(-180.0, min(lons) - dlon), min(180.0, max(lons) + dlon)
    res = sel.resolution_m
    h_m = (max_lat - min_lat) * M_PER_DEG
    w_m = (max_lon - min_lon) * M_PER_DEG * math.cos(math.radians(lat0))
    while (h_m / res) * (w_m / res) > MAX_CELLS * 0.95:
        res *= 1.15
        info["resolution_adjusted"] = True
    info["resolution_m"] = res
    return AreaSpec(min_lat, min_lon, max_lat, max_lon, round(res, 1)), info


def to_context(c) -> CoverageContext:
    return CoverageContext(ue_height_m=c.ue_height_m, indoor=c.indoor, building_type=c.building_type,
                           indoor_depth_m=c.indoor_depth_m, obstruction_loss_db=c.obstruction_loss_db,
                           building_density=c.building_density, terrain_category=c.terrain_category)
