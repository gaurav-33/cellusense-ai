"""Persistence helpers: store/load datasets, stations and models; convert rows to engine objects."""
from __future__ import annotations

import math
from typing import Optional

import numpy as np
import pandas as pd
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.datasets.schema import MEASUREMENT_COLUMNS
from app.db.models import BaseStation, Dataset, Measurement, ModelVersion
from app.propagation.vectorized import StationSpec

DB_MEASUREMENT_COLUMNS = [c.name for c in Measurement.__table__.columns if c.name not in ("id", "dataset_id")]
CHUNK = 5000


def _py(v):
    if v is None:
        return None
    if isinstance(v, (float, np.floating)):
        return None if not math.isfinite(v) else float(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else v.to_pydatetime()
    if v is pd.NaT:
        return None
    return v


def stations_from_measurements(df: pd.DataFrame) -> pd.DataFrame:
    """Derive stations from rows that carry base-station coordinates (first non-null value per field)."""
    need = {"bs_latitude", "bs_longitude", "frequency_mhz", "technology"}
    if not need.issubset(df.columns):
        return pd.DataFrame()
    d = df[df["bs_latitude"].notna() & df["bs_longitude"].notna() & df["frequency_mhz"].notna() & df["technology"].notna()]
    if d.empty:
        return pd.DataFrame()
    key = d["cell_id"].astype(str) if "cell_id" in d and d["cell_id"].notna().any() else \
        d["bs_latitude"].round(5).astype(str) + "_" + d["bs_longitude"].round(5).astype(str) + "_" + d["frequency_mhz"].astype(str)
    d = d.assign(_key=key)
    agg = d.groupby("_key").agg(latitude=("bs_latitude", "first"), longitude=("bs_longitude", "first"),
                                technology=("technology", "first"), frequency_mhz=("frequency_mhz", "first"),
                                band=("band", "first"), tx_power_dbm=("tx_power_dbm", "first"),
                                antenna_height_m=("antenna_height_m", "first"),
                                antenna_gain_dbi=("antenna_gain_dbi", "first"),
                                environment_type=("environment_type", lambda s: s.dropna().mode().iloc[0] if s.notna().any() else None))
    agg = agg.reset_index().rename(columns={"_key": "station_id"})
    return agg


def save_dataset(db: Session, *, name: str, provenance: str, source: str, description: Optional[str],
                 measurements: pd.DataFrame, stations: Optional[pd.DataFrame], report: Optional[dict],
                 user_id: Optional[int]) -> Dataset:
    ds = Dataset(name=name, provenance=provenance, source=source, description=description,
                 row_count=len(measurements), validation_report=report, uploaded_by=user_id)
    db.add(ds)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "dataset_exists", f"a dataset named '{name}' already exists")
    if stations is None or stations.empty:
        stations = stations_from_measurements(measurements)
    for r in stations.to_dict("records") if stations is not None and not stations.empty else []:
        assumed = [k for k in ("tx_power_dbm", "antenna_height_m", "antenna_gain_dbi", "environment_type")
                   if _py(r.get(k)) is None]
        db.add(BaseStation(
            dataset_id=ds.id, external_cell_id=str(r["station_id"]), technology=r["technology"], band=_py(r.get("band")),
            frequency_mhz=float(r["frequency_mhz"]), bandwidth_mhz=_py(r.get("bandwidth_mhz")), scs_khz=_py(r.get("scs_khz")),
            tx_power_dbm=_py(r.get("tx_power_dbm")), antenna_height_m=_py(r.get("antenna_height_m")),
            antenna_gain_dbi=_py(r.get("antenna_gain_dbi")), environment_type=_py(r.get("environment_type")),
            latitude=float(r["latitude"]), longitude=float(r["longitude"]), is_simulated=(provenance == "simulated"),
            notes=("incomplete parameters (not in file): " + ", ".join(assumed)) if assumed else None))
    m = measurements.rename(columns={"timestamp": "measured_at"})
    cols = [c for c in DB_MEASUREMENT_COLUMNS if c in m.columns]
    records = [{**{k: _py(v) for k, v in row.items()}, "dataset_id": ds.id} for row in m[cols].to_dict("records")]
    for i in range(0, len(records), CHUNK):
        db.execute(insert(Measurement), records[i:i + CHUNK])
    db.commit()
    return ds


