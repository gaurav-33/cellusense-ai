from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_settings, optional_user
from app.api.errors import ApiError
from app.config import Settings
from app.db.models import CoverageAnalysis, PredictionHistory, User
from app.ml import registry
from app.services import reporting

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _file(data: bytes, media: str, name: str) -> Response:
    return Response(content=data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _prediction(db: Session, pid: int, user: Optional[User]) -> PredictionHistory:
    rec = db.get(PredictionHistory, pid)
    if rec is None or (rec.user_id is not None and (user is None or user.id != rec.user_id)):
        raise ApiError(404, "prediction_not_found", f"prediction {pid} not found")
    return rec


def _analysis(db: Session, aid: int, user: Optional[User]) -> CoverageAnalysis:
    rec = db.get(CoverageAnalysis, aid)
    if rec is None or rec.kind != "coverage" or (rec.user_id is not None and (user is None or user.id != rec.user_id)):
        raise ApiError(404, "analysis_not_found", f"coverage analysis {aid} not found")
    return rec


@router.get("/predictions/{prediction_id}.csv")
def prediction_csv(prediction_id: int, db: Session = Depends(get_db), user: Optional[User] = Depends(optional_user)):
    return _file(reporting.prediction_csv(_prediction(db, prediction_id, user)), "text/csv", f"prediction_{prediction_id}.csv")


@router.get("/predictions/{prediction_id}.pdf")
def prediction_pdf(prediction_id: int, db: Session = Depends(get_db), user: Optional[User] = Depends(optional_user)):
    return _file(reporting.prediction_pdf(_prediction(db, prediction_id, user)), "application/pdf",
                 f"prediction_{prediction_id}.pdf")


@router.get("/coverage/{analysis_id}.csv")
def coverage_csv(analysis_id: int, db: Session = Depends(get_db), user: Optional[User] = Depends(optional_user)):
    return _file(reporting.coverage_csv(_analysis(db, analysis_id, user)), "text/csv", f"coverage_{analysis_id}.csv")


@router.get("/coverage/{analysis_id}.pdf")
def coverage_pdf(analysis_id: int, db: Session = Depends(get_db), user: Optional[User] = Depends(optional_user)):
    return _file(reporting.coverage_pdf(_analysis(db, analysis_id, user)), "application/pdf", f"coverage_{analysis_id}.pdf")


@router.get("/coverage/{analysis_id}.html")
def coverage_html(analysis_id: int, db: Session = Depends(get_db), user: Optional[User] = Depends(optional_user)):
    """Stand-alone interactive Folium/Leaflet map of a stored coverage analysis."""
    return _file(reporting.coverage_html(_analysis(db, analysis_id, user)), "text/html", f"coverage_{analysis_id}.html")


@router.get("/model.pdf")
def model_pdf(version: Optional[str] = Query(None, pattern=r"^v\d{4}$"), settings: Settings = Depends(get_settings)):
    report = registry.load_report(settings.model_dir, version)
    return _file(reporting.model_pdf(report), "application/pdf", f"model_{report['version']}.pdf")
