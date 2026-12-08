"""Pydantic request models (responses are plain JSON documents documented in the README)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

Tech = Literal["LTE", "NR"]
Env = Literal["rural", "suburban", "urban", "dense_urban"]
Terrain = Literal["flat", "rolling", "hilly"]
BuildingType = Literal["low_loss", "high_loss"]
Provenance = Literal["measured", "simulated", "imported_third_party"]
Lat = Field(ge=-90, le=90, description="WGS84 latitude, degrees")
Lon = Field(ge=-180, le=180, description="WGS84 longitude, degrees")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SignalRequest(Strict):
    user_latitude: Optional[float] = Field(None, ge=-90, le=90, description="WGS84 latitude, degrees (auto-resolved if omitted)")
    user_longitude: Optional[float] = Field(None, ge=-180, le=180, description="WGS84 longitude, degrees (auto-resolved if omitted)")
    user_altitude_m: Optional[float] = Field(None, ge=-500, le=9000)
    bs_latitude: Optional[float] = Field(None, ge=-90, le=90, description="Base station latitude (auto-resolved if omitted)")
    bs_longitude: Optional[float] = Field(None, ge=-180, le=180, description="Base station longitude (auto-resolved if omitted)")
    band: Optional[str] = Field(None, description="Band id such as B3, B5, B40, n28, n78 (overrides technology/frequency)")
    technology: Tech = "LTE"
    frequency_mhz: Optional[float] = Field(None, ge=150, le=7125)
    bandwidth_mhz: Optional[float] = Field(None, gt=0, le=100)
    scs_khz: Literal[15, 30] = 15
    tx_power_dbm: float = Field(46.0, ge=0, le=60)
    antenna_height_m: float = Field(30.0, gt=0, le=200)
    antenna_gain_dbi: float = Field(17.0, ge=-5, le=30)
    ue_height_m: float = Field(1.5, gt=0, le=22.5)
    environment_type: Env = "urban"
    cell_type: Literal["macro", "micro"] = "macro"
    building_density: float = Field(0.5, ge=0, le=1)
    indoor: bool = False
    building_type: BuildingType = "low_loss"
    indoor_depth_m: float = Field(5.0, ge=0, le=25)
    terrain_category: Terrain = "flat"
    obstruction_loss_db: float = Field(0.0, ge=0, le=60)
    base_station_elevation_m: Optional[float] = Field(None, ge=-500, le=9000)
    los: Optional[bool] = None
    method: Literal["auto", "physics", "ml"] = "auto"

    @model_validator(mode="after")
    def _need_frequency(self):
        if self.bs_latitude is not None and self.bs_longitude is not None:
            if not self.band and self.frequency_mhz is None:
                raise ValueError("provide either 'band' or 'frequency_mhz'")
        return self


class StationIn(Strict):
    station_id: str = Field(min_length=1, max_length=100)
    latitude: float = Lat
    longitude: float = Lon
    technology: Tech = "LTE"
    frequency_mhz: float = Field(ge=150, le=7125)
    tx_power_dbm: float = Field(ge=0, le=60)
    antenna_height_m: float = Field(gt=0, le=200)
    antenna_gain_dbi: float = Field(17.0, ge=-5, le=30)
    bandwidth_mhz: float = Field(10.0, gt=0, le=100)
    scs_khz: Literal[15, 30] = 15
    environment: Env = "urban"
    cell_type: Literal["macro", "micro"] = "macro"


class AreaIn(Strict):
    min_latitude: float = Field(ge=-90, le=90)
    min_longitude: float = Field(ge=-180, le=180)
    max_latitude: float = Field(ge=-90, le=90)
    max_longitude: float = Field(ge=-180, le=180)

    @model_validator(mode="after")
    def _ordered(self):
        if self.max_latitude <= self.min_latitude or self.max_longitude <= self.min_longitude:
            raise ValueError("area max must be greater than min for latitude and longitude")
        return self


class ContextIn(Strict):
    ue_height_m: float = Field(1.5, ge=1.0, le=22.5)
    indoor: bool = False
    building_type: BuildingType = "low_loss"
    indoor_depth_m: float = Field(5.0, ge=0, le=25)
    obstruction_loss_db: float = Field(0.0, ge=0, le=60)
    building_density: float = Field(0.5, ge=0, le=1)
    terrain_category: Terrain = "flat"


class StationSelection(Strict):
    dataset_id: Optional[int] = Field(None, ge=1, description="use the base stations stored for this dataset")
    stations: Optional[list[StationIn]] = Field(None, max_length=60)
    technology: Optional[Tech] = None
    band: Optional[str] = None
    area: Optional[AreaIn] = None
    margin_km: float = Field(3.0, ge=0.5, le=20)
    resolution_m: float = Field(300.0, ge=50, le=5000)
    weak_threshold_dbm: float = Field(-100.0, ge=-140, le=-60)
    context: ContextIn = ContextIn()

    @model_validator(mode="after")
    def _source(self):
        if (self.dataset_id is None) == (not self.stations):
            raise ValueError("provide exactly one of 'dataset_id' or a non-empty 'stations' list")
        return self


class CoverageRequest(StationSelection):
    method: Literal["physics", "ml"] = "physics"
    compare_technologies: bool = False


class AnalyzeRequest(StationSelection):
    bands: Optional[list[str]] = Field(None, max_length=8)
    antenna_heights_m: Optional[list[float]] = Field(None, max_length=8)
    tx_powers_dbm: Optional[list[float]] = Field(None, max_length=8)


class NewSiteIn(Strict):
    technology: Tech = "LTE"
    frequency_mhz: float = Field(1800.0, ge=150, le=7125)
    tx_power_dbm: float = Field(46.0, ge=0, le=60)
    antenna_height_m: float = Field(35.0, gt=0, le=200)
    antenna_gain_dbi: float = Field(17.0, ge=-5, le=30)
    bandwidth_mhz: float = Field(20.0, gt=0, le=100)
    scs_khz: Literal[15, 30] = 15
    environment: Env = "urban"


class RecommendRequest(StationSelection):
    k: int = Field(3, ge=1, le=10)
    new_site: NewSiteIn = NewSiteIn()


class SyntheticRequest(Strict):
    name: str = Field(min_length=1, max_length=200)
    n_sites: int = Field(8, ge=1, le=60)
    n_points: int = Field(4000, ge=100, le=60000)
    center_latitude: float = Field(28.6139, ge=-90, le=90)
    center_longitude: float = Field(77.2090, ge=-180, le=180)
    region_radius_km: float = Field(8.0, ge=2, le=30)
    bands: list[str] = Field(["B3", "B5", "B40", "n78"], min_length=1, max_length=5)
    seed: int = Field(42, ge=0, le=2**31 - 1)
    missing_rate: float = Field(0.0, ge=0, lt=0.5)


class TrainRequest(Strict):
    dataset_id: int = Field(ge=1)
    algorithms: list[str] = Field(["linear_regression", "random_forest", "gradient_boosting", "xgboost"], min_length=1)
    seed: int = Field(42, ge=0, le=2**31 - 1)
    n_iter: int = Field(6, ge=1, le=30)
    n_splits: int = Field(5, ge=3, le=10)
    include_coordinates: bool = True


class LocationResolveRequest(Strict):
    latitude: Optional[float] = Field(None, ge=-90, le=90, description="WGS84 latitude, degrees (auto-detected if omitted)")
    longitude: Optional[float] = Field(None, ge=-180, le=180, description="WGS84 longitude, degrees (auto-detected if omitted)")
    altitude_m: Optional[float] = Field(None, ge=-500, le=9000, description="Altitude in meters (auto-resolved if omitted)")
    dataset_id: Optional[int] = Field(None, ge=1, description="Optional dataset ID to search for base stations")
    technology: Optional[Tech] = None
    band: Optional[str] = None
    indoor: bool = False


class AutoSignalRequest(Strict):
    user_latitude: Optional[float] = Field(None, ge=-90, le=90, description="WGS84 latitude (auto-detected if omitted)")
    user_longitude: Optional[float] = Field(None, ge=-180, le=180, description="WGS84 longitude (auto-detected if omitted)")
    user_altitude_m: Optional[float] = Field(None, ge=-500, le=9000, description="User altitude in meters (auto-resolved if omitted)")
    dataset_id: Optional[int] = Field(None, ge=1, description="Optional dataset ID to pick nearest base station from")
    technology: Optional[Tech] = None
    band: Optional[str] = None
    indoor: bool = False
    method: Literal["auto", "physics", "ml"] = "auto"
