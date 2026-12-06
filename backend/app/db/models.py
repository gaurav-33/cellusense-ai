"""SQLAlchemy ORM models. Mirrors backend/db/schema.sql.

Coordinates are stored as plain latitude/longitude columns so the same models run on SQLite (tests,
quick start) and PostgreSQL. On PostgreSQL, ``db.session.setup_postgis`` adds generated
``geography(Point,4326)`` columns plus GiST indexes on top of these columns.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (JSON, BigInteger, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String,
                        Text, UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

JsonType = JSON().with_variant(JSONB(), "postgresql")
BigInt = BigInteger().with_variant(Integer(), "sqlite")  # SQLite needs INTEGER PK for autoincrement


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInt, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="analyst")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (CheckConstraint("role in ('admin','analyst','viewer')", name="ck_users_role"),)


class Dataset(Base):
    __tablename__ = "datasets"
    id: Mapped[int] = mapped_column(BigInt, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    provenance: Mapped[str] = mapped_column(String(32), nullable=False)   # measured | simulated | imported_third_party
    source: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_report: Mapped[Optional[dict]] = mapped_column(JsonType)
    uploaded_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    stations = relationship("BaseStation", cascade="all, delete-orphan", passive_deletes=True)
    __table_args__ = (CheckConstraint("provenance in ('measured','simulated','imported_third_party')",
                                      name="ck_datasets_provenance"),)


class BaseStation(Base):
    __tablename__ = "base_stations"
    id: Mapped[int] = mapped_column(BigInt, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    external_cell_id: Mapped[Optional[str]] = mapped_column(String(100))
    technology: Mapped[str] = mapped_column(String(8), nullable=False)
    band: Mapped[Optional[str]] = mapped_column(String(16))
    frequency_mhz: Mapped[float] = mapped_column(Float, nullable=False)
    bandwidth_mhz: Mapped[Optional[float]] = mapped_column(Float)
    scs_khz: Mapped[Optional[int]] = mapped_column(Integer)
    tx_power_dbm: Mapped[Optional[float]] = mapped_column(Float)
    antenna_height_m: Mapped[Optional[float]] = mapped_column(Float)
    antenna_gain_dbi: Mapped[Optional[float]] = mapped_column(Float)
    environment_type: Mapped[Optional[str]] = mapped_column(String(16))
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (
        CheckConstraint("latitude between -90 and 90 and longitude between -180 and 180", name="ck_bs_coords"),
        UniqueConstraint("dataset_id", "external_cell_id", name="uq_bs_dataset_cell"),
        Index("idx_base_stations_dataset", "dataset_id"), Index("idx_base_stations_latlon", "latitude", "longitude"))


class Measurement(Base):
    __tablename__ = "measurements"
    id: Mapped[int] = mapped_column(BigInt, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    cell_id: Mapped[Optional[str]] = mapped_column(String(100))
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    bs_latitude: Mapped[Optional[float]] = mapped_column(Float)
    bs_longitude: Mapped[Optional[float]] = mapped_column(Float)
    distance_km: Mapped[Optional[float]] = mapped_column(Float)
    spatial_cell_id: Mapped[str] = mapped_column(String(40), nullable=False)
    measured_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    technology: Mapped[Optional[str]] = mapped_column(String(8))
    band: Mapped[Optional[str]] = mapped_column(String(16))
    frequency_mhz: Mapped[Optional[float]] = mapped_column(Float)
    tx_power_dbm: Mapped[Optional[float]] = mapped_column(Float)
    antenna_height_m: Mapped[Optional[float]] = mapped_column(Float)
    antenna_gain_dbi: Mapped[Optional[float]] = mapped_column(Float)
    base_station_height: Mapped[Optional[float]] = mapped_column(Float)
    building_density: Mapped[Optional[float]] = mapped_column(Float)
    indoor_outdoor: Mapped[Optional[str]] = mapped_column(String(8))
    environment_type: Mapped[Optional[str]] = mapped_column(String(16))
    terrain_category: Mapped[Optional[str]] = mapped_column(String(16))
    obstruction_loss_db: Mapped[Optional[float]] = mapped_column(Float)
    rsrp_dbm: Mapped[Optional[float]] = mapped_column(Float)
    rsrq_db: Mapped[Optional[float]] = mapped_column(Float)
    sinr_db: Mapped[Optional[float]] = mapped_column(Float)
    rssi_dbm: Mapped[Optional[float]] = mapped_column(Float)
    baseline_rsrp_dbm: Mapped[Optional[float]] = mapped_column(Float)
    propagation_model: Mapped[Optional[str]] = mapped_column(String(32))
    __table_args__ = (
        CheckConstraint("latitude between -90 and 90 and longitude between -180 and 180", name="ck_meas_coords"),
        CheckConstraint("rsrp_dbm is null or rsrp_dbm between -140 and -44", name="ck_meas_rsrp"),
        Index("idx_measurements_dataset", "dataset_id"), Index("idx_measurements_spatial_cell", "spatial_cell_id"),
        Index("idx_measurements_latlon", "latitude", "longitude"))


class ModelVersion(Base):
    __tablename__ = "model_versions"
    id: Mapped[int] = mapped_column(BigInt, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(40), nullable=False)
    version: Mapped[str] = mapped_column(String(16), nullable=False)   # registry folder, e.g. v0001
    target: Mapped[str] = mapped_column(String(32), nullable=False, default="rsrp_dbm")
    trained_on_dataset_id: Mapped[Optional[int]] = mapped_column(ForeignKey("datasets.id", ondelete="SET NULL"))
    trained_on_provenance: Mapped[str] = mapped_column(String(64), nullable=False)
    hyperparameters: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    metrics: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)   # written only by the pipeline
    validation_scheme: Mapped[str] = mapped_column(Text, nullable=False)
    random_seed: Mapped[Optional[int]] = mapped_column(Integer)
    artifact_path: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("name", "version", name="uq_model_name_version"),)


class PredictionHistory(Base):
    __tablename__ = "prediction_history"
    id: Mapped[int] = mapped_column(BigInt, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    model_version_id: Mapped[Optional[int]] = mapped_column(ForeignKey("model_versions.id", ondelete="SET NULL"))
    request: Mapped[dict] = mapped_column(JsonType, nullable=False)
    user_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    user_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    bs_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    bs_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_rsrp_dbm: Mapped[float] = mapped_column(Float, nullable=False)
    path_loss_db: Mapped[Optional[float]] = mapped_column(Float)
    propagation_model: Mapped[Optional[str]] = mapped_column(String(32))
    primary_method: Mapped[str] = mapped_column(String(16), nullable=False)
    result: Mapped[dict] = mapped_column(JsonType, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (Index("idx_prediction_history_user", "user_id", "created_at"),)


class CoverageAnalysis(Base):
    __tablename__ = "coverage_analysis"
    id: Mapped[int] = mapped_column(BigInt, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    model_version_id: Mapped[Optional[int]] = mapped_column(ForeignKey("model_versions.id", ondelete="SET NULL"))
    dataset_id: Mapped[Optional[int]] = mapped_column(ForeignKey("datasets.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="coverage")
    method: Mapped[str] = mapped_column(String(16), nullable=False, default="physics")
    parameters: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    weak_threshold_dbm: Mapped[float] = mapped_column(Float, nullable=False, default=-100.0)
    grid_resolution_m: Mapped[Optional[float]] = mapped_column(Float)
    summary: Mapped[dict] = mapped_column(JsonType, nullable=False, default=dict)
    grid: Mapped[Optional[dict]] = mapped_column(JsonType)
    weak_area_geojson: Mapped[Optional[dict]] = mapped_column(JsonType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    __table_args__ = (Index("idx_coverage_dataset", "dataset_id"),)
