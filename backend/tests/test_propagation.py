import math

import numpy as np
import pytest

from app.propagation import (
    InvalidInputError, LinkScenario, OutOfRangeError, PropagationModel, Scenario, classify_rsrp,
    compute_link, cost231_hata_path_loss_db, free_space_path_loss_db, haversine_distance_m,
    log_distance_path_loss_db, los_probability, o2i_penetration_loss, okumura_hata_path_loss_db,
    path_loss_38901, select_model, shadow_fading_db,
)
from app.propagation.link_budget import number_of_resource_blocks
from app.propagation.tr38901 import breakpoint_distance_m


# ---------- geodesy ----------
def test_haversine_one_degree_longitude_at_equator():
    assert haversine_distance_m(0, 0, 0, 1) == pytest.approx(111_195, rel=1e-3)


@pytest.mark.parametrize("lat,lon", [(91, 0), (0, 181), (float("nan"), 0)])
def test_invalid_coordinates_rejected(lat, lon):
    with pytest.raises(InvalidInputError):
        haversine_distance_m(lat, lon, 0, 0)


# ---------- FSPL / log-distance ----------
def test_fspl_reference_value():
    assert free_space_path_loss_db(1.0, 1000.0) == pytest.approx(92.45)


def test_fspl_doubling_distance_adds_6db():
    assert free_space_path_loss_db(2, 900) - free_space_path_loss_db(1, 900) == pytest.approx(6.0206, abs=1e-3)


def test_fspl_vectorised():
    out = free_space_path_loss_db(np.array([1.0, 2.0]), 1000.0)
    assert out.shape == (2,)


@pytest.mark.parametrize("d,f", [(0, 900), (-1, 900), (1, 0)])
def test_fspl_rejects_non_positive(d, f):
    with pytest.raises(InvalidInputError):
        free_space_path_loss_db(d, f)


def test_log_distance_n2_equals_fspl():
    d_m = 750.0
    assert log_distance_path_loss_db(d_m, 1800, exponent=2.0) == pytest.approx(
        free_space_path_loss_db(d_m / 1000, 1800), abs=1e-9)


def test_log_distance_slope_is_10n_per_decade():
    diff = log_distance_path_loss_db(1000, 900, exponent=3.5) - log_distance_path_loss_db(100, 900, exponent=3.5)
    assert diff == pytest.approx(35.0)


def test_log_distance_rejects_bad_inputs():
    with pytest.raises(InvalidInputError):
        log_distance_path_loss_db(0.5, 900)  # below d0
    with pytest.raises(InvalidInputError):
        log_distance_path_loss_db(100, 900, environment="moon")
    with pytest.raises(OutOfRangeError):
        log_distance_path_loss_db(100, 900, exponent=9)


# ---------- Hata / COST-231 ----------
def test_cost231_matches_hand_calculation():
    f, hb, hm, d = 1800.0, 50.0, 1.5, 2.0
    a = (1.1 * math.log10(f) - 0.7) * hm - (1.56 * math.log10(f) - 0.8)
    expected = (46.3 + 33.9 * math.log10(f) - 13.82 * math.log10(hb) - a
                + (44.9 - 6.55 * math.log10(hb)) * math.log10(d))
    assert cost231_hata_path_loss_db(d, f, hb, hm, "urban") == pytest.approx(expected)
    assert expected == pytest.approx(143.3, abs=0.1)


def test_cost231_metropolitan_adds_cm_and_large_city_correction():
    urban = cost231_hata_path_loss_db(2, 1800, 50, 1.5, "urban")
    metro = cost231_hata_path_loss_db(2, 1800, 50, 1.5, "metropolitan")
    assert metro != pytest.approx(urban)


