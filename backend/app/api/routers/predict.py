from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_settings
from app.api.errors import ApiError
from app.api.schemas import AutoSignalRequest, CoverageRequest, SignalRequest
from app.config import Settings
from app.db.models import CoverageAnalysis, PredictionHistory
from app.geo.coverage import (build_grid, compact_grid, compare_technologies, compute_coverage, summarize,
                              station_comparison, weak_area_geojson)
from app.ml import registry
from app.optimization.analysis import find_gaps
from app.services import datastore, location, selection
from app.services.prediction import predict_signal
from app.services.util import clean_json

router = APIRouter(prefix="/api", tags=["prediction"])

COVERAGE_NOTE = ("Model-generated coverage estimate on a grid under uniform environment assumptions; not a measurement "
                 "and not validated against a real network.")


@router.post("/predict/signal")
def predict_signal_endpoint(body: SignalRequest, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    if None in (body.user_latitude, body.user_longitude, body.bs_latitude, body.bs_longitude):
        resolved = location.resolve_prediction_parameters(
            db,
            user_latitude=body.user_latitude,
            user_longitude=body.user_longitude,
            user_altitude_m=body.user_altitude_m,
            technology=body.technology,
            band=body.band,
            indoor=body.indoor,
            enable_external=settings.enable_external_lookup,
        )
        p = resolved["prediction_payload"]
        updates = {k: v for k, v in p.items() if k in type(body).model_fields and k not in body.model_fields_set}
        if body.bs_latitude is None:
            updates["bs_latitude"] = p["bs_latitude"]
        if body.bs_longitude is None:
            updates["bs_longitude"] = p["bs_longitude"]
        if body.user_latitude is None:
            updates["user_latitude"] = p["user_latitude"]
        if body.user_longitude is None:
            updates["user_longitude"] = p["user_longitude"]
        body = body.model_copy(update=updates)

    if body.base_station_elevation_m is None and settings.enable_external_lookup:
        bs_alt, _ = location.lookup_altitude_m(body.bs_latitude, body.bs_longitude, enable_external=True)
        if bs_alt is not None:
            body = body.model_copy(update={"base_station_elevation_m": bs_alt})
    if body.user_altitude_m is None and settings.enable_external_lookup:
        u_alt, _ = location.lookup_altitude_m(body.user_latitude, body.user_longitude, enable_external=True)
        if u_alt is not None:
            body = body.model_copy(update={"user_altitude_m": u_alt})
    result = clean_json(predict_signal(body, settings, None))
    model_row = datastore.active_model_row(db) if result["ml"] else None
    rec = PredictionHistory(
        model_version_id=model_row.id if model_row else None,
        request=body.model_dump(), user_latitude=body.user_latitude, user_longitude=body.user_longitude,
        bs_latitude=body.bs_latitude, bs_longitude=body.bs_longitude, predicted_rsrp_dbm=result["rsrp_dbm"],
        path_loss_db=result["path_loss_db"], propagation_model=result["propagation_model"],
        primary_method=result["primary_method"], result=result)
    db.add(rec)
    db.commit()
    return {"prediction_id": rec.id, **result}


@router.post("/predict/signal/auto")
def predict_signal_auto(body: AutoSignalRequest, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    """Auto-resolve location, altitude, nearest base station, and all parameters, then predict RSRP."""
    resolved = location.resolve_prediction_parameters(
        db,
        user_latitude=body.user_latitude,
        user_longitude=body.user_longitude,
        user_altitude_m=body.user_altitude_m,
        dataset_id=body.dataset_id,
        technology=body.technology,
        band=body.band,
        indoor=body.indoor,
        enable_external=settings.enable_external_lookup,
    )
    payload = {**resolved["prediction_payload"], "method": body.method}
    req = SignalRequest(**payload)
    result = clean_json(predict_signal(req, settings, None))
    model_row = datastore.active_model_row(db) if result["ml"] else None
    rec = PredictionHistory(
        model_version_id=model_row.id if model_row else None,
        request=req.model_dump(), user_latitude=req.user_latitude, user_longitude=req.user_longitude,
        bs_latitude=req.bs_latitude, bs_longitude=req.bs_longitude, predicted_rsrp_dbm=result["rsrp_dbm"],
        path_loss_db=result["path_loss_db"], propagation_model=result["propagation_model"],
        primary_method=result["primary_method"], result=result)
    db.add(rec)
    db.commit()
    return clean_json({"prediction_id": rec.id, "resolved_parameters": resolved, **result})


@router.get("/predictions")
def prediction_history(limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db)):
    q = select(PredictionHistory).order_by(PredictionHistory.id.desc()).limit(limit)
    return {"predictions": [{"id": p.id, "created_at": p.created_at.isoformat(), "rsrp_dbm": p.predicted_rsrp_dbm,
                             "quality": p.result.get("quality"), "method": p.primary_method,
                             "propagation_model": p.propagation_model, "path_loss_db": p.path_loss_db}
                            for p in db.execute(q).scalars()]}


@router.post("/predict/coverage")
def predict_coverage(body: CoverageRequest, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    stations, skipped = selection.resolve_stations(db, body)
    area, area_info = selection.resolve_area(body, stations)
    ctx = selection.to_context(body.context)
    bundle = model_row = None
    if body.method == "ml":
        bundle = registry.load_bundle(settings.model_dir)
        model_row = datastore.active_model_row(db)
    grid = build_grid(area)
    try:
        res = compute_coverage(stations, area, method=body.method, weak_threshold_dbm=body.weak_threshold_dbm, ctx=ctx,
                               ml_bundle=bundle, grid=grid)
    except ValueError as exc:
        raise ApiError(422, "coverage_failed", str(exc))
    summary = summarize(res)
    summary["station_comparison"] = station_comparison(res)
    summary["coverage_gaps"] = find_gaps(res)
    summary["assumptions"] = ["Uniform environment context for every grid cell (see request context).",
                              "No terrain, interference, load or capacity data is modelled.",
                              "Cells where no propagation model is valid are excluded, not counted as weak."]
    weak = weak_area_geojson(res)
    station_info = [{"station_id": s.station_id, "latitude": s.lat, "longitude": s.lon, "technology": s.technology,
                     "frequency_mhz": s.frequency_mhz, "tx_power_dbm": s.tx_power_dbm,
                     "antenna_height_m": s.antenna_height_m} for s in stations]
    out = {"method": body.method, "area": {"min_latitude": area.min_lat, "min_longitude": area.min_lon,
                                           "max_latitude": area.max_lat, "max_longitude": area.max_lon,
                                           "resolution_m": area.resolution_m, **area_info},
           "summary": summary, "grid": compact_grid(res), "weak_area": weak, "stations": station_info,
           "skipped_incomplete_stations": skipped, "data_note": COVERAGE_NOTE}
    if body.compare_technologies:
        out["technology_comparison"] = compare_technologies(stations, area, weak_threshold_dbm=body.weak_threshold_dbm, ctx=ctx)
    out = clean_json(out)
    rec = CoverageAnalysis(
        model_version_id=model_row.id if model_row else None,
        dataset_id=body.dataset_id, kind="coverage", method=body.method,
        parameters={"request": body.model_dump(exclude={"stations"}), "stations": station_info, "area": out["area"]},
        weak_threshold_dbm=body.weak_threshold_dbm, grid_resolution_m=area.resolution_m, summary=out["summary"],
        grid=out["grid"], weak_area_geojson=out["weak_area"])
    db.add(rec)
    db.commit()
    return {"analysis_id": rec.id, **out}
