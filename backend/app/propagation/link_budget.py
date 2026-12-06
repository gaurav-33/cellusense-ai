"""Physics-based RSRP link budget that ties the propagation models together.

RSRP = Ptx - 10 log10(12 N_RB) + G_tx + G_rx - PL - L_penetration - L_obstruction - L_other + X_sigma

RSRP is a *per-resource-element* power, so the total carrier power ``tx_power_dbm`` is divided
over 12 x N_RB subcarriers. Result is a physics-based estimate, not a measurement.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .exceptions import InvalidInputError, OutOfRangeError
from .geo import distance_3d_m, haversine_distance_m, validate_lat_lon
from .fspl import free_space_path_loss_db
from .hata import cost231_hata_path_loss_db, okumura_hata_path_loss_db
from .log_distance import DEFAULT_SHADOW_SIGMA_DB, log_distance_path_loss_db
from .losses import BUILDING_TYPES, o2i_penetration_loss, shadow_fading_db
from .selector import ModelSelection, PropagationModel, select_model
from .tr38901 import Scenario, los_probability, path_loss_38901

LTE_N_RB = {1.4: 6, 3.0: 15, 5.0: 25, 10.0: 50, 15.0: 75, 20.0: 100}
NR_FR1_N_RB = {  # TS 38.101-1 Table 5.3.2-1
    15: {5: 25, 10: 52, 15: 79, 20: 106, 25: 133, 30: 160, 40: 216, 50: 270},
    30: {5: 11, 10: 24, 15: 38, 20: 51, 25: 65, 30: 78, 40: 106, 50: 133,
         60: 162, 70: 189, 80: 217, 90: 245, 100: 273},
}
# Common industry convention; operators and vendors use different cut-offs.
RSRP_QUALITY_BANDS = ((-80.0, "Excellent"), (-90.0, "Good"), (-100.0, "Fair"), (-110.0, "Poor"))
HATA_SHADOW_SIGMA_DB = 8.0

_HATA_ENV = {"urban": "urban", "dense_urban": "metropolitan", "suburban": "suburban"}
_OKUMURA_ENV = {"urban": "urban", "dense_urban": "urban_large", "suburban": "suburban", "rural": "open"}


def number_of_resource_blocks(technology: str, bandwidth_mhz: float, scs_khz: int = 15) -> int:
    if technology == "LTE":
        table = LTE_N_RB
        key = float(bandwidth_mhz)
    else:
        if scs_khz not in NR_FR1_N_RB:
            raise InvalidInputError(f"NR subcarrier spacing must be one of {sorted(NR_FR1_N_RB)} kHz (FR1)")
        table = NR_FR1_N_RB[scs_khz]
        key = int(bandwidth_mhz) if float(bandwidth_mhz).is_integer() else bandwidth_mhz
    if key not in table:
        raise InvalidInputError(f"bandwidth {bandwidth_mhz} MHz is not a valid {technology} channel bandwidth: {sorted(table)}")
    return table[key]


def classify_rsrp(rsrp_dbm: float) -> str:
    for threshold, label in RSRP_QUALITY_BANDS:
        if rsrp_dbm >= threshold:
            return label
    return "Very poor"


@dataclass(frozen=True)
class LinkScenario:
    bs_lat: float
    bs_lon: float
    ue_lat: float
    ue_lon: float
    frequency_mhz: float
    tx_power_dbm: float
    bs_height_m: float
    ue_height_m: float = 1.5
    bs_antenna_gain_dbi: float = 15.0
    ue_antenna_gain_dbi: float = 0.0
    technology: str = "LTE"
    bandwidth_mhz: float = 10.0
    scs_khz: int = 15
    environment: str = "urban"
    cell_type: str = "macro"
    indoor: bool = False
    building_type: str = "low_loss"
    indoor_depth_m: float = 5.0
    obstruction_loss_db: float = 0.0
    other_losses_db: float = 0.0
    los: Optional[bool] = None
    allow_fallback: bool = False
    model_override: Optional[PropagationModel] = None

    def __post_init__(self):
        validate_lat_lon(self.bs_lat, self.bs_lon, "base station")
        validate_lat_lon(self.ue_lat, self.ue_lon, "user")
        if not 0.0 <= self.tx_power_dbm <= 60.0:
            raise OutOfRangeError("tx_power_dbm must be within 0-60 dBm")
        if not -5.0 <= self.bs_antenna_gain_dbi <= 30.0:
            raise OutOfRangeError("bs_antenna_gain_dbi must be within -5 to 30 dBi")
        if not -10.0 <= self.ue_antenna_gain_dbi <= 10.0:
            raise OutOfRangeError("ue_antenna_gain_dbi must be within -10 to 10 dBi")
        if self.obstruction_loss_db < 0 or self.other_losses_db < 0:
            raise InvalidInputError("obstruction_loss_db and other_losses_db must be >= 0")
        if self.technology not in ("LTE", "NR"):
            raise InvalidInputError("technology must be 'LTE' or 'NR'")
        if self.building_type not in BUILDING_TYPES:
            raise InvalidInputError(f"building_type must be one of {BUILDING_TYPES}")
        if self.bs_height_m <= 0 or self.ue_height_m <= 0:
            raise InvalidInputError("antenna heights must be > 0")


@dataclass(frozen=True)
class LinkResult:
    rsrp_dbm: float
    path_loss_db: float
    propagation_model: str
    selection_reason: str
    distance_2d_m: float
    distance_3d_m: float
    quality: str
    los: Optional[bool]
    shadow_sigma_db: float
    components: dict = field(default_factory=dict)
    warnings: tuple = ()


def compute_link(scenario: LinkScenario, *, shadow_fading: bool = False,
                 rng: np.random.Generator | None = None) -> LinkResult:
    """Compute RSRP for one BS-UE pair. ``shadow_fading=False`` returns the median (deterministic)."""
    d2d = haversine_distance_m(scenario.bs_lat, scenario.bs_lon, scenario.ue_lat, scenario.ue_lon)
    if d2d <= 0:
        raise InvalidInputError("user and base station are at the same location; distance must be > 0")
    d3d = distance_3d_m(d2d, scenario.bs_height_m, scenario.ue_height_m)
    n_rb = number_of_resource_blocks(scenario.technology, scenario.bandwidth_mhz, scenario.scs_khz)

    if scenario.model_override is not None:
        selection = ModelSelection(scenario.model_override, "model explicitly overridden by caller")
    else:
        selection = select_model(
            technology=scenario.technology, frequency_mhz=scenario.frequency_mhz, distance_2d_m=d2d,
            bs_height_m=scenario.bs_height_m, ue_height_m=scenario.ue_height_m,
            environment=scenario.environment, cell_type=scenario.cell_type,
            allow_fallback=scenario.allow_fallback,
        )

    warnings = list(selection.warnings)
    d_km, f = d2d / 1000.0, scenario.frequency_mhz
    los_used: Optional[bool] = None
    model = selection.model

    if model in (PropagationModel.TR38901_UMA, PropagationModel.TR38901_UMI):
        sc = Scenario.UMA if model == PropagationModel.TR38901_UMA else Scenario.UMI
        los_used = scenario.los if scenario.los is not None else bool(
            los_probability(sc, d2d, scenario.ue_height_m) >= 0.5)
        res = path_loss_38901(sc, d2d, f, scenario.bs_height_m, scenario.ue_height_m, los_used)
        path_loss, sigma = float(res.path_loss_db), float(res.shadow_sigma_db)
        warnings += list(res.warnings)
    elif model == PropagationModel.COST231_HATA:
        env = _HATA_ENV.get(scenario.environment)
        path_loss = cost231_hata_path_loss_db(d_km, f, scenario.bs_height_m, scenario.ue_height_m, env or scenario.environment)
        sigma = HATA_SHADOW_SIGMA_DB
    elif model == PropagationModel.OKUMURA_HATA:
        path_loss = okumura_hata_path_loss_db(d_km, f, scenario.bs_height_m, scenario.ue_height_m,
                                              _OKUMURA_ENV[scenario.environment])
        sigma = HATA_SHADOW_SIGMA_DB
    elif model == PropagationModel.LOG_DISTANCE:
        path_loss = log_distance_path_loss_db(d3d, f, environment=scenario.environment)
        sigma = DEFAULT_SHADOW_SIGMA_DB
    else:  # FSPL
        path_loss = free_space_path_loss_db(d3d / 1000.0, f)
        sigma = 0.0

    penetration = 0.0
    if scenario.indoor:
        pen = o2i_penetration_loss(f, scenario.building_type, scenario.indoor_depth_m)
        penetration = pen.mean_db
        sigma = math.hypot(sigma, pen.sigma_db)

    fading = float(shadow_fading_db(sigma, rng=rng)) if shadow_fading else 0.0
    per_re_power = scenario.tx_power_dbm - 10.0 * math.log10(12 * n_rb)
    rsrp = (per_re_power + scenario.bs_antenna_gain_dbi + scenario.ue_antenna_gain_dbi - path_loss
            - penetration - scenario.obstruction_loss_db - scenario.other_losses_db + fading)

    return LinkResult(
        rsrp_dbm=float(rsrp), path_loss_db=float(path_loss), propagation_model=model.value,
        selection_reason=selection.reason, distance_2d_m=d2d, distance_3d_m=d3d,
        quality=classify_rsrp(rsrp), los=los_used, shadow_sigma_db=float(sigma),
        components={
            "tx_power_per_re_dbm": per_re_power, "bs_antenna_gain_dbi": scenario.bs_antenna_gain_dbi,
            "ue_antenna_gain_dbi": scenario.ue_antenna_gain_dbi, "path_loss_db": float(path_loss),
            "penetration_loss_db": penetration, "obstruction_loss_db": scenario.obstruction_loss_db,
            "other_losses_db": scenario.other_losses_db, "shadow_fading_db": fading, "n_resource_blocks": n_rb,
        },
        warnings=tuple(warnings),
    )
