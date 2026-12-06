from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.deps import current_user, get_db, get_settings
from app.api.errors import ApiError
from app.api.schemas import TrainRequest
from app.config import Settings
from app.db.models import ModelVersion, User
from app.ml import registry
from app.ml.training import ALGORITHMS
from app.services import datastore, jobs
from app.services.util import clean_json

router = APIRouter(prefix="/api/models", tags=["models"])


def _report_or_none(settings: Settings, version: Optional[str]):
    try:
        return registry.load_report(settings.model_dir, version)
    except registry.ModelNotFoundError:
        if version:
            raise
        return None


@router.get("/metrics")
def model_metrics(version: Optional[str] = Query(None, pattern=r"^v\d{4}$"), settings: Settings = Depends(get_settings)):
    r = _report_or_none(settings, version)
    if r is None:
        return {"available": False, "message": "No trained model yet. Train one from a dataset first."}
    sel = r["models"][r["selected_model"]]
    return clean_json({
        "available": True, "version": r["version"], "created_at": r["created_at"], "selected_model": r["selected_model"],
        "selected_label": r["selected_label"], "selection_criterion": r["selection_criterion"],
        "validation_scheme": r["validation_scheme"], "target": r["target"], "metrics": {"cv": sel["cv"], "test": sel["test"]},
        "physics_baseline": r["physics_baseline"], "uncertainty": r["uncertainty"], "interpretation": r["interpretation"],
        "provenance_counts": r["provenance_counts"], "n_rows_used": r["n_rows_used"], "n_groups": r["n_groups"],
        "n_train_groups": r["n_train_groups"], "n_test_groups": r["n_test_groups"], "seed": r["seed"],
        "is_active": version is None or version == registry.active_version(settings.model_dir)})


@router.get("/comparison")
def model_comparison(version: Optional[str] = Query(None, pattern=r"^v\d{4}$"), settings: Settings = Depends(get_settings)):
    r = _report_or_none(settings, version)
    if r is None:
        return {"available": False, "message": "No trained model yet. Train one from a dataset first."}
    return clean_json({"available": True, **{k: r[k] for k in (
        "version", "selected_model", "selected_label", "selection_criterion", "validation_scheme", "interpretation",
        "models", "physics_baseline", "error_distribution", "actual_vs_predicted", "feature_importance", "shap",
        "uncertainty", "features", "excluded_rows", "n_train_rows", "n_test_rows", "library_versions")}})


@router.get("/versions")
def versions(db: Session = Depends(get_db)):
    rows = db.execute(select(ModelVersion).order_by(ModelVersion.id.desc())).scalars().all()
    return {"versions": [{"id": m.id, "version": m.version, "name": m.name, "algorithm": m.algorithm,
                          "trained_on_dataset_id": m.trained_on_dataset_id, "trained_on_provenance": m.trained_on_provenance,
                          "metrics": m.metrics, "is_active": m.is_active, "created_at": m.created_at.isoformat()} for m in rows]}


@router.post("/train", status_code=202)
def train(body: TrainRequest, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    bad = [a for a in body.algorithms if a not in ALGORITHMS]
    if bad:
        raise ApiError(422, "invalid_algorithm", f"unknown algorithm(s) {bad}; choose from {list(ALGORITHMS)}")
    datastore.get_dataset_or_404(db, body.dataset_id)
    job_id = jobs.start_training(request.app, body, user.id)
    return {"job_id": job_id, "status": "running", "poll": f"/api/models/jobs/{job_id}"}


@router.get("/jobs/{job_id}")
def job_status(job_id: str, request: Request):
    job = request.app.state.jobs.get(job_id)
    if job is None:
        raise ApiError(404, "job_not_found", f"job {job_id} not found")
    return clean_json(job)


@router.post("/{version}/activate")
def activate(version: str, db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
             user: User = Depends(current_user)):
    registry.set_active(settings.model_dir, version)
    db.execute(update(ModelVersion).values(is_active=False))
    row = db.scalars(select(ModelVersion).where(ModelVersion.version == version)).first()
    if row:
        row.is_active = True
    db.commit()
    return {"active_version": version}
