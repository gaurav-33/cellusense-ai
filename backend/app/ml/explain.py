"""Explainability: SHAP aggregation to original features, per-prediction contributions."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .features import UNKNOWN_CATEGORY


def shap_available() -> tuple[bool, str]:
    try:
        import shap  # noqa: F401
        return True, ""
    except Exception as exc:  # numba/llvmlite problems are common on exotic Python versions
        return False, f"{type(exc).__name__}: {exc}"


def original_feature_of(transformed_name: str, numeric: list[str], categorical: list[str]) -> str:
    name = transformed_name.split("__", 1)[-1]
    if name.startswith("missingindicator_"):
        name = name[len("missingindicator_"):]
    if name in numeric:
        return name
    for cat in categorical:
        if name == cat or name.startswith(cat + "_"):
            return cat
    return name


def aggregate_to_original(names: list[str], values: np.ndarray, numeric: list[str],
                          categorical: list[str]) -> pd.DataFrame:
    """Sum SHAP values of one-hot / indicator columns back onto their original feature."""
    cols: dict[str, np.ndarray] = {}
    for j, n in enumerate(names):
        key = original_feature_of(n, numeric, categorical)
        cols[key] = cols.get(key, 0) + values[:, j]
    return pd.DataFrame(cols)


def _explainer(model, algorithm: str, background: np.ndarray):
    import shap
    if algorithm == "linear_regression":
        return shap.LinearExplainer(model, background)
    return shap.TreeExplainer(model)


def compute_shap_summary(pipeline, algorithm: str, X_sample: pd.DataFrame, X_background: pd.DataFrame,
                         numeric: list[str], categorical: list[str], max_points: int = 150) -> dict:
    ok, reason = shap_available()
    if not ok:
        return {"available": False, "reason": reason}
    try:
        prep, model = pipeline.named_steps["prep"], pipeline.named_steps["model"]
        names = [str(n) for n in prep.get_feature_names_out()]
        xs, xb = prep.transform(X_sample), prep.transform(X_background)
        explainer = _explainer(model, algorithm, xb)
        values = np.asarray(explainer.shap_values(xs))
        agg = aggregate_to_original(names, values, numeric, categorical)
        mean_abs = agg.abs().mean().sort_values(ascending=False)
        points = {}
        for feat in mean_abs.index[:8]:
            if feat in numeric:
                idx = np.arange(len(agg))[:max_points]
                points[feat] = [{"value": float(X_sample[feat].iloc[i]) if pd.notna(X_sample[feat].iloc[i]) else None,
                                 "shap": float(agg[feat].iloc[i])} for i in idx]
        return {"available": True, "method": "TreeExplainer" if algorithm != "linear_regression" else "LinearExplainer",
                "n_samples": int(len(agg)), "unit": "dB (contribution to predicted RSRP)",
                "mean_abs_shap": {k: float(v) for k, v in mean_abs.items()}, "dependence_points": points}
    except Exception as exc:  # keep training usable if SHAP breaks on a particular version combination
        return {"available": False, "reason": f"SHAP failed: {type(exc).__name__}: {exc}"}


def explain_prediction(bundle: dict, X_row: pd.DataFrame, top_k: int = 8) -> dict:
    """Per-feature contributions (dB) to one prediction. Uses SHAP when available, otherwise a
    one-at-a-time replacement against the training reference row (labelled as such)."""
    pipeline = bundle["pipeline"]
    numeric, categorical = bundle["numeric"], bundle["categorical"]
    cols = numeric + categorical
    X_row = X_row[cols].iloc[[0]]
    pred = float(pipeline.predict(X_row)[0])
    ok, _ = shap_available()
    if ok:
        try:
            prep, model = pipeline.named_steps["prep"], pipeline.named_steps["model"]
            xs = prep.transform(X_row)
            bg = prep.transform(pd.DataFrame([bundle["reference_row"]])[cols])
            explainer = _explainer(model, bundle["algorithm"], bg)
            vals = np.asarray(explainer.shap_values(xs))
            agg = aggregate_to_original([str(n) for n in prep.get_feature_names_out()], vals, numeric, categorical)
            base = float(np.ravel(explainer.expected_value)[0])
            contrib = {k: float(agg[k].iloc[0]) for k in agg.columns}
            method = "shap"
        except Exception:
            contrib, base, method = None, None, None
    else:
        contrib = None
    if contrib is None:
        ref = pd.DataFrame([bundle["reference_row"]])[cols]
        contrib = {}
        for c in cols:
            alt = X_row.copy()
            alt[c] = ref[c].iloc[0]
            contrib[c] = pred - float(pipeline.predict(alt)[0])
        base, method = None, "occlusion (replace feature by training reference value)"
    items = []
    for feat, c in sorted(contrib.items(), key=lambda kv: -abs(kv[1]))[:top_k]:
        v = X_row[feat].iloc[0]
        items.append({"feature": feat, "value": None if pd.isna(v) else (v if isinstance(v, str) else float(v)),
                      "contribution_db": float(c)})
    return {"method": method, "base_value_dbm": base, "prediction_dbm": pred, "contributions": items}
