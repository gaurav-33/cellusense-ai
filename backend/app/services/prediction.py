"""Single-link signal prediction: physics baseline + (when valid) calibrated ML prediction."""
from __future__ import annotations

import pandas as pd

from app.datasets.schema import BAND_CATALOG
from app.geo.spatial import geodesic_distance_m
from app.ml import registry
from app.ml.registry import ModelNotFoundError
from app.propagation import LinkScenario, compute_link
from app.propagation.exceptions import InvalidInputError
from app.propagation.link_budget import classify_rsrp

QUALITY_HINTS = {
    "Excellent": "Strong signal: full data rates are generally possible, including indoors.",
    "Good": "Good signal: reliable service with good throughput in most conditions.",
    "Fair": "Fair signal: usable, but throughput drops and indoor service may degrade.",
    "Poor": "Poor signal at the cell edge: expect low throughput, retransmissions and drop risk.",
    "Very poor": "Very poor signal: service is unlikely to be reliable (possible coverage hole).",
}
QUALITY_NOTE = "RSRP quality classes (-80/-90/-100/-110 dBm) follow a common industry convention, not a 3GPP standard."


def resolve_radio(req) -> dict:
    if req.band:
        if req.band not in BAND_CATALOG:
            raise InvalidInputError(f"unknown band '{req.band}', expected one of {sorted(BAND_CATALOG)}")
        spec = BAND_CATALOG[req.band]
        return {"band": req.band, **spec}
    bw = req.bandwidth_mhz or (10.0 if req.technology == "LTE" else 20.0)
    return {"band": None, "technology": req.technology, "frequency_mhz": req.frequency_mhz, "bandwidth_mhz": bw,
            "scs_khz": req.scs_khz}


def build_scenario(req, radio: dict) -> LinkScenario:
    return LinkScenario(
        bs_lat=req.bs_latitude, bs_lon=req.bs_longitude, ue_lat=req.user_latitude, ue_lon=req.user_longitude,
        frequency_mhz=radio["frequency_mhz"], tx_power_dbm=req.tx_power_dbm, bs_height_m=req.antenna_height_m,
        ue_height_m=req.ue_height_m, bs_antenna_gain_dbi=req.antenna_gain_dbi, technology=radio["technology"],
        bandwidth_mhz=radio["bandwidth_mhz"], scs_khz=radio["scs_khz"] if radio["technology"] == "NR" else 15,
        environment=req.environment_type, cell_type=req.cell_type, indoor=req.indoor, building_type=req.building_type,
        indoor_depth_m=req.indoor_depth_m, obstruction_loss_db=req.obstruction_loss_db, los=req.los)


def _factors_from_link(link) -> list[dict]:
    c = link.components
    items = [("Transmit power per resource element", c["tx_power_per_re_dbm"], "gain"),
             ("Base-station antenna gain", c["bs_antenna_gain_dbi"], "gain"),
             ("User antenna gain", c["ue_antenna_gain_dbi"], "gain"),
             (f"Path loss ({link.propagation_model})", -c["path_loss_db"], "loss")]
    if c["penetration_loss_db"]:
        items.append(("Building penetration loss", -c["penetration_loss_db"], "loss"))
    if c["obstruction_loss_db"]:
        items.append(("Obstruction loss", -c["obstruction_loss_db"], "loss"))
    if c["other_losses_db"]:
        items.append(("Other losses", -c["other_losses_db"], "loss"))
    return [{"factor": n, "contribution_db": float(v), "type": t} for n, v, t in items]


