import numpy as np
import pytest

from app.geo.spatial import bbox_from_center, geodesic_distance_m, grid_cell_ids, make_grid
from app.propagation import LinkScenario, compute_link
from app.propagation.exceptions import PropagationError
from app.propagation.geo import haversine_distance_array_m, haversine_distance_m
from app.propagation.vectorized import StationSpec, median_link

STATIONS = [
    StationSpec("lte1800", 28.6, 77.2, "LTE", 1800.0, 46.0, 40.0, 17.0, 20.0, 15, "urban"),
    StationSpec("lte850", 28.6, 77.2, "LTE", 850.0, 44.0, 45.0, 16.0, 10.0, 15, "suburban"),
    StationSpec("lte2300", 28.6, 77.2, "LTE", 2300.0, 46.0, 35.0, 17.0, 20.0, 15, "dense_urban"),
    StationSpec("nr3500", 28.6, 77.2, "NR", 3500.0, 44.0, 25.0, 17.0, 100.0, 30, "urban"),
    StationSpec("lte1800_rural", 28.6, 77.2, "LTE", 1800.0, 46.0, 40.0, 17.0, 20.0, 15, "rural"),
]


@pytest.mark.parametrize("station", STATIONS, ids=lambda s: s.station_id)
@pytest.mark.parametrize("indoor", [False, True])
def test_vectorised_matches_scalar_engine(station, indoor):
    rng = np.random.default_rng(3)
    ang, dist = rng.uniform(0, 2 * np.pi, 60), rng.uniform(20, 4800, 60)
    lat = station.lat + dist * np.cos(ang) / 111_195.0
    lon = station.lon + dist * np.sin(ang) / (111_195.0 * np.cos(np.radians(station.lat)))
    obstruction = rng.uniform(0, 10, 60)
    vec = median_link(station, lat, lon, indoor=indoor, obstruction_loss_db=obstruction)
    compared = 0
    for i in range(60):
        try:
            scalar = compute_link(LinkScenario(
                bs_lat=station.lat, bs_lon=station.lon, ue_lat=lat[i], ue_lon=lon[i],
                frequency_mhz=station.frequency_mhz, tx_power_dbm=station.tx_power_dbm,
                bs_height_m=station.antenna_height_m, bs_antenna_gain_dbi=station.antenna_gain_dbi,
                technology=station.technology, bandwidth_mhz=station.bandwidth_mhz, scs_khz=station.scs_khz,
                environment=station.environment, indoor=indoor, obstruction_loss_db=obstruction[i]))
        except PropagationError:
            assert np.isnan(vec.rsrp_dbm[i])
            continue
        compared += 1
        assert vec.rsrp_dbm[i] == pytest.approx(scalar.rsrp_dbm, abs=1e-6)
    assert compared > 30


def test_vectorised_marks_invalid_points_nan_and_counts_models():
    st = STATIONS[3]  # NR: valid only 10 m - 5 km
    lat = np.array([st.lat + 0.00001, st.lat + 0.01, st.lat + 0.2])
    res = median_link(st, lat, np.full(3, st.lon))
    assert np.isnan(res.rsrp_dbm[0]) and np.isnan(res.rsrp_dbm[2]) and not np.isnan(res.rsrp_dbm[1])
    assert res.model_counts()["outside model validity"] == 2


def test_station_spec_validation():
    with pytest.raises(Exception):
        StationSpec("x", 95.0, 0, "LTE", 1800, 46, 40)
    with pytest.raises(Exception):
        StationSpec("x", 0, 0, "NR", 28000, 46, 25)
    with pytest.raises(Exception):
        StationSpec("x", 0, 0, "LTE", 1800, 46, 40, bandwidth_mhz=7)


def test_grid_and_distances():
    lat, lon, shape, _ = make_grid(*bbox_from_center(28.6, 77.2, 2.0), 250.0)
    assert lat.size == shape[0] * shape[1] and shape[0] >= 15
    h = haversine_distance_array_m(28.6, 77.2, 28.7, 77.2)
    g = geodesic_distance_m(28.6, 77.2, 28.7, 77.2)
    assert float(h) == pytest.approx(float(g), rel=0.005)
    assert float(h) == pytest.approx(haversine_distance_m(28.6, 77.2, 28.7, 77.2))


def test_grid_cell_ids_group_nearby_points():
    ids = grid_cell_ids([28.6000, 28.6001, 28.7], [77.2, 77.2001, 77.2], 500.0)
    assert ids[0] == ids[1] and ids[0] != ids[2]
