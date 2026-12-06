import numpy as np
import pytest

from app.geo.coverage import (AreaSpec, CoverageContext, MAX_CELLS, build_grid, compare_technologies, compute_coverage,
                              distance_to_stations, station_comparison, summarize, weak_area_geojson, compact_grid)
from app.geo.mapping import coverage_folium_html
from app.geo.spatial import bbox_from_center
from app.optimization.analysis import analyze_network, find_gaps
from app.optimization.recommend import NewSiteSpec, recommend_sites
from app.propagation.vectorized import StationSpec

LAT, LON = 28.6, 77.2
AREA = AreaSpec(*bbox_from_center(LAT, LON, 6.0), resolution_m=400.0)
LTE = StationSpec("A-1800", LAT, LON, "LTE", 1800.0, 46.0, 40.0, 17.0, 20.0, 15, "urban")
NR = StationSpec("A-3500", LAT, LON, "NR", 3500.0, 44.0, 25.0, 17.0, 100.0, 30, "urban")


def test_coverage_basic_summary_and_monotonicity():
    res = compute_coverage([LTE], AREA)
    s = summarize(res)
    assert s["n_evaluated_cells"] + s["n_cells_outside_model_validity"] == s["n_cells"]
    assert s["pct_strong"] + s["pct_moderate"] + s["pct_weak"] == pytest.approx(100.0)
    # RSRP falls with distance from the single tower
    d = np.hypot(res.lat - LAT, res.lon - LON)
    ok = res.valid
    near, far = res.rsrp_dbm[ok & (d < np.percentile(d[ok], 20))].mean(), res.rsrp_dbm[ok & (d > np.percentile(d[ok], 80))].mean()
    assert near > far + 10


def test_more_stations_never_reduce_best_server_rsrp():
    one = compute_coverage([LTE], AREA)
    lat2, lon2 = LAT + 0.03, LON + 0.03
    two = compute_coverage([LTE, StationSpec("B", lat2, lon2, "LTE", 1800.0, 46.0, 40.0, 17.0, 20.0, 15, "urban")], AREA)
    both = one.valid & two.valid
    assert np.all(two.rsrp_dbm[both] >= one.rsrp_dbm[both] - 1e-9)


def test_cells_outside_validity_are_nan_not_weak():
    res = compute_coverage([NR], AreaSpec(*bbox_from_center(LAT, LON, 8.0), resolution_m=500.0))  # NR valid only <= 5 km
    s = summarize(res)
    assert s["n_cells_outside_model_validity"] > 0
    assert np.isnan(res.rsrp_dbm[~res.valid]).all() and (res.serving_index[~res.valid] == -1).all()


def test_weak_area_geojson_and_area_matches_cells():
    res = compute_coverage([LTE], AREA, weak_threshold_dbm=-85.0)
    weak = weak_area_geojson(res)
    s = summarize(res)
    assert weak["geometry"]["type"] in ("Polygon", "MultiPolygon")
    assert weak["area_km2"] == pytest.approx(s["weak_area_km2"], rel=0.05)
    none = compute_coverage([LTE], AREA, weak_threshold_dbm=-200.0)
    assert weak_area_geojson(none)["geometry"] is None


def test_grid_limits_enforced():
    with pytest.raises(ValueError, match="max"):
        build_grid(AreaSpec(*bbox_from_center(LAT, LON, 30.0), resolution_m=100.0))
    with pytest.raises(ValueError):
        compute_coverage([], AREA)
    with pytest.raises(ValueError, match="method"):
        compute_coverage([LTE], AREA, method="magic")
    with pytest.raises(ValueError, match="trained model"):
        compute_coverage([LTE], AREA, method="ml")


def test_distance_to_towers_sorted_geodesic():
    far = StationSpec("far", LAT + 0.1, LON, "LTE", 1800.0, 46.0, 40.0)
    out = distance_to_stations(LAT, LON + 0.01, [far, LTE])
    assert out[0]["station_id"] == "A-1800" and out[0]["distance_m"] == pytest.approx(111_195 * 0.01 * np.cos(np.radians(LAT)), rel=0.01)