@pytest.mark.parametrize("kwargs", [
    dict(distance_km=2, frequency_mhz=900, bs_height_m=50),    # frequency
    dict(distance_km=0.5, frequency_mhz=1800, bs_height_m=50),  # distance
    dict(distance_km=2, frequency_mhz=1800, bs_height_m=15),    # BS height
    dict(distance_km=2, frequency_mhz=1800, bs_height_m=50, ue_height_m=20),  # UE height
])
def test_cost231_out_of_range(kwargs):
    with pytest.raises(OutOfRangeError):
        cost231_hata_path_loss_db(**kwargs)


def test_cost231_rejects_rural():
    with pytest.raises(InvalidInputError):
        cost231_hata_path_loss_db(2, 1800, 50, 1.5, "rural")


def test_okumura_hata_hand_calculation_and_ordering():
    f, hb, hm, d = 900.0, 50.0, 1.5, 3.0
    a = (1.1 * math.log10(f) - 0.7) * hm - (1.56 * math.log10(f) - 0.8)
    urban = (69.55 + 26.16 * math.log10(f) - 13.82 * math.log10(hb) - a
             + (44.9 - 6.55 * math.log10(hb)) * math.log10(d))
    assert okumura_hata_path_loss_db(d, f, hb, hm, "urban") == pytest.approx(urban)
    suburban = okumura_hata_path_loss_db(d, f, hb, hm, "suburban")
    open_area = okumura_hata_path_loss_db(d, f, hb, hm, "open")
    assert open_area < suburban < urban


def test_okumura_hata_out_of_range():
    with pytest.raises(OutOfRangeError):
        okumura_hata_path_loss_db(2, 1800, 50)


# ---------- TR 38.901 ----------
def test_uma_los_reference_value():
    res = path_loss_38901(Scenario.UMA, 500.0, 3500.0, 25.0, 1.5, los=True)
    d3d = math.hypot(500.0, 23.5)
    assert 500 < breakpoint_distance_m(25, 1.5, 3.5)  # 500 m is inside the pre-breakpoint (PL1) region
    expected = 28.0 + 22 * math.log10(d3d) + 20 * math.log10(3.5)
    assert res.path_loss_db == pytest.approx(expected)
    assert res.shadow_sigma_db == 4.0 and res.warnings == ()


def test_uma_nlos_never_below_los_and_sigma():
    for d in (50, 200, 1000, 4000):
        los = path_loss_38901(Scenario.UMA, d, 3500, 25, 1.5, True)
        nlos = path_loss_38901(Scenario.UMA, d, 3500, 25, 1.5, False)
        assert nlos.path_loss_db >= los.path_loss_db
        assert nlos.shadow_sigma_db == 6.0


def test_uma_breakpoint_continuity():
    d_bp = breakpoint_distance_m(25, 1.5, 3.5)
    below = path_loss_38901(Scenario.UMA, d_bp - 0.01, 3500, 25, 1.5, True).path_loss_db
    above = path_loss_38901(Scenario.UMA, d_bp + 0.01, 3500, 25, 1.5, True).path_loss_db
    assert abs(above - below) < 0.5


def test_umi_los_and_nlos():
    los = path_loss_38901(Scenario.UMI, 200, 3500, 10, 1.5, True)
    nlos = path_loss_38901(Scenario.UMI, 200, 3500, 10, 1.5, False)
    assert nlos.path_loss_db > los.path_loss_db
    assert nlos.shadow_sigma_db == 7.82


def test_38901_vectorised_with_mixed_los():
    d = np.array([100.0, 200.0, 400.0])
    res = path_loss_38901(Scenario.UMA, d, 2600, 25, 1.5, los=np.array([True, False, True]))
    assert res.path_loss_db.shape == (3,)


def test_38901_warns_on_non_nominal_bs_height():
    res = path_loss_38901(Scenario.UMA, 300, 3500, 35, 1.5, True)
    assert any("h_BS" in w for w in res.warnings)


