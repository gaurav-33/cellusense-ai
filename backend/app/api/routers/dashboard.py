from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_settings
from app.config import Settings
from app.db.models import BaseStation, Dataset, Measurement, ModelVersion
from app.geo.coverage import STRONG_DBM, AreaSpec, build_grid, compute_coverage, summarize
from app.ml import registry
from app.services import datastore, selection
from app.services.util import clean_json

router = APIRouter(prefix="/api", tags=["dashboard"])


def _distribution(values: np.ndarray, weak: float = -100.0) -> dict:
    v = values[np.isfinite(values)]
    n = len(v)
    if not n:
        return {"n": 0, "strong": 0, "moderate": 0, "weak": 0}
    strong, weak_n = int((v >= STRONG_DBM).sum()), int((v < weak).sum())
    return {"n": n, "strong": strong, "moderate": n - strong - weak_n, "weak": weak_n,
            "definition": f"strong >= {STRONG_DBM:g} dBm, weak < {weak:g} dBm", "mean_dbm": float(v.mean())}


class _Sel:  # minimal selection object for the coverage overview
    def __init__(self):
        self.area, self.margin_km, self.resolution_m = None, 2.0, 500.0


@router.get("/dashboard")
def dashboard(dataset_id: Optional[int] = Query(None, ge=1), db: Session = Depends(get_db),
              settings: Settings = Depends(get_settings)):
    n_datasets = db.scalar(select(func.count()).select_from(Dataset)) or 0
    ds = None
    if dataset_id:
        ds = datastore.get_dataset_or_404(db, dataset_id)
    else:
        row = datastore.active_model_row(db)
        if row and row.trained_on_dataset_id:
            ds = db.get(Dataset, row.trained_on_dataset_id)
        if ds is None:
            ds = db.scalars(select(Dataset).order_by(Dataset.id.desc())).first()
    out = {"n_datasets": n_datasets, "dataset": None, "stations": None, "measurements": None, "observed": None,
           "predicted": None, "model": None, "coverage_overview": None, "notes": []}
    try:
        report = registry.load_report(settings.model_dir)
        sel = report["models"][report["selected_model"]]
        out["model"] = {"version": report["version"], "label": report["selected_label"], "cv": sel["cv"], "test": sel["test"],
                        "all_models": {k: {"label": m["label"], "test": m["test"], "cv": m["cv"]} for k, m in report["models"].items()},
                        "interpretation": report["interpretation"]}
    except registry.ModelNotFoundError:
        report = None
    if ds is None:
        out["notes"].append("No dataset yet: generate a synthetic dataset or upload a CSV on the Datasets page.")
        return clean_json(out)

    n_st = datastore.count_stations(db, ds.id)
    n_sites = db.scalar(select(func.count()).select_from(
        select(BaseStation.latitude, BaseStation.longitude).where(BaseStation.dataset_id == ds.id).distinct().subquery()))
    out["dataset"] = datastore.dataset_dict(ds, n_st)
    out["stations"] = {"stations": n_st, "sites": n_sites}
    out["measurements"] = {"count": ds.row_count, "provenance": ds.provenance}
    rsrp = np.array([r[0] for r in db.execute(select(Measurement.rsrp_dbm).where(Measurement.dataset_id == ds.id)).all()], dtype=float)
    out["observed"] = {"label": f"RSRP values stored in the dataset ({ds.provenance})", **_distribution(rsrp)}

    # model-predicted RSRP over a sample of this dataset's points (only if the model can score them)
    if report is not None:
        df = datastore.load_measurements(db, ds.id)
        df = df[df["distance_km"].notna() & df["frequency_mhz"].notna()]
        if len(df) > 2000:
            df = df.sample(2000, random_state=0)
        if len(df):
            bundle = registry.load_bundle(settings.model_dir)
            pred = registry.predict_frame(bundle, df)["rsrp_dbm"]
            out["predicted"] = {"label": f"ML-predicted RSRP on {len(df)} sampled points of this dataset (model-generated)",
                                "model_version": report["version"], **_distribution(pred)}
    if out["predicted"] is None and "baseline_rsrp_dbm" in (datastore.DB_MEASUREMENT_COLUMNS):
        base = np.array([r[0] for r in db.execute(select(Measurement.baseline_rsrp_dbm).where(Measurement.dataset_id == ds.id)).all()], dtype=float)
        if np.isfinite(base).any():
            out["predicted"] = {"label": "Physics-model RSRP for this dataset's points (no ML model trained yet)", **_distribution(base)}

    stations, skipped = datastore.to_station_specs(db, ds.id)
    if stations:
        stations = stations[:60]
        area, info = selection.resolve_area(_Sel(), stations)
        res = compute_coverage(stations, area, grid=build_grid(area))
        s = summarize(res)
        out["coverage_overview"] = {"label": "Physics-model best-server coverage across all bands (median RSRP, uniform environment)",
                                    "area_km2": s["area_km2"], "pct_strong": s["pct_strong"], "pct_moderate": s["pct_moderate"],
                                    "pct_weak": s["pct_weak"], "mean_rsrp_dbm": s["mean_rsrp_dbm"],
                                    "n_stations_used": len(stations), "resolution_m": area.resolution_m}
    return clean_json(out)
