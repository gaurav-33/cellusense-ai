"""Vectorised median-RSRP computation for one station over many points.

Mirrors ``compute_link`` / ``select_model`` point by point (same validity ranges, same
deterministic LOS rule: LOS when LOS-probability >= 0.5) but runs on NumPy arrays, which is
what coverage grids and site optimisation need. Points where no model is valid (too close,
too far, unsupported geometry) get NaN instead of an extrapolated value; callers must count
them as "outside model validity", never as "no coverage".

Consistency with the scalar path is enforced by tests/test_vectorized.py.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .exceptions import InvalidInputError
from .geo import haversine_distance_array_m, validate_lat_lon
from .hata import cost231_hata_path_loss_db, okumura_hata_path_loss_db
from .link_budget import _HATA_ENV, _OKUMURA_ENV, number_of_resource_blocks
from .losses import BUILDING_TYPES, o2i_penetration_loss
from .selector import FR1_MAX_MHZ, MIN_SUPPORTED_MHZ
from .tr38901 import Scenario, los_probability, path_loss_38901

MODEL_NAMES = ("none", "COST-231 Hata", "Okumura-Hata", "TR 38.901 UMa", "TR 38.901 UMi")
ENVIRONMENTS = ("rural", "suburban", "urban", "dense_urban")


@dataclass(frozen=True)
class StationSpec:
    station_id: str
    lat: float
    lon: float
    technology: str
    frequency_mhz: float
    tx_power_dbm: float
    antenna_height_m: float
    antenna_gain_dbi: float = 17.0
    bandwidth_mhz: float = 10.0
    scs_khz: int = 15
    environment: str = "urban"
    cell_type: str = "macro"

    def __post_init__(self):
        validate_lat_lon(self.lat, self.lon, f"station {self.station_id}")
        if self.technology not in ("LTE", "NR"):
            raise InvalidInputError("technology must be 'LTE' or 'NR'")
        if not MIN_SUPPORTED_MHZ <= self.frequency_mhz <= FR1_MAX_MHZ:
            raise InvalidInputError(
                f"frequency_mhz must be within {MIN_SUPPORTED_MHZ:g}-{FR1_MAX_MHZ:g} MHz (FR2 unsupported)")
        if self.environment not in ENVIRONMENTS:
            raise InvalidInputError(f"environment must be one of {ENVIRONMENTS}")
        if self.cell_type not in ("macro", "micro"):
            raise InvalidInputError("cell_type must be 'macro' or 'micro'")
        if not 0.0 <= self.tx_power_dbm <= 60.0:
            raise InvalidInputError("tx_power_dbm must be within 0-60 dBm")
        if self.antenna_height_m <= 0:
            raise InvalidInputError("antenna_height_m must be > 0")
        number_of_resource_blocks(self.technology, self.bandwidth_mhz, self.scs_khz)  # validates bandwidth


@dataclass
class VectorLink:
    rsrp_dbm: np.ndarray
    path_loss_db: np.ndarray
    distance_m: np.ndarray
    model_code: np.ndarray
    notes: list = field(default_factory=list)

    def model_counts(self) -> dict:
        counts = {}
        for code, name in enumerate(MODEL_NAMES):
            n = int(np.sum(self.model_code == code))
            if n:
                counts[name if code else "outside model validity"] = n
        return counts


def median_link(
    station: StationSpec,
    lat,
    lon,
    *,
    ue_height_m: float = 1.5,
    indoor: bool = False,
    building_type: str = "low_loss",
    indoor_depth_m: float = 5.0,
    obstruction_loss_db=0.0,
    other_losses_db: float = 0.0,
    ue_antenna_gain_dbi: float = 0.0,
) -> VectorLink:
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    shape = np.broadcast(lat, lon).shape
    lat, lon = np.broadcast_to(lat, shape).ravel(), np.broadcast_to(lon, shape).ravel()
    if building_type not in BUILDING_TYPES:
        raise InvalidInputError(f"building_type must be one of {BUILDING_TYPES}")

    d = haversine_distance_array_m(station.lat, station.lon, lat, lon)
    f, hb, hm, env = station.frequency_mhz, station.antenna_height_m, ue_height_m, station.environment
    code = np.zeros(d.shape, dtype=np.int8)
    pl = np.full(d.shape, np.nan)

    macro_ok = station.cell_type == "macro" and 30.0 <= hb <= 200.0 and 1.0 <= hm <= 10.0
    in_hata_range = (d >= 1000.0) & (d <= 20000.0)
    if station.technology == "LTE" and macro_ok:
        if 1500.0 <= f <= 2000.0 and env != "rural":
            m = in_hata_range & (code == 0)
            if m.any():
                pl[m] = cost231_hata_path_loss_db(d[m] / 1000.0, f, hb, hm, _HATA_ENV[env])
                code[m] = 1
        elif 150.0 <= f < 1500.0 or (f == 1500.0):
            m = in_hata_range & (code == 0)
            if m.any():
                pl[m] = okumura_hata_path_loss_db(d[m] / 1000.0, f, hb, hm, _OKUMURA_ENV[env])
                code[m] = 2

    tr_ok = f >= 500.0 and 1.5 <= hm <= 22.5 and 3.0 <= hb <= 150.0
    if tr_ok:
        m = (d >= 10.0) & (d <= 5000.0) & (code == 0)
        if m.any():
            scenario = Scenario.UMI if station.cell_type == "micro" else Scenario.UMA
            los = np.asarray(los_probability(scenario, d[m], hm)) >= 0.5
            res = path_loss_38901(scenario, d[m], f, hb, hm, los=los)
            pl[m] = res.path_loss_db
            code[m] = 4 if scenario == Scenario.UMI else 3

    n_rb = number_of_resource_blocks(station.technology, station.bandwidth_mhz, station.scs_khz)
    per_re = station.tx_power_dbm - 10.0 * math.log10(12 * n_rb)
    penetration = o2i_penetration_loss(f, building_type, indoor_depth_m).mean_db if indoor else 0.0
    obstruction = np.broadcast_to(np.asarray(obstruction_loss_db, dtype=float), shape).ravel()
    rsrp = (per_re + station.antenna_gain_dbi + ue_antenna_gain_dbi - pl - penetration
            - obstruction - other_losses_db)
    return VectorLink(rsrp_dbm=rsrp, path_loss_db=pl, distance_m=d, model_code=code)