def predict_signal(req, settings, model_row) -> dict:
    radio = resolve_radio(req)
    link = compute_link(build_scenario(req, radio))
    distance_km = link.distance_2d_m / 1000.0
    warnings = list(link.warnings)
    physics = {"rsrp_dbm": link.rsrp_dbm, "path_loss_db": link.path_loss_db, "propagation_model": link.propagation_model,
               "selection_reason": link.selection_reason, "los_assumed": link.los,
               "shadow_fading_sigma_db": link.shadow_sigma_db,
               "note": "Median estimate (shadow fading not applied); +/- the fading sigma describes location variability."}

    ml, ml_reason, bundle, report = None, None, None, None
    if req.method != "physics":
        try:
            bundle = registry.load_bundle(settings.model_dir)
            report = registry.load_report(settings.model_dir)
            issue = registry.support_issue(bundle, radio["frequency_mhz"], distance_km)
            if issue:
                ml_reason = issue
                bundle = None
        except ModelNotFoundError as exc:
            ml_reason = str(exc)
    if req.method == "ml" and bundle is None:
        raise ModelNotFoundError(f"ML prediction unavailable: {ml_reason}")

    row = pd.DataFrame([{
        "latitude": req.user_latitude, "longitude": req.user_longitude, "bs_latitude": req.bs_latitude,
        "bs_longitude": req.bs_longitude, "distance_km": distance_km, "frequency_mhz": radio["frequency_mhz"],
        "tx_power_dbm": req.tx_power_dbm, "antenna_height_m": req.antenna_height_m,
        "antenna_gain_dbi": req.antenna_gain_dbi, "base_station_height": req.base_station_elevation_m,
        "building_density": req.building_density, "indoor_outdoor": "indoor" if req.indoor else "outdoor",
        "environment_type": req.environment_type, "terrain_category": req.terrain_category,
        "obstruction_loss_db": req.obstruction_loss_db}])
    uncertainty, factors = None, _factors_from_link(link)
    factor_method = "physics link budget (dB contribution to RSRP)"
    if bundle is not None:
        pred = registry.predict_frame(bundle, row)
        exp = registry.explain_row(bundle, row)
        ml = {"rsrp_dbm": float(pred["rsrp_dbm"][0]), "model_version": report["version"],
              "algorithm": report["selected_label"],
              "trained_on": report["provenance_counts"], "interpretation": report["interpretation"]}
        uncertainty = {"calibrated": True, "level": 1 - bundle["alpha"], "lower_dbm": float(pred["lower_dbm"][0]),
                       "upper_dbm": float(pred["upper_dbm"][0]), "half_width_db": float(pred["half_width_db"]),
                       "method": report["uncertainty"]["method"],
                       "empirical_test_coverage": report["uncertainty"]["empirical_test_coverage"]}
        ml["explanation"] = exp
    primary = "ml" if ml is not None and req.method in ("auto", "ml") else "physics"
    rsrp = ml["rsrp_dbm"] if primary == "ml" else physics["rsrp_dbm"]
    if primary == "physics" and req.method == "auto" and ml_reason:
        warnings.append(f"ML model not used: {ml_reason}")
    if primary == "physics":
        uncertainty = {"calibrated": False, "shadow_fading_sigma_db": link.shadow_sigma_db,
                       "note": "No calibrated interval: only the model's shadow-fading standard deviation is "
                               "available. It is not validated against measurements."}
    if ml is not None and primary == "ml":
        factors = ml["explanation"]["contributions"]
        factor_method = f"ML explanation ({ml['explanation']['method']}), dB relative to the training reference"
    quality = classify_rsrp(rsrp)
    to_towers = float(geodesic_distance_m(req.user_latitude, req.user_longitude, req.bs_latitude, req.bs_longitude))
    prov_note = ("Model-generated prediction"
                 + (f" (ML model trained on {', '.join(report['provenance_counts'])} data)" if primary == "ml" else
                    " (physics propagation model; no measurements involved)")
                 + ". It is not a measurement.")
    return {"primary_method": primary, "rsrp_dbm": float(rsrp), "quality": quality,
            "quality_interpretation": QUALITY_HINTS[quality], "quality_note": QUALITY_NOTE,
            "path_loss_db": link.path_loss_db, "propagation_model": link.propagation_model,
            "selection_reason": link.selection_reason, "distance_m": link.distance_2d_m,
            "distance_geodesic_wgs84_m": to_towers,
            "location_context": {
                "user_latitude": req.user_latitude,
                "user_longitude": req.user_longitude,
                "user_altitude_m": getattr(req, "user_altitude_m", None),
                "bs_latitude": req.bs_latitude,
                "bs_longitude": req.bs_longitude,
                "base_station_elevation_m": req.base_station_elevation_m,
            },
            "radio": radio, "physics": physics, "ml": ml,
            "ml_unavailable_reason": ml_reason if ml is None else None, "uncertainty": uncertainty,
            "contributing_factors": {"method": factor_method, "items": factors},
            "link_budget_components": link.components, "warnings": warnings, "data_note": prov_note}