@pytest.mark.parametrize("kwargs", [
    dict(distance_2d_m=5, frequency_mhz=3500, bs_height_m=25),
    dict(distance_2d_m=6000, frequency_mhz=3500, bs_height_m=25),
    dict(distance_2d_m=500, frequency_mhz=300, bs_height_m=25),
    dict(distance_2d_m=500, frequency_mhz=3500, bs_height_m=25, ut_height_m=30),
])
def test_38901_out_of_range(kwargs):
    with pytest.raises(OutOfRangeError):
        path_loss_38901(Scenario.UMA, **kwargs)


def test_los_probability_behaviour():
    assert los_probability(Scenario.UMA, 10.0) == 1.0
    assert los_probability(Scenario.UMA, 500.0) < los_probability(Scenario.UMA, 50.0)
    assert 0.0 <= los_probability(Scenario.UMI, 300.0) <= 1.0


# ---------- losses ----------
def test_penetration_matches_hand_calculation():
    low = o2i_penetration_loss(2000, "low_loss", 5.0)
    high = o2i_penetration_loss(2000, "high_loss", 5.0)
    assert low.mean_db == pytest.approx(11.83 + 2.5, abs=0.1) and low.sigma_db == 4.4
    assert high.mean_db == pytest.approx(22.43 + 2.5, abs=0.1) and high.sigma_db == 6.5


def test_penetration_increases_with_frequency():
    assert o2i_penetration_loss(3500).mean_db > o2i_penetration_loss(800).mean_db


def test_penetration_invalid_type():
    with pytest.raises(InvalidInputError):
        o2i_penetration_loss(2000, "wooden")


def test_shadow_fading_reproducible_and_statistics():
    a = shadow_fading_db(6.0, 50_000, np.random.default_rng(7))
    b = shadow_fading_db(6.0, 50_000, np.random.default_rng(7))
    assert np.array_equal(a, b)
    assert abs(a.mean()) < 0.1 and a.std() == pytest.approx(6.0, rel=0.02)
    with pytest.raises(InvalidInputError):
        shadow_fading_db(-1.0)


# ---------- selector ----------
BASE = dict(distance_2d_m=2000.0, bs_height_m=40.0, ue_height_m=1.5, environment="urban", cell_type="macro")


def test_selector_lte_1800_uses_cost231():
    assert select_model(technology="LTE", frequency_mhz=1800, **BASE).model == PropagationModel.COST231_HATA


def test_selector_lte_900_uses_okumura():
    assert select_model(technology="LTE", frequency_mhz=900, **BASE).model == PropagationModel.OKUMURA_HATA


def test_selector_lte_2300_falls_to_38901_with_warning():
    sel = select_model(technology="LTE", frequency_mhz=2300, **BASE)
    assert sel.model == PropagationModel.TR38901_UMA and sel.warnings


def test_selector_nr_uses_38901_and_micro_uses_umi():
    assert select_model(technology="NR", frequency_mhz=3500, **BASE).model == PropagationModel.TR38901_UMA
    micro = {**BASE, "cell_type": "micro", "bs_height_m": 10.0}
    assert select_model(technology="NR", frequency_mhz=3500, **micro).model == PropagationModel.TR38901_UMI


def test_selector_rejects_mmwave_and_too_far():
    with pytest.raises(OutOfRangeError):
        select_model(technology="NR", frequency_mhz=28000, **BASE)
    with pytest.raises(OutOfRangeError):
        select_model(technology="NR", frequency_mhz=3500, **{**BASE, "distance_2d_m": 8000.0})


def test_selector_fallback_is_explicit():
    sel = select_model(technology="NR", frequency_mhz=3500, allow_fallback=True, **{**BASE, "distance_2d_m": 8000.0})
    assert sel.model == PropagationModel.LOG_DISTANCE and "FALLBACK" in sel.warnings[0]


