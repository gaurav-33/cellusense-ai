"""Supervised RSRP regression: grouped validation, tuning, comparison, explainability.

Validation protocol (prevents spatial leakage):
  1. Measurements are grouped into 500 m grid squares (``spatial_cell_id``).
  2. A hold-out TEST set of whole groups is split off with GroupShuffleSplit and touched once.
  3. Hyper-parameters and model selection use GroupKFold CV on the remaining groups.
  4. The best model is the one with the lowest grouped-CV RMSE, never the best training score.
"""
from __future__ import annotations

import hashlib
import json
import math
import platform
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional

import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, RandomizedSearchCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBRegressor

from app.geo.spatial import grid_cell_ids
from .explain import compute_shap_summary, shap_available
from .features import build_feature_frame, feature_lists, training_mask

ALGORITHMS = ("linear_regression", "random_forest", "gradient_boosting", "xgboost")
ALGORITHM_LABELS = {"linear_regression": "Linear Regression", "random_forest": "Random Forest",
                    "gradient_boosting": "Gradient Boosting", "xgboost": "XGBoost"}
MIN_ROWS = 60


@dataclass(frozen=True)
class TrainingConfig:
    target: str = "rsrp_dbm"
    seed: int = 42
    test_size: float = 0.2
    n_splits: int = 5
    n_iter: int = 6
    include_coordinates: bool = True
    algorithms: tuple = ALGORITHMS
    n_jobs: int = -1
    shap_sample: int = 300
    conformal_alpha: float = 0.1


@dataclass
class TrainingOutcome:
    pipelines: dict      # algorithm -> fitted Pipeline (trained on the training groups)
    selected: str
    report: dict
    reference_row: dict
    numeric: list
    categorical: list
    conformal_quantile: float


def regression_metrics(y_true, y_pred) -> dict:
    y_true, y_pred = np.asarray(y_true, float), np.asarray(y_pred, float)
    return {"mae": float(mean_absolute_error(y_true, y_pred)),
            "rmse": float(math.sqrt(mean_squared_error(y_true, y_pred))),
            "r2": float(r2_score(y_true, y_pred)), "n": int(len(y_true))}


def make_preprocessor(numeric: list[str], categorical: list[str], scale: bool) -> ColumnTransformer:
    num_steps = [("imp", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True))]
    if scale:
        num_steps.append(("scale", StandardScaler()))
    return ColumnTransformer([
        ("num", Pipeline(num_steps), numeric),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categorical),
    ], verbose_feature_names_out=True)


def _estimator_and_space(name: str, seed: int):
    if name == "linear_regression":
        return LinearRegression(), {}
    if name == "random_forest":
        return (RandomForestRegressor(random_state=seed, n_jobs=1),
                {"model__n_estimators": [100, 200], "model__max_depth": [10, 20, None],
                 "model__min_samples_leaf": [1, 3, 5]})
    if name == "gradient_boosting":
        return (GradientBoostingRegressor(random_state=seed),
                {"model__n_estimators": [100, 200, 300], "model__learning_rate": [0.05, 0.1],
                 "model__max_depth": [2, 3, 4], "model__subsample": [0.8, 1.0]})
    if name == "xgboost":
        return (XGBRegressor(objective="reg:squarederror", tree_method="hist", n_jobs=1, random_state=seed,
                             verbosity=0),
                {"model__n_estimators": [200, 400], "model__learning_rate": [0.05, 0.1],
                 "model__max_depth": [3, 5, 7], "model__subsample": [0.8, 1.0],
                 "model__colsample_bytree": [0.7, 1.0]})
    raise ValueError(f"unknown algorithm '{name}'")


def _cv_oof(estimator, X, y, groups, n_splits):
    oof, fold_rmse = np.full(len(y), np.nan), []
    for tr, va in GroupKFold(n_splits=n_splits).split(X, y, groups):
        est = clone(estimator).fit(X.iloc[tr], y.iloc[tr])
        pred = est.predict(X.iloc[va])
        oof[va] = pred
        fold_rmse.append(math.sqrt(mean_squared_error(y.iloc[va], pred)))
    return oof, fold_rmse