def load_measurements(db: Session, dataset_id: int) -> pd.DataFrame:
    rows = db.execute(select(Measurement).where(Measurement.dataset_id == dataset_id).order_by(Measurement.id)).scalars().all()
    if not rows:
        return pd.DataFrame(columns=list(MEASUREMENT_COLUMNS))
    df = pd.DataFrame([{c: getattr(r, c) for c in DB_MEASUREMENT_COLUMNS} for r in rows])
    df = df.rename(columns={"measured_at": "timestamp"})
    ds = db.get(Dataset, dataset_id)
    df["provenance"], df["source"] = ds.provenance, ds.source
    return df


def get_dataset_or_404(db: Session, dataset_id: int) -> Dataset:
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise ApiError(404, "dataset_not_found", f"dataset {dataset_id} not found")
    return ds


def dataset_dict(ds: Dataset, n_stations: Optional[int] = None) -> dict:
    return {"id": ds.id, "name": ds.name, "provenance": ds.provenance, "source": ds.source,
            "description": ds.description, "row_count": ds.row_count, "n_stations": n_stations,
            "is_simulated": ds.provenance == "simulated", "created_at": ds.created_at.isoformat()}


def station_dict(s: BaseStation) -> dict:
    complete = None not in (s.tx_power_dbm, s.antenna_height_m)
    return {"id": s.id, "station_id": s.external_cell_id, "latitude": s.latitude, "longitude": s.longitude,
            "technology": s.technology, "band": s.band, "frequency_mhz": s.frequency_mhz,
            "bandwidth_mhz": s.bandwidth_mhz, "scs_khz": s.scs_khz, "tx_power_dbm": s.tx_power_dbm,
            "antenna_height_m": s.antenna_height_m, "antenna_gain_dbi": s.antenna_gain_dbi,
            "environment_type": s.environment_type, "is_simulated": s.is_simulated, "complete": complete,
            "notes": s.notes}


DEFAULT_BW = {"LTE": 10.0, "NR": 20.0}


def to_station_specs(db: Session, dataset_id: int, technology: Optional[str] = None, band: Optional[str] = None) -> tuple[list[StationSpec], list[str]]:
    """StationSpec objects for a dataset; stations lacking tx power/height are skipped and reported."""
    q = select(BaseStation).where(BaseStation.dataset_id == dataset_id)
    if technology:
        q = q.where(BaseStation.technology == technology)
    if band:
        q = q.where(BaseStation.band == band)
    specs, skipped = [], []
    for s in db.execute(q.order_by(BaseStation.id)).scalars():
        if s.tx_power_dbm is None or s.antenna_height_m is None:
            skipped.append(s.external_cell_id or str(s.id))
            continue
        try:
            specs.append(StationSpec(s.external_cell_id or f"ST{s.id}", s.latitude, s.longitude, s.technology,
                                     s.frequency_mhz, s.tx_power_dbm, s.antenna_height_m, s.antenna_gain_dbi or 15.0,
                                     s.bandwidth_mhz or DEFAULT_BW[s.technology], s.scs_khz or 15,
                                     s.environment_type or "urban"))
        except Exception:
            skipped.append(s.external_cell_id or str(s.id))
    return specs, skipped


def count_stations(db: Session, dataset_id: int) -> int:
    return db.scalar(select(func.count()).select_from(BaseStation).where(BaseStation.dataset_id == dataset_id)) or 0


def active_model_row(db: Session) -> Optional[ModelVersion]:
    return db.execute(select(ModelVersion).where(ModelVersion.is_active.is_(True)).order_by(ModelVersion.id.desc())).scalars().first()
