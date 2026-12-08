"""Simple demonstration endpoints: zero-config GET prediction and one-step demo bootstrap."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_settings
from app.api.schemas import SignalRequest, Tech
from app.config import Settings
from app.datasets.synthetic import SyntheticConfig, generate_synthetic_dataset
from app.db.models import Dataset, PredictionHistory
from app.services import datastore, jobs, location
from app.services.prediction import predict_signal
from app.services.util import clean_json

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.get("/predict")
def demo_predict(
    latitude: Optional[float] = Query(None, ge=-90, le=90),
    longitude: Optional[float] = Query(None, ge=-180, le=180),
    dataset_id: Optional[int] = Query(None, ge=1),
    technology: Optional[Tech] = Query(None),
    band: Optional[str] = Query(None),
    indoor: bool = Query(False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Single-GET demo prediction: auto-resolves location, altitude, base station, and predicts RSRP."""
    resolved = location.resolve_prediction_parameters(
        db,
        user_latitude=latitude,
        user_longitude=longitude,
        dataset_id=dataset_id,
        technology=technology,
        band=band,
        indoor=indoor,
        enable_external=settings.enable_external_lookup,
    )
    req = SignalRequest(**resolved["prediction_payload"])
    result = clean_json(predict_signal(req, settings, None))
    model_row = datastore.active_model_row(db) if result["ml"] else None
    rec = PredictionHistory(
        model_version_id=model_row.id if model_row else None,
        request=req.model_dump(),
        user_latitude=req.user_latitude,
        user_longitude=req.user_longitude,
        bs_latitude=req.bs_latitude,
        bs_longitude=req.bs_longitude,
        predicted_rsrp_dbm=result["rsrp_dbm"],
        path_loss_db=result["path_loss_db"],
        propagation_model=result["propagation_model"],
        primary_method=result["primary_method"],
        result=result,
    )
    db.add(rec)
    db.commit()
    return clean_json({
        "prediction_id": rec.id,
        "summary": {
            "rsrp_dbm": result["rsrp_dbm"],
            "quality": result["quality"],
            "method": result["primary_method"],
            "propagation_model": result["propagation_model"],
            "distance_m": result["distance_m"],
            "user_location": resolved["user_location"],
            "base_station": resolved["base_station"],
        },
        "details": result,
    })


@router.post("/quick-start")
def demo_quick_start(
    request: Request,
    latitude: Optional[float] = Query(None, ge=-90, le=90),
    longitude: Optional[float] = Query(None, ge=-180, le=180),
    n_sites: int = Query(4, ge=1, le=20),
    n_points: int = Query(600, ge=200, le=5000),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """One-step demo setup: creates a demo dataset if none exists, trains a fast model, and runs a sample prediction."""
    ds = db.scalars(select(Dataset).order_by(Dataset.id.desc())).first()
    if ds is None:
        if latitude is None or longitude is None:
            detected = location.detect_user_location(enable_external=settings.enable_external_lookup)
            c_lat = detected["latitude"] if latitude is None else latitude
            c_lon = detected["longitude"] if longitude is None else longitude
        else:
            c_lat, c_lon = latitude, longitude
        cfg = SyntheticConfig(
            n_sites=n_sites,
            n_points=n_points,
            center_lat=c_lat,
            center_lon=c_lon,
            region_radius_km=5.0,
            bands=("B3", "B5", "n78"),
            seed=42,
        )
        stations, meas = generate_synthetic_dataset(cfg)
        ds = datastore.save_dataset(
            db,
            name="demo-dataset",
            provenance="simulated",
            source=meas["source"].iloc[0],
            description="Quick-start demonstration dataset (simulated).",
            measurements=meas,
            stations=stations,
            report=None,
        )

    model_row = datastore.active_model_row(db)
    training_result = None
    if model_row is None:
        job_id = request.app.state.jobs.create("training")
        req_train = SimpleNamespace(
            dataset_id=ds.id,
            algorithms=["linear_regression", "gradient_boosting"],
            seed=42,
            n_iter=2,
            n_splits=3,
            include_coordinates=True,
        )
        jobs._run_training(request.app, job_id, req_train)
        job = request.app.state.jobs.get(job_id)
        if job and job["status"] == "completed":
            training_result = job["result"]

    sample = demo_predict(
        latitude=latitude,
        longitude=longitude,
        dataset_id=ds.id,
        technology=None,
        band=None,
        indoor=False,
        db=db,
        settings=settings,
    )
    return clean_json({
        "ready": True,
        "dataset": datastore.dataset_dict(ds, datastore.count_stations(db, ds.id)),
        "trained_model": training_result or (
            {"version": model_row.version, "algorithm": model_row.algorithm} if model_row else None
        ),
        "sample_prediction": sample["summary"],
    })
