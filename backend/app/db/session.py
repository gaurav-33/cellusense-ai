"""Engine / session factory and PostgreSQL+PostGIS enrichment."""
from __future__ import annotations

import logging

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .models import Base

log = logging.getLogger("cellusense.db")

POSTGIS_STATEMENTS = [
    "CREATE EXTENSION IF NOT EXISTS postgis",
    # generated geography columns derived from latitude/longitude, plus spatial indexes
    "ALTER TABLE base_stations ADD COLUMN IF NOT EXISTS location geography(Point,4326) GENERATED ALWAYS AS "
    "(ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography) STORED",
    "ALTER TABLE measurements ADD COLUMN IF NOT EXISTS location geography(Point,4326) GENERATED ALWAYS AS "
    "(ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography) STORED",
    "ALTER TABLE prediction_history ADD COLUMN IF NOT EXISTS user_location geography(Point,4326) GENERATED ALWAYS AS "
    "(ST_SetSRID(ST_MakePoint(user_longitude, user_latitude), 4326)::geography) STORED",
    "ALTER TABLE prediction_history ADD COLUMN IF NOT EXISTS bs_location geography(Point,4326) GENERATED ALWAYS AS "
    "(ST_SetSRID(ST_MakePoint(bs_longitude, bs_latitude), 4326)::geography) STORED",
    "CREATE INDEX IF NOT EXISTS idx_base_stations_location ON base_stations USING GIST (location)",
    "CREATE INDEX IF NOT EXISTS idx_measurements_location ON measurements USING GIST (location)",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_model_versions_active_per_target ON model_versions (target) WHERE is_active",
]


def normalise_url(url: str) -> str:
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    return url


def make_engine(url: str) -> Engine:
    url = normalise_url(url)
    if url.startswith("sqlite"):
        kwargs = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url or url.rstrip("/") == "sqlite://":
            kwargs["poolclass"] = StaticPool
        return create_engine(url, **kwargs)
    return create_engine(url, pool_pre_ping=True)


def setup_postgis(engine: Engine) -> None:
    with engine.begin() as conn:
        for stmt in POSTGIS_STATEMENTS:
            try:
                with conn.begin_nested():
                    conn.execute(text(stmt))
            except Exception as exc:  # keep the app usable without the spatial columns
                log.warning("PostGIS setup step failed (%s): %s", stmt[:60], exc)


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    if engine.dialect.name == "postgresql":
        setup_postgis(engine)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
