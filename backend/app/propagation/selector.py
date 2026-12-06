"""Deterministic propagation-model selection with explicit validity checks.

LTE macro: COST-231 Hata (1.5-2.0 GHz) or Okumura-Hata (0.15-1.5 GHz) when their ranges hold,
otherwise TR 38.901. NR: TR 38.901. If nothing applies, ``OutOfRangeError`` lists why, unless
``allow_fallback`` is set, which returns log-distance with a loud warning.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .exceptions import InvalidInputError, OutOfRangeError

FR1_MAX_MHZ = 7125.0
MIN_SUPPORTED_MHZ = 150.0


class PropagationModel(str, Enum):
    FSPL = "FSPL"
    LOG_DISTANCE = "Log-distance"
    OKUMURA_HATA = "Okumura-Hata"
    COST231_HATA = "COST-231 Hata"
    TR38901_UMA = "TR 38.901 UMa"
    TR38901_UMI = "TR 38.901 UMi"


@dataclass(frozen=True)
class ModelSelection:
    model: PropagationModel
    reason: str
    warnings: tuple = ()


def _violations(checks):
    return [msg for ok, msg in checks if not ok]


def select_model(
    *,
    technology: str,
    frequency_mhz: float,
    distance_2d_m: float,
    bs_height_m: float,
    ue_height_m: float,
    environment: str,
    cell_type: str,
    allow_fallback: bool = False,
) -> ModelSelection:
    if technology not in ("LTE", "NR"):
        raise InvalidInputError("technology must be 'LTE' or 'NR'")
    if cell_type not in ("macro", "micro"):
        raise InvalidInputError("cell_type must be 'macro' or 'micro'")
    if environment not in ("rural", "suburban", "urban", "dense_urban"):
        raise InvalidInputError("environment must be rural, suburban, urban or dense_urban")
    if not MIN_SUPPORTED_MHZ <= frequency_mhz <= FR1_MAX_MHZ:
        raise OutOfRangeError(
            f"frequency {frequency_mhz} MHz is outside the supported {MIN_SUPPORTED_MHZ:g}-{FR1_MAX_MHZ:g} MHz "
            "range (FR2/mmWave needs blockage and oxygen-absorption modelling, not implemented)"
        )

    d_km = distance_2d_m / 1000.0
    macro_geometry = [
        (1.0 <= d_km <= 20.0, f"distance {d_km:.3f} km not in 1-20 km"),
        (30.0 <= bs_height_m <= 200.0, f"BS height {bs_height_m:g} m not in 30-200 m"),
        (1.0 <= ue_height_m <= 10.0, f"UE height {ue_height_m:g} m not in 1-10 m"),
        (cell_type == "macro", "cell_type is not macro"),
    ]
    rejected: dict[str, list[str]] = {}

    if technology == "LTE":
        cost_issues = _violations(
            macro_geometry + [(1500.0 <= frequency_mhz <= 2000.0, "frequency not in 1500-2000 MHz"),
                              (environment != "rural", "rural terrain not covered by COST-231")]
        )
        if not cost_issues:
            return ModelSelection(PropagationModel.COST231_HATA, "LTE macro within COST-231 Hata validity range")
        rejected["COST-231 Hata"] = cost_issues

        hata_issues = _violations(macro_geometry + [(150.0 <= frequency_mhz <= 1500.0, "frequency not in 150-1500 MHz")])
        if not hata_issues:
            return ModelSelection(PropagationModel.OKUMURA_HATA, "LTE macro within Okumura-Hata validity range")
        rejected["Okumura-Hata"] = hata_issues

    scenario_model = PropagationModel.TR38901_UMI if cell_type == "micro" else PropagationModel.TR38901_UMA
    tr_issues = _violations(
        [
            (500.0 <= frequency_mhz, "frequency below 500 MHz"),
            (10.0 <= distance_2d_m <= 5000.0, f"distance {distance_2d_m:.1f} m not in 10-5000 m"),
            (1.5 <= ue_height_m <= 22.5, f"UE height {ue_height_m:g} m not in 1.5-22.5 m"),
            (3.0 <= bs_height_m <= 150.0, f"BS height {bs_height_m:g} m not in 3-150 m"),
        ]
    )
    if not tr_issues:
        warnings = []
        if technology == "LTE":
            warnings.append("TR 38.901 applied to an LTE carrier (the spec covers 0.5-100 GHz regardless of RAT)")
        if environment == "rural":
            warnings.append("38.901 RMa is not implemented; UMa/UMi used as a rough proxy for rural terrain")
        reason = "NR within TR 38.901 validity range" if technology == "NR" else "LTE outside Hata ranges; TR 38.901 range holds"
        return ModelSelection(scenario_model, reason, tuple(warnings))
    rejected[scenario_model.value] = tr_issues

    detail = "; ".join(f"{name}: {', '.join(msgs)}" for name, msgs in rejected.items())
    if allow_fallback:
        return ModelSelection(
            PropagationModel.LOG_DISTANCE,
            "no standard model applicable; generic log-distance fallback",
            (f"FALLBACK: results are low-confidence ({detail})",),
        )
    raise OutOfRangeError(f"no propagation model applicable. {detail}")
