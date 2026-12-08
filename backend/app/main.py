"""CelluSense AI FastAPI application."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.errors import register_error_handlers
from app.api.routers import dashboard, datasets, demo, location, models, network, predict, reports
from app.config import Settings
from app.db.session import init_db, make_engine, make_session_factory
from app.ml import registry
from app.ml.explain import shap_available
from app.services.jobs import JobStore

VERSION = "1.0.0"
log = logging.getLogger("cellusense")

DESCRIPTION = """
AI-assisted cellular signal prediction and coverage analysis for **4G LTE** and **5G NR (FR1)**.

* Physics: FSPL, log-distance, Okumura/COST-231 Hata and 3GPP TR 38.901 with validity-range enforcement.
* ML: Linear / Random Forest / Gradient Boosting / XGBoost trained with geographic group validation.
* **Data honesty:** every dataset carries provenance. Simulated data is never presented as measured data.
"""


class _SPAStaticFiles(StaticFiles):
    """Static files that fall back to index.html so deep links (/help, /map...) survive a browser refresh."""

    async def get_response(self, path, scope):
        try:
            resp = await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            resp = None
        if resp is None or resp.status_code == 404:
            clean = path.replace("\\", "/").lstrip("/")
            if clean.startswith("api/") or "." in Path(clean).name:  # real API/asset misses stay 404
                raise HTTPException(status_code=404)
            return await super().get_response("index.html", scope)
        return resp


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = (settings or Settings.from_env()).ensure()
    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db(engine)
        yield
        engine.dispose()

    app = FastAPI(title="CelluSense AI API", version=VERSION, description=DESCRIPTION, lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.jobs = JobStore()
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"],
                       allow_credentials=False)
    register_error_handlers(app)
    for r in (datasets.router, models.router, predict.router, network.router, reports.router,
              dashboard.router, location.router, demo.router):
        app.include_router(r)

    @app.get("/api/health", tags=["system"])
    def health():
        db_ok = True
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:  # report, do not crash
            db_ok = False
        shap_ok, shap_reason = shap_available()
        return {"status": "ok" if db_ok else "degraded", "version": VERSION, "database": "ok" if db_ok else "unreachable",
                "database_engine": engine.dialect.name, "model_loaded": registry.active_version(settings.model_dir),
                "shap_available": shap_ok, "shap_note": shap_reason or None}

    dist = os.environ.get("CELLUSENSE_FRONTEND_DIST")
    if dist and Path(dist).is_dir():  # single-container deployment: serve the built SPA from the API
        app.mount("/", _SPAStaticFiles(directory=dist, html=True), name="frontend")
    return app