def test_compare_technologies_and_station_comparison():
    cmp = compare_technologies([LTE, NR], AREA)
    assert set(cmp["summaries"]) == {"LTE", "NR"} and cmp["difference"]["n_cells"] > 0
    assert cmp["summaries"]["NR"]["mean_rsrp_dbm"] < cmp["summaries"]["LTE"]["mean_rsrp_dbm"]  # 100 MHz spreads power thinner
    rows = station_comparison(compute_coverage([LTE, NR], AREA))
    assert {r["station_id"] for r in rows} == {"A-1800", "A-3500"}


def test_find_gaps_and_analysis_scenarios():
    small = StationSpec("S", LAT, LON, "LTE", 1800.0, 33.0, 30.0, 12.0, 20.0, 15, "urban")
    res = compute_coverage([small], AREA)
    gaps = find_gaps(res)
    assert gaps and gaps[0]["n_cells"] >= gaps[-1]["n_cells"]
    # representative gap location must itself be a weak cell (not the tower in the middle of a ring)
    assert gaps[0]["mean_rsrp_dbm"] < -100 and gaps[0]["nearest_station_m"] > 100
    out = analyze_network([small], AREA, bands=["B5", "B3", "n78"], antenna_heights_m=[30, 60],
                          tx_powers_dbm=[40, 46], weak_threshold_dbm=-100)
    assert len(out["band_comparison"]) == 3 and len(out["antenna_height_comparison"]) == 2
    assert "different propagation models" in out["band_comparison_note"]
    p = out["tx_power_comparison"]
    assert p[1]["mean_rsrp_dbm"] == pytest.approx(p[0]["mean_rsrp_dbm"] + 6.0, abs=1e-6)
    assert p[1]["weak_area_km2"] <= p[0]["weak_area_km2"] and out["assumptions"]
    h = out["antenna_height_comparison"]
    assert h[1]["mean_rsrp_dbm"] > h[0]["mean_rsrp_dbm"]
    with pytest.raises(ValueError, match="unknown band"):
        analyze_network([small], AREA, bands=["B99"])
    with pytest.raises(ValueError, match="at most"):
        analyze_network([small], AREA, tx_powers_dbm=list(range(20, 40)))


def test_recommendations_reduce_weak_area_and_respect_separation():
    small = StationSpec("S", LAT, LON, "LTE", 1800.0, 33.0, 30.0, 12.0, 20.0, 15, "urban")
    rec = recommend_sites([small], AREA, k=3, new_site=NewSiteSpec())
    assert rec["suggestions"], rec.get("message")
    assert rec["weak_area_after_km2"] < rec["weak_area_before_km2"] and rec["weak_area_reduction_pct"] > 0
    areas = [s["weak_area_after_km2"] for s in rec["suggestions"]]
    assert areas == sorted(areas, reverse=True)
    assert all(len(rec["assumptions"]) >= 4 for _ in [0])
    again = recommend_sites([small], AREA, k=3, new_site=NewSiteSpec())
    assert again["suggestions"] == rec["suggestions"]  # deterministic


def test_recommend_when_nothing_weak_and_bad_k():
    strong = StationSpec("S", LAT, LON, "LTE", 1800.0, 49.0, 60.0, 18.0, 5.0, 15, "urban")
    tiny = AreaSpec(*bbox_from_center(LAT, LON, 1.5), resolution_m=200.0)
    rec = recommend_sites([strong], tiny, weak_threshold_dbm=-120.0)
    assert rec["suggestions"] == [] and "No weak" in rec["message"]
    with pytest.raises(ValueError):
        recommend_sites([strong], tiny, k=0)


def test_folium_export_and_compact_grid():
    res = compute_coverage([LTE], AREA)
    html = coverage_folium_html(res)
    assert "leaflet" in html.lower() and "A-1800" in html
    g = compact_grid(res)
    assert len(g["lat"]) == len(g["rsrp_dbm"]) == res.lat.size


def test_oversized_grid_fails_fast_without_allocating():
    import time
    t = time.time()
    with pytest.raises(ValueError, match="cells"):
        build_grid(AreaSpec(20.0, 70.0, 30.0, 80.0, resolution_m=50.0))  # ~5e8 cells if it were built
    assert time.time() - t < 1.0