# ---------- link budget ----------
def _scenario(**overrides):
    # UE ~2 km east of BS at the equator
    params = dict(bs_lat=0.0, bs_lon=0.0, ue_lat=0.0, ue_lon=2000 / 111_195.0, frequency_mhz=1800.0,
                  tx_power_dbm=46.0, bs_height_m=40.0, bs_antenna_gain_dbi=17.0, technology="LTE",
                  bandwidth_mhz=10.0, environment="urban")
    params.update(overrides)
    return LinkScenario(**params)


def test_link_budget_arithmetic_is_consistent():
    r = compute_link(_scenario())
    c = r.components
    assert c["n_resource_blocks"] == 50
    assert c["tx_power_per_re_dbm"] == pytest.approx(46 - 10 * math.log10(600))
    assert r.rsrp_dbm == pytest.approx(c["tx_power_per_re_dbm"] + 17.0 - r.path_loss_db)
    assert r.propagation_model == "COST-231 Hata" and r.quality == classify_rsrp(r.rsrp_dbm)


def test_link_budget_indoor_and_obstruction_reduce_rsrp():
    outdoor = compute_link(_scenario()).rsrp_dbm
    indoor = compute_link(_scenario(indoor=True)).rsrp_dbm
    blocked = compute_link(_scenario(obstruction_loss_db=10.0)).rsrp_dbm
    assert indoor < outdoor and blocked == pytest.approx(outdoor - 10.0)


def test_link_budget_rsrp_decreases_with_distance():
    near = compute_link(_scenario(ue_lon=1500 / 111_195.0)).rsrp_dbm
    far = compute_link(_scenario(ue_lon=4000 / 111_195.0)).rsrp_dbm
    assert far < near


def test_link_budget_higher_antenna_helps_lowers_loss():
    low = compute_link(_scenario(bs_height_m=30.0))
    high = compute_link(_scenario(bs_height_m=100.0))
    assert high.rsrp_dbm > low.rsrp_dbm


def test_link_budget_shadow_fading_reproducible():
    a = compute_link(_scenario(), shadow_fading=True, rng=np.random.default_rng(1)).rsrp_dbm
    b = compute_link(_scenario(), shadow_fading=True, rng=np.random.default_rng(1)).rsrp_dbm
    assert a == b and a != compute_link(_scenario()).rsrp_dbm


def test_link_budget_nr_uses_38901_and_reports_los():
    r = compute_link(_scenario(technology="NR", frequency_mhz=3500, bandwidth_mhz=100, scs_khz=30, bs_height_m=25.0))
    assert r.propagation_model == "TR 38.901 UMa"
    assert r.components["n_resource_blocks"] == 273
    assert isinstance(r.los, bool)


def test_link_budget_los_override_changes_result():
    kw = dict(technology="NR", frequency_mhz=3500, bandwidth_mhz=100, scs_khz=30, bs_height_m=25.0)
    assert compute_link(_scenario(los=False, **kw)).rsrp_dbm < compute_link(_scenario(los=True, **kw)).rsrp_dbm


def test_link_budget_error_handling():
    with pytest.raises(InvalidInputError):
        compute_link(_scenario(ue_lon=0.0))  # same location as the BS
    with pytest.raises(InvalidInputError):
        _scenario(ue_lat=95.0)
    with pytest.raises(OutOfRangeError):
        compute_link(_scenario(frequency_mhz=28000.0))
    with pytest.raises(InvalidInputError):
        compute_link(_scenario(bandwidth_mhz=7.0))
    with pytest.raises(OutOfRangeError):
        _scenario(tx_power_dbm=90.0)


def test_resource_block_tables():
    assert number_of_resource_blocks("LTE", 20) == 100
    assert number_of_resource_blocks("NR", 100, 30) == 273
    assert number_of_resource_blocks("NR", 20, 15) == 106


def test_rsrp_quality_bands():
    assert [classify_rsrp(x) for x in (-75, -85, -95, -105, -120)] == ["Excellent", "Good", "Fair", "Poor", "Very poor"]
