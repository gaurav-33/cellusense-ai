"""Canonical measurement schema, aliases and physical plausibility ranges."""
from __future__ import annotations

PROVENANCE_VALUES = ("measured", "simulated", "imported_third_party")

REQUIRED_COLUMNS = ("latitude", "longitude", "rsrp_dbm")

# Canonical columns (in output order). Everything except REQUIRED_COLUMNS is optional.
MEASUREMENT_COLUMNS = (
    "cell_id", "latitude", "longitude", "bs_latitude", "bs_longitude", "distance_km",
    "technology", "band", "frequency_mhz", "tx_power_dbm", "antenna_height_m", "antenna_gain_dbi",
    "base_station_height", "building_density", "indoor_outdoor", "environment_type", "terrain_category",
    "obstruction_loss_db", "rsrp_dbm", "rsrq_db", "sinr_db", "rssi_dbm", "timestamp",
    "baseline_rsrp_dbm", "propagation_model", "provenance", "source", "spatial_cell_id",
)

NUMERIC_COLUMNS = (
    "latitude", "longitude", "bs_latitude", "bs_longitude", "distance_km", "frequency_mhz", "tx_power_dbm",
    "antenna_height_m", "antenna_gain_dbi", "base_station_height", "building_density",
    "obstruction_loss_db", "rsrp_dbm", "rsrq_db", "sinr_db", "rssi_dbm", "baseline_rsrp_dbm",
)

COLUMN_ALIASES = {
    "lat": "latitude", "latitude_deg": "latitude", "lon": "longitude", "lng": "longitude", "long": "longitude",
    "longitude_deg": "longitude", "rsrp": "rsrp_dbm", "rsrq": "rsrq_db", "sinr": "sinr_db", "snr": "sinr_db",
    "rssi": "rssi_dbm", "freq_mhz": "frequency_mhz", "frequency": "frequency_mhz", "freq": "frequency_mhz",
    "tech": "technology", "radio": "technology", "rat": "technology", "network_type": "technology",
    "cellid": "cell_id", "cell": "cell_id", "ci": "cell_id", "pci": "cell_id", "time": "timestamp",
    "datetime": "timestamp", "date_time": "timestamp", "bs_lat": "bs_latitude", "bs_lon": "bs_longitude",
    "tower_lat": "bs_latitude", "tower_lon": "bs_longitude", "tower_latitude": "bs_latitude",
    "tower_longitude": "bs_longitude", "indoor": "indoor_outdoor", "environment": "environment_type",
    "terrain": "terrain_category", "tx_power": "tx_power_dbm", "bs_height_m": "antenna_height_m",
}

# Plausible reporting ranges (3GPP TS 36.133 / 38.133 style) and the project's supported band range.
VALUE_RANGES = {
    "rsrp_dbm": (-140.0, -44.0),
    "rsrq_db": (-34.0, 2.5),
    "sinr_db": (-23.0, 40.0),
    "rssi_dbm": (-120.0, -25.0),
    "frequency_mhz": (150.0, 7125.0),
    "building_density": (0.0, 1.0),
    "obstruction_loss_db": (0.0, 60.0),
    "tx_power_dbm": (0.0, 60.0),
    "antenna_height_m": (1.0, 200.0),
    "antenna_gain_dbi": (-5.0, 30.0),
}

TECHNOLOGY_ALIASES = {
    "lte": "LTE", "4g": "LTE", "4g lte": "LTE", "e-utra": "LTE", "eutra": "LTE",
    "nr": "NR", "5g": "NR", "5g nr": "NR", "5gnr": "NR", "nr5g": "NR", "5g-nr": "NR",
}

ENVIRONMENT_TYPES = ("rural", "suburban", "urban", "dense_urban")
TERRAIN_CATEGORIES = ("flat", "rolling", "hilly")
INDOOR_OUTDOOR = ("indoor", "outdoor")

# Generic 3GPP bands used by the synthetic generator (not tied to any operator).
BAND_CATALOG = {
    "B5": dict(technology="LTE", frequency_mhz=850.0, bandwidth_mhz=10.0, scs_khz=15),
    "B3": dict(technology="LTE", frequency_mhz=1800.0, bandwidth_mhz=20.0, scs_khz=15),
    "B40": dict(technology="LTE", frequency_mhz=2300.0, bandwidth_mhz=20.0, scs_khz=15),
    "n28": dict(technology="NR", frequency_mhz=700.0, bandwidth_mhz=20.0, scs_khz=15),
    "n78": dict(technology="NR", frequency_mhz=3500.0, bandwidth_mhz=100.0, scs_khz=30),
}
