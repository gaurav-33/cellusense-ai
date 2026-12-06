"""File-based model registry (Joblib artefacts + metrics JSON). The DB layer stores a row per version."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

import joblib
import pandas as pd

from .explain import explain_prediction
from .features import build_feature_frame
from .training import TrainingOutcome

VERSION_RE = re.compile(r"^v(\d{4})$")


class ModelNotFoundError(LookupError):
    pass


def _next_version(root: Path) -> str:
    nums = [int(m.group(1)) for p in root.iterdir() if p.is_dir() and (m := VERSION_RE.match(p.name))] if root.exists() else []
    return f"v{(max(nums) + 1) if nums else 1:04d}"


def save_outcome(outcome: TrainingOutcome, root: Path, activate: bool = True) -> tuple[str, Path]:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    version = _next_version(root)
    vdir = root / version
    vdir.mkdir()
    base = {"numeric": outcome.numeric, "categorical": outcome.categorical,
            "include_coordinates": outcome.report["include_coordinates"],
            "conformal_quantile": outcome.conformal_quantile, "alpha": 1 - outcome.report["uncertainty"]["nominal_coverage"],
            "reference_row": outcome.reference_row, "version": version,
            "training_support": outcome.report["training_support"]}
    for name, pipe in outcome.pipelines.items():
        joblib.dump({**base, "pipeline": pipe, "algorithm": name}, vdir / f"model_{name}.joblib", compress=3)
    report = {**outcome.report, "version": version}
    (vdir / "metrics.json").write_text(json.dumps(report, indent=2))
    if activate:
        set_active(root, version)
    return version, vdir


def set_active(root: Path, version: str) -> None:
    if not (Path(root) / version / "metrics.json").exists():
        raise ModelNotFoundError(f"model version {version} not found")
    (Path(root) / "active.json").write_text(json.dumps({"version": version}))


def list_versions(root: Path) -> list[str]:
    root = Path(root)
    if not root.exists():
        return []
    return sorted(p.name for p in root.iterdir() if p.is_dir() and VERSION_RE.match(p.name))


def active_version(root: Path) -> Optional[str]:
    f = Path(root) / "active.json"
    if not f.exists():
        return None
    v = json.loads(f.read_text()).get("version")
    return v if v in list_versions(root) else None


def load_report(root: Path, version: Optional[str] = None) -> dict:
    version = version or active_version(root)
    if not version:
        raise ModelNotFoundError("no trained model available; train one first")
    f = Path(root) / version / "metrics.json"
    if not f.exists():
        raise ModelNotFoundError(f"model version {version} not found")
    return json.loads(f.read_text())


_CACHE: dict = {}


def load_bundle(root: Path, version: Optional[str] = None, algorithm: Optional[str] = None) -> dict:
    report = load_report(root, version)
    version = report["version"]
    algorithm = algorithm or report["selected_model"]
    key = (str(Path(root).resolve()), version, algorithm)
    if key not in _CACHE:
        f = Path(root) / version / f"model_{algorithm}.joblib"
        if not f.exists():
            raise ModelNotFoundError(f"artifact for {algorithm} in {version} not found")
        _CACHE[key] = joblib.load(f)
    return _CACHE[key]


def support_issue(bundle: dict, frequency_mhz: float, distance_km=None) -> Optional[str]:
    """Reason why the ML model should not be trusted for this input (None when inside training support)."""
    sup = bundle["training_support"]
    if not any(abs(frequency_mhz - f) <= 1.0 for f in sup["frequencies_mhz"]):
        return (f"frequency {frequency_mhz:g} MHz was not present in the training data "
                f"({sup['frequencies_mhz']}); the ML model would extrapolate")
    if distance_km is not None:
        lo, hi = sup["distance_km"]
        if not lo <= distance_km <= hi:
            return f"distance {distance_km:.3f} km is outside the trained range [{lo:.3f}, {hi:.3f}] km"
    return None


def predict_frame(bundle: dict, df: pd.DataFrame) -> dict:
    """Predict RSRP for canonical-measurement rows, with calibrated interval half-width."""
    X = build_feature_frame(df)[bundle["numeric"] + bundle["categorical"]]
    pred = bundle["pipeline"].predict(X)
    q = bundle["conformal_quantile"]
    return {"rsrp_dbm": pred, "lower_dbm": pred - q, "upper_dbm": pred + q, "half_width_db": q}


def explain_row(bundle: dict, df_row: pd.DataFrame, top_k: int = 8) -> dict:
    X = build_feature_frame(df_row)
    return explain_prediction(bundle, X, top_k)
