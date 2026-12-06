"""In-process background job tracking for model training (single worker, thread based)."""
from __future__ import annotations

import logging
import threading
import uuid
from datetime import datetime, timezone

from sqlalchemy import update

from app.api.errors import ApiError
from app.db.models import ModelVersion
from app.ml import registry
from app.ml.training import TrainingConfig, train_and_compare
from . import datastore

log = logging.getLogger("cellusense.jobs")


class JobStore:
    def __init__(self):
        self._jobs: dict[str, dict] = {}
        self._lock = threading.Lock()

    def create(self, kind: str) -> str:
        with self._lock:
            if any(j["status"] == "running" for j in self._jobs.values() if j["kind"] == kind):
                raise ApiError(409, "job_running", f"a {kind} job is already running; wait for it to finish")
            job_id = uuid.uuid4().hex[:12]
            self._jobs[job_id] = {"id": job_id, "kind": kind, "status": "running", "progress": 0.0, "message": "queued",
                                  "result": None, "error": None, "started_at": datetime.now(timezone.utc).isoformat()}
            return job_id

    def update(self, job_id: str, **fields):
        with self._lock:
            self._jobs[job_id].update(fields)

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            j = self._jobs.get(job_id)
            return dict(j) if j else None


def _run_training(app, job_id: str, req, user_id: int | None):
    settings, jobs = app.state.settings, app.state.jobs
    db = app.state.session_factory()
    try:
        ds = datastore.get_dataset_or_404(db, req.dataset_id)
        df = datastore.load_measurements(db, req.dataset_id)
        cfg = TrainingConfig(seed=req.seed, n_iter=req.n_iter, n_splits=req.n_splits, algorithms=tuple(req.algorithms),
                             include_coordinates=req.include_coordinates, n_jobs=settings.training_n_jobs)
        outcome = train_and_compare(df, cfg, progress=lambda m, f: jobs.update(job_id, message=m, progress=float(f)))
        version, vdir = registry.save_outcome(outcome, settings.model_dir, activate=True)
        best = outcome.report["models"][outcome.selected]
        db.execute(update(ModelVersion).where(ModelVersion.is_active.is_(True)).values(is_active=False))
        db.add(ModelVersion(name=f"rsrp-{outcome.selected}", algorithm=outcome.selected, version=version,
                            target=cfg.target, trained_on_dataset_id=ds.id,
                            trained_on_provenance=",".join(sorted(outcome.report["provenance_counts"])) or ds.provenance,
                            hyperparameters=best["best_params"],
                            metrics={"cv": best["cv"], "test": best["test"], "selection": outcome.report["selection_criterion"]},
                            validation_scheme=outcome.report["validation_scheme"], random_seed=cfg.seed,
                            artifact_path=str(vdir), is_active=True))
        db.commit()
        jobs.update(job_id, status="completed", progress=1.0, message="done",
                    result={"version": version, "selected_model": outcome.selected,
                            "test_metrics": best["test"], "cv_metrics": best["cv"]})
    except Exception as exc:  # surface the reason to the UI; details go to the log
        log.exception("training job failed")
        db.rollback()
        msg = str(exc) if isinstance(exc, (ValueError, ApiError)) else f"{type(exc).__name__}: {exc}"
        jobs.update(job_id, status="failed", error=getattr(exc, "message", msg), message="failed")
    finally:
        db.close()


def start_training(app, req, user_id: int | None) -> str:
    job_id = app.state.jobs.create("training")
    threading.Thread(target=_run_training, args=(app, job_id, req, user_id), daemon=True, name=f"train-{job_id}").start()
    return job_id