def _native(obj):
    if isinstance(obj, dict):
        return {str(k): _native(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_native(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        return None if not np.isfinite(obj) else float(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


CORRELATED_GROUPS = {"distance_km": ["distance_km", "log10_distance_km"]}


def grouped_permutation_importance(pipeline, X: pd.DataFrame, y: pd.Series, n_repeats: int = 5, seed: int = 0) -> list:
    """Permutation importance (increase in RMSE, dB) on held-out data. Columns that encode the same
    information (distance and its log) are permuted together, otherwise each looks unimportant
    because its twin still carries the signal."""
    rng = np.random.default_rng(seed)
    base = math.sqrt(mean_squared_error(y, pipeline.predict(X)))
    grouped = {c for cols in CORRELATED_GROUPS.values() for c in cols}
    units = [(" + ".join(cols), [c for c in cols if c in X.columns]) for cols in CORRELATED_GROUPS.values()]
    units = [(n.replace(" + ", " (+") + ")" if "+" in n else n, cols) for n, cols in units if cols]
    units += [(c, [c]) for c in X.columns if c not in grouped]
    out = []
    for name, cols in units:
        deltas = []
        for _ in range(n_repeats):
            Xp = X.copy()
            perm = rng.permutation(len(X))
            Xp[cols] = X[cols].iloc[perm].to_numpy()
            deltas.append(math.sqrt(mean_squared_error(y, pipeline.predict(Xp))) - base)
        out.append({"feature": name, "columns": cols, "importance_rmse_increase_db": float(np.mean(deltas)),
                    "std": float(np.std(deltas))})
    return sorted(out, key=lambda d: -d["importance_rmse_increase_db"])


def dataset_fingerprint(df: pd.DataFrame) -> str:
    cols = [c for c in ("latitude", "longitude", "rsrp_dbm", "frequency_mhz") if c in df]
    h = pd.util.hash_pandas_object(df[cols], index=False).to_numpy()
    return hashlib.sha256(h.tobytes()).hexdigest()[:16]


def train_and_compare(df: pd.DataFrame, cfg: TrainingConfig = TrainingConfig(),
                      progress: Optional[Callable[[str, float], None]] = None) -> TrainingOutcome:
    say = progress or (lambda msg, frac: None)
    bad = [a for a in cfg.algorithms if a not in ALGORITHMS]
    if bad or not cfg.algorithms:
        raise ValueError(f"algorithms must be a non-empty subset of {ALGORITHMS}")
    if cfg.target not in df.columns:
        raise ValueError(f"target column '{cfg.target}' not found")

    mask, excluded = training_mask(df, cfg.target)
    data = df.loc[mask].reset_index(drop=True)
    if len(data) < MIN_ROWS:
        raise ValueError(f"only {len(data)} usable rows (minimum {MIN_ROWS}); excluded: {excluded}")
    groups = (data["spatial_cell_id"].astype(str) if "spatial_cell_id" in data and data["spatial_cell_id"].notna().all()
              else pd.Series(grid_cell_ids(data["latitude"], data["longitude"]), index=data.index)).to_numpy()
    n_groups = len(set(groups))
    if n_groups < cfg.n_splits + 3:
        raise ValueError(f"only {n_groups} spatial groups; need at least {cfg.n_splits + 3} for grouped validation")

    numeric, categorical = feature_lists(cfg.include_coordinates)
    X_all = build_feature_frame(data)[numeric + categorical]
    y_all = data[cfg.target].astype(float)

    say("splitting by geography", 0.02)
    splitter = GroupShuffleSplit(n_splits=1, test_size=cfg.test_size, random_state=cfg.seed)
    tr_idx, te_idx = next(splitter.split(X_all, y_all, groups))
    X_tr, y_tr, g_tr = X_all.iloc[tr_idx], y_all.iloc[tr_idx], groups[tr_idx]
    X_te, y_te = X_all.iloc[te_idx], y_all.iloc[te_idx]
    if len(set(g_tr)) < cfg.n_splits:
        raise ValueError("not enough training groups for the requested number of CV folds")

    results, pipelines, oofs = {}, {}, {}
    for i, name in enumerate(cfg.algorithms):
        say(f"training {ALGORITHM_LABELS[name]}", 0.05 + 0.7 * i / len(cfg.algorithms))
        t0 = time.time()
        estimator, space = _estimator_and_space(name, cfg.seed)
        pipe = Pipeline([("prep", make_preprocessor(numeric, categorical, scale=(name == "linear_regression"))),
                         ("model", estimator)])
        if space:
            grid_size = int(np.prod([len(v) for v in space.values()]))
            search = RandomizedSearchCV(pipe, space, n_iter=min(cfg.n_iter, grid_size),
                                        cv=GroupKFold(n_splits=cfg.n_splits), scoring="neg_root_mean_squared_error",
                                        random_state=cfg.seed, n_jobs=cfg.n_jobs, refit=True)
            search.fit(X_tr, y_tr, groups=g_tr)
            fitted = search.best_estimator_
            best_params = {k.replace("model__", ""): v for k, v in search.best_params_.items()}
        else:
            fitted, best_params = pipe.fit(X_tr, y_tr), {}
        oof, fold_rmse = _cv_oof(fitted, X_tr, y_tr, g_tr, cfg.n_splits)
        cv = regression_metrics(y_tr, oof)
        cv["rmse_std_across_folds"] = float(np.std(fold_rmse))
        test = regression_metrics(y_te, fitted.predict(X_te))
        train = regression_metrics(y_tr, fitted.predict(X_tr))
        results[name] = {"label": ALGORITHM_LABELS[name], "cv": cv, "test": test, "train": train,
                         "best_params": best_params, "fit_seconds": round(time.time() - t0, 2)}
        pipelines[name], oofs[name] = fitted, oof

    selected = min(results, key=lambda a: results[a]["cv"]["rmse"])
    best = pipelines[selected]
    say("evaluating selected model", 0.8)

    pred_te = best.predict(X_te)
    resid = y_te.to_numpy() - pred_te
    counts, edges = np.histogram(resid, bins=30)
    error_distribution = {
        "counts": counts.tolist(), "edges": edges.tolist(), "mean": float(resid.mean()), "std": float(resid.std()),
        "p05": float(np.percentile(resid, 5)), "p50": float(np.percentile(resid, 50)),
        "p95": float(np.percentile(resid, 95)), "abs_p90": float(np.percentile(np.abs(resid), 90)),
    }
    rng = np.random.default_rng(cfg.seed)
    pick = rng.choice(len(y_te), size=min(500, len(y_te)), replace=False)
    scatter = [{"actual": float(y_te.iloc[i]), "predicted": float(pred_te[i])} for i in pick]

    # Split-conformal style interval from out-of-fold residuals (no test data used for calibration).
    abs_oof = np.abs(y_tr.to_numpy() - oofs[selected])
    n = len(abs_oof)
    level = min(1.0, math.ceil((n + 1) * (1 - cfg.conformal_alpha)) / n)
    q = float(np.quantile(abs_oof, level))
    uncertainty = {"method": "split-conformal from grouped out-of-fold residuals", "nominal_coverage": 1 - cfg.conformal_alpha,
                   "half_width_db": q, "empirical_test_coverage": float(np.mean(np.abs(resid) <= q)),
                   "note": "Coverage is measured on held-out geographic groups; it holds for data resembling "
                           "the training distribution only."}

    say("permutation importance", 0.85)
    importance = grouped_permutation_importance(best, X_te, y_te, n_repeats=5, seed=cfg.seed)

    say("SHAP", 0.92)
    n_s = min(cfg.shap_sample, len(X_tr))
    shap_idx = np.random.default_rng(cfg.seed).choice(len(X_tr), n_s, replace=False)
    shap_summary = compute_shap_summary(best, selected, X_tr.iloc[shap_idx], X_tr.iloc[shap_idx[:100]],
                                        numeric, categorical)

    baseline = None
    if "baseline_rsrp_dbm" in data.columns:
        b = data["baseline_rsrp_dbm"].iloc[te_idx]
        ok = b.notna().to_numpy()
        if ok.sum() > 10:
            baseline = {**regression_metrics(y_te[ok], b[ok]),
                        "description": "Propagation-engine median RSRP from observable inputs; reference only, "
                                       "not a trained model and not an ML feature."}

    prov = data["provenance"].value_counts().to_dict() if "provenance" in data else {}
    only_sim = set(prov) == {"simulated"}
    reference = {}
    for c in numeric:
        reference[c] = float(X_tr[c].median()) if X_tr[c].notna().any() else 0.0
    for c in categorical:
        reference[c] = X_tr[c].mode().iloc[0]

    report = _native({
        "created_at": datetime.now(timezone.utc).isoformat(), "target": cfg.target, "seed": cfg.seed,
        "algorithms": list(cfg.algorithms), "selected_model": selected,
        "selected_label": ALGORITHM_LABELS[selected], "selection_criterion": "lowest grouped-CV RMSE (validation)",
        "validation_scheme": f"GroupShuffleSplit hold-out ({int(cfg.test_size * 100)}% of 500 m grid groups) + "
                             f"GroupKFold({cfg.n_splits}) CV with random search (n_iter={cfg.n_iter}) on the rest",
        "n_rows_total": int(len(df)), "n_rows_used": int(len(data)), "excluded_rows": excluded,
        "n_groups": n_groups, "n_train_rows": int(len(tr_idx)), "n_test_rows": int(len(te_idx)),
        "n_train_groups": len(set(g_tr)), "n_test_groups": len(set(groups[te_idx])),
        "provenance_counts": prov, "include_coordinates": cfg.include_coordinates,
        "features": {"numeric": numeric, "categorical": categorical},
        "interpretation": (
            "Trained ONLY on simulated data: metrics measure how well the model reproduces the CelluSense "
            "simulator (propagation engine + random shadow fading). They are NOT real-network accuracy."
            if only_sim else
            "Trained on data that includes non-simulated measurements. Metrics apply to held-out geographic "
            "groups of this dataset only and may not transfer to other areas, operators or time periods."),
        "models": results, "physics_baseline": baseline, "error_distribution": error_distribution,
        "actual_vs_predicted": scatter, "feature_importance": importance, "shap": shap_summary,
        "uncertainty": uncertainty,
        "training_support": {
            "distance_km": [float(X_tr["distance_km"].min()), float(X_tr["distance_km"].max())],
            "frequencies_mhz": sorted({float(f) for f in X_tr["frequency_mhz"].dropna().unique()})[:60]},
        "dataset_fingerprint": dataset_fingerprint(data),
        "shap_available": shap_available()[0],
        "library_versions": {"python": platform.python_version(), "scikit_learn": sklearn.__version__,
                             "numpy": np.__version__, "pandas": pd.__version__},
    })
    say("done", 1.0)
    return TrainingOutcome(pipelines=pipelines, selected=selected, report=report, reference_row=reference,
                           numeric=numeric, categorical=categorical, conformal_quantile=q)
