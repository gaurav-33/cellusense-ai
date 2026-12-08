"""Automatic location, altitude, and nearest base-station parameter endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_settings
from app.api.schemas import LocationResolveRequest, Tech
from app.config import Settings
from app.services import location
from app.services.util import clean_json

router = APIRouter(prefix="/api/location", tags=["location"])


@router.get("/auto")
def auto_location_parameters(
    latitude: Optional[float] = Query(None, ge=-90, le=90),
    longitude: Optional[float] = Query(None, ge=-180, le=180),
    altitude_m: Optional[float] = Query(None, ge=-500, le=9000),
    dataset_id: Optional[int] = Query(None, ge=1),
    technology: Optional[Tech] = Query(None),
    band: Optional[str] = Query(None),
    indoor: bool = Query(False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Automatically resolve user coordinates, altitude, nearest base station, and all prediction parameters."""
    res = location.resolve_prediction_parameters(
        db,
        user_latitude=latitude,
        user_longitude=longitude,
        user_altitude_m=altitude_m,
        dataset_id=dataset_id,
        technology=technology,
        band=band,
        indoor=indoor,
        enable_external=settings.enable_external_lookup,
    )
    return clean_json(res)


@router.post("/resolve")
def resolve_location_parameters(
    body: LocationResolveRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Resolve user coordinates, altitude, nearest base station, and all prediction parameters from a JSON body."""
    res = location.resolve_prediction_parameters(
        db,
        user_latitude=body.latitude,
        user_longitude=body.longitude,
        user_altitude_m=body.altitude_m,
        dataset_id=body.dataset_id,
        technology=body.technology,
        band=body.band,
        indoor=body.indoor,
        enable_external=settings.enable_external_lookup,
    )
    return clean_json(res)


@router.get("/base-stations/nearest")
def nearest_base_stations(
    latitude: Optional[float] = Query(None, ge=-90, le=90),
    longitude: Optional[float] = Query(None, ge=-180, le=180),
    dataset_id: Optional[int] = Query(None, ge=1),
    technology: Optional[Tech] = Query(None),
    band: Optional[str] = Query(None),
    limit: int = Query(5, ge=1, le=20),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Return the nearest stored base stations (or an estimated default if no datasets are loaded yet)."""
    if latitude is None or longitude is None:
        detected = location.detect_user_location(enable_external=settings.enable_external_lookup)
        u_lat = detected["latitude"] if latitude is None else latitude
        u_lon = detected["longitude"] if longitude is None else longitude
        loc_source = detected["source"]
    else:
        u_lat, u_lon, loc_source = latitude, longitude, "user_provided"

    stations = location.find_nearest_base_stations(
        db, u_lat, u_lon, dataset_id=dataset_id, technology=technology, band=band,
        limit=limit, enable_external=settings.enable_external_lookup,
    )
    return clean_json({
        "user_location": {"latitude": u_lat, "longitude": u_lon, "source": loc_source},
        "count": len(stations),
        "base_stations": stations,
    })


@router.get("/search")
def search_location(
    q: str = Query(..., min_length=1, max_length=200),
    limit: int = Query(5, ge=1, le=10),
    settings: Settings = Depends(get_settings),
):
    """Search for a location by place name, address, or 'lat, lon' coordinates."""
    results = location.search_locations(q, limit=limit, enable_external=settings.enable_external_lookup)
    return clean_json({"query": q, "results": results})
