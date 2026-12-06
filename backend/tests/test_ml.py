import numpy as np
import pandas as pd
import pytest

from app.datasets.synthetic import SyntheticConfig, generate_synthetic_dataset
from app.ml import registry
from app.ml.features import ALL_FEATURES, build_feature_frame, training_mask
from app.ml.training import ALGORITHMS, TrainingConfig, train_and_compare

CFG = SyntheticConfig(n_sites=5, n_points=1200, seed=11, region_radius_km=6.0, min_site_spacing_km=1.2,
                      missing_rate=0.05)
FAST = TrainingConfig(seed=7, n_iter=2, n_splits=3, n_jobs=1, shap_sample=60)


@pytest.fixture(scope="module")
def data():
    return generate_synthetic_dataset(CFG)[1]


@pytest.fixture(scope="module")
def outcome(data):
    return train_and_compare(data, FAST)


def test_feature_frame_has_all_features_and_unknown_category(data):
    X = build_feature_frame(data)
    assert list(X.columns) == ALL_FEATURES
    assert X["terrain_category"].isna().sum() == 0 and "unknown" in set(X["terrain_category"])
    assert np.allclose(X["log10_distance_km"], np.log10(X["distance_km"]))


def test_training_mask_flags_bad_rows(data):
    d = data.copy()
    d.loc[d.index[:5], "distance_km"] = np.nan
    mask, reasons = training_mask(d, "rsrp_dbm")
    assert mask.sum() == len(d) - 5 and reasons["missing/invalid distance_km"] == 5


def test_all_four_algorithms_trained_and_selection_uses_cv(outcome):
    r = outcome.report
    assert set(r["models"]) == set(ALGORITHMS)
    best_cv = min(m["cv"]["rmse"] for m in r["models"].values())
    assert r["models"][r["selected_model"]]["cv"]["rmse"] == pytest.approx(best_cv)
    assert "validation" in r["selection_criterion"]


def test_geographic_split_has_no_group_overlap(data):
    out = train_and_compare(data, FAST)
    assert out.report["n_train_groups"] + out.report["n_test_groups"] == out.report["n_groups"]


def test_metrics_are_computed_not_fabricated(outcome, data):
    best = outcome.pipelines[outcome.selected]
    X = build_feature_frame(data)[outcome.numeric + outcome.categorical]
    pred = best.predict(X)
    rmse_all = float(np.sqrt(np.mean((data["rsrp_dbm"].to_numpy() - pred) ** 2)))
    r = outcome.report["models"][outcome.selected]
    assert 0 < r["test"]["rmse"] < 25 and r["test"]["r2"] > 0.5
    assert rmse_all < r["test"]["rmse"] * 3  # sanity: consistent order of magnitude
    # linear regression on log-distance should already explain a lot, but trees should not be worse by far
    assert all(m["test"]["mae"] > 0 for m in outcome.report["models"].values())


def test_report_contains_required_analytics(outcome):
    r = outcome.report
    assert len(r["error_distribution"]["counts"]) == 30
    assert len(r["actual_vs_predicted"]) > 50 and r["feature_importance"][0]["importance_rmse_increase_db"] >= 0
    assert r["physics_baseline"]["rmse"] > 0 and "reference only" in r["physics_baseline"]["description"]
    assert r["uncertainty"]["half_width_db"] > 0 and 0.5 < r["uncertainty"]["empirical_test_coverage"] <= 1.0
    assert "simulat" in r["interpretation"].lower() and r["provenance_counts"] == {"simulated": 1200}
    if r["shap"]["available"]:
        assert "distance_km" in r["shap"]["mean_abs_shap"] or "log10_distance_km" in r["shap"]["mean_abs_shap"]


def test_distance_features_dominate_importance(outcome):
    top = [d["feature"] for d in outcome.report["feature_importance"][:3]]
    assert any(t.startswith("distance_km") for t in top)  # distance + its log are permuted together


def test_reproducible_with_same_seed(data):
    a = train_and_compare(data, FAST).report
    b = train_and_compare(data, FAST).report
    for algo in ALGORITHMS:
        assert a["models"][algo]["test"] == b["models"][algo]["test"]
        assert a["models"][algo]["best_params"] == b["models"][algo]["best_params"]
    assert a["selected_model"] == b["selected_model"] and a["dataset_fingerprint"] == b["dataset_fingerprint"]


def test_rejects_too_little_data_and_bad_config(data):
    with pytest.raises(ValueError, match="usable rows"):
        train_and_compare(data.head(20), FAST)
    with pytest.raises(ValueError, match="algorithms"):
        train_and_compare(data, TrainingConfig(algorithms=("svm",)))
    with pytest.raises(ValueError, match="target"):
        train_and_compare(data.drop(columns=["rsrp_dbm"]), FAST)


def test_registry_roundtrip_prediction_and_explanation(outcome, data, tmp_path):
    version, vdir = registry.save_outcome(outcome, tmp_path)
    assert version == "v0001" and (vdir / "metrics.json").exists()
    assert registry.active_version(tmp_path) == "v0001"
    assert registry.save_outcome(outcome, tmp_path)[0] == "v0002"
    bundle = registry.load_bundle(tmp_path, "v0001")
    row = data.iloc[[0]]
    pred = registry.predict_frame(bundle, row)
    assert pred["lower_dbm"][0] < pred["rsrp_dbm"][0] < pred["upper_dbm"][0]
    exp = registry.explain_row(bundle, row, top_k=5)
    assert len(exp["contributions"]) == 5 and exp["prediction_dbm"] == pytest.approx(pred["rsrp_dbm"][0])
    with pytest.raises(registry.ModelNotFoundError):
        registry.load_report(tmp_path, "v0099")
    with pytest.raises(registry.ModelNotFoundError):
        registry.load_report(tmp_path / "empty")


def test_unseen_category_and_missing_values_do_not_crash(outcome, data):
    best = outcome.pipelines[outcome.selected]
    row = data.iloc[[0]].copy()
    row["environment_type"] = "martian"
    row["building_density"] = np.nan
    X = build_feature_frame(row)[outcome.numeric + outcome.categorical]
    assert np.isfinite(best.predict(X)[0])
