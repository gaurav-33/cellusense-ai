from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, optional_user
from app.api.errors import ApiError
from app.api.schemas import AnalyzeRequest, RecommendRequest
from app.db.models import CoverageAnalysis, User
from app.geo.coverage import build_grid
from app.optimization.analysis import analyze_network
from app.optimization.recommend import NewSiteSpec, recommend_sites
from app.services import selection
from app.services.util import clean_json

router = APIRouter(prefix="/api/network", tags=["network"])


def _station_info(stations):
    return [{"station_id": s.station_id, "latitude": s.lat, "longitude": s.lon, "technology": s.technology,
             "frequency_mhz": s.frequency_mhz} for s in stations]


@router.post("/analyze")
def analyze(body: AnalyzeRequest, db: Session = Depends(get_db), user: Optional[User] = Depends(optional_user)):
    stations, skipped = selection.resolve_stations(db, body)
    area, info = selection.resolve_area(body, stations)
    build_grid(area)  # validates grid size before heavy work
    result = analyze_network(stations, area, weak_threshold_dbm=body.weak_threshold_dbm,
                             ctx=selection.to_context(body.context), bands=body.bands,
                             antenna_heights_m=body.antenna_heights_m, tx_powers_dbm=body.tx_powers_dbm)
    result = clean_json({**result, "area": {**area.__dict__, **info}, "skipped_incomplete_stations": skipped,
                         "stations": _station_info(stations)})
    db.add(CoverageAnalysis(user_id=user.id if user else None, dataset_id=body.dataset_id, kind="analysis",
                            method="physics", parameters={"request": body.model_dump(exclude={"stations"})},
                            weak_threshold_dbm=body.weak_threshold_dbm, grid_resolution_m=area.resolution_m,
                            summary=result))
    db.commit()
    return result


@router.post("/recommend")
def recommend(body: RecommendRequest, db: Session = Depends(get_db), user: Optional[User] = Depends(optional_user)):
    stations, skipped = selection.resolve_stations(db, body)
    area, info = selection.resolve_area(body, stations)
    result = recommend_sites(stations, area, k=body.k, weak_threshold_dbm=body.weak_threshold_dbm,
                             new_site=NewSiteSpec(**body.new_site.model_dump()), ctx=selection.to_context(body.context))
    result = clean_json({**result, "area": {**area.__dict__, **info}, "skipped_incomplete_stations": skipped,
                         "stations": _station_info(stations)})
    db.add(CoverageAnalysis(user_id=user.id if user else None, dataset_id=body.dataset_id, kind="recommendation",
                            method="physics", parameters={"request": body.model_dump(exclude={"stations"})},
                            weak_threshold_dbm=body.weak_threshold_dbm, grid_resolution_m=area.resolution_m,
                            summary=result))
    db.commit()
    return result
