"""Measurement validation: structure, ranges, provenance integrity."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from .schema import (COLUMN_ALIASES, ENVIRONMENT_TYPES, INDOOR_OUTDOOR, MEASUREMENT_COLUMNS, NUMERIC_COLUMNS,
                     PROVENANCE_VALUES, REQUIRED_COLUMNS, TECHNOLOGY_ALIASES, TERRAIN_CATEGORIES, VALUE_RANGES)


@dataclass
class ValidationReport:
    ok: bool = True
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    n_rows_in: int = 0
    n_rows_valid: int = 0
    dropped_reasons: dict = field(default_factory=dict)
    column_mapping: dict = field(default_factory=dict)
    unknown_columns: list = field(default_factory=list)
    missing_by_column: dict = field(default_factory=dict)

    @property
    def n_dropped(self) -> int:
        return self.n_rows_in - self.n_rows_valid

    def to_dict(self) -> dict:
        d = asdict(self)
        d["n_dropped"] = self.n_dropped
        return d


def normalise_columns(df: pd.DataFrame, report: ValidationReport) -> pd.DataFrame:
    mapping, new_names, seen = {}, [], set()
    for col in df.columns:
        key = str(col).strip().lower().replace(" ", "_").replace("-", "_")
        canon = COLUMN_ALIASES.get(key, key)
        if canon in seen:  # keep first occurrence on alias collision
            report.warnings.append(f"duplicate column '{col}' (maps to '{canon}') ignored")
            canon = f"__dup_{len(seen)}"
        seen.add(canon)
        if canon != col:
            mapping[str(col)] = canon
        new_names.append(canon)
    out = df.copy()
    out.columns = new_names
    out = out[[c for c in out.columns if not c.startswith("__dup_")]]
    report.column_mapping = mapping
    report.unknown_columns = [c for c in out.columns if c not in MEASUREMENT_COLUMNS]
    return out


def _mask_add(mask_reasons: dict, name: str, bad: pd.Series) -> None:
    n = int(bad.sum())
    if n:
        mask_reasons[name] = bad


def validate_measurements(df: pd.DataFrame, declared_provenance: str) -> tuple[pd.DataFrame, ValidationReport]:
    """Validate and clean a measurement frame. Returns (clean_df, report). ``report.ok`` is False
    when the structure is unusable (missing required columns, provenance conflicts, no valid rows)."""
    report = ValidationReport(n_rows_in=len(df))
    if declared_provenance not in PROVENANCE_VALUES:
        report.ok = False
        report.errors.append(f"provenance must be one of {PROVENANCE_VALUES}")
        return df.iloc[0:0], report

    df = normalise_columns(df, report)
    missing_req = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_req:
        report.ok = False
        report.errors.append(f"missing required column(s): {missing_req}. Required: {list(REQUIRED_COLUMNS)}")
        return df.iloc[0:0], report
    if df.empty:
        report.ok = False
        report.errors.append("file contains no data rows")
        return df, report

    if "provenance" in df.columns:
        found = set(df["provenance"].dropna().astype(str).str.lower().unique())
        if found - {declared_provenance}:
            if "simulated" in found and declared_provenance != "simulated":
                report.ok = False
                report.errors.append("file contains rows marked 'simulated' but is being declared as "
                                     f"'{declared_provenance}'. Simulated data must never be presented as measured.")
                return df.iloc[0:0], report
            report.warnings.append(f"file 'provenance' column {sorted(found)} differs from declared "
                                   f"'{declared_provenance}'; the declared value is used")
    df = df.copy()
    df["provenance"] = declared_provenance

    for col in NUMERIC_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)

    if "technology" in df.columns:
        norm = df["technology"].astype(str).str.strip().str.lower().map(TECHNOLOGY_ALIASES)
        unsupported = df["technology"].notna() & norm.isna()
        if unsupported.any():
            report.warnings.append(f"{int(unsupported.sum())} row(s) have an unsupported technology "
                                   "(only LTE and NR are supported); they are dropped")
        df["technology"] = norm
    else:
        df["technology"] = None
        unsupported = pd.Series(False, index=df.index)

    if "indoor_outdoor" in df.columns:
        s = df["indoor_outdoor"].astype(str).str.strip().str.lower()
        s = s.replace({"1": "indoor", "true": "indoor", "yes": "indoor", "0": "outdoor", "false": "outdoor",
                       "no": "outdoor", "nan": None, "none": None})
        df["indoor_outdoor"] = s.where(s.isin(INDOOR_OUTDOOR))
    for col, allowed in (("environment_type", ENVIRONMENT_TYPES), ("terrain_category", TERRAIN_CATEGORIES)):
        if col in df.columns:
            s = df[col].astype(str).str.strip().str.lower().str.replace(" ", "_")
            df[col] = s.where(s.isin(allowed))

    reasons: dict[str, pd.Series] = {}
    _mask_add(reasons, "invalid latitude", ~df["latitude"].between(-90, 90))
    _mask_add(reasons, "invalid longitude", ~df["longitude"].between(-180, 180))
    _mask_add(reasons, "missing rsrp_dbm", df["rsrp_dbm"].isna())
    _mask_add(reasons, "unsupported technology", unsupported)
    for col, (lo, hi) in VALUE_RANGES.items():
        if col in df.columns:
            bad = df[col].notna() & ~df[col].between(lo, hi)
            if col in ("rsrp_dbm",):
                _mask_add(reasons, f"{col} outside [{lo:g}, {hi:g}]", bad)
            elif col == "frequency_mhz":
                _mask_add(reasons, f"{col} outside supported [{lo:g}, {hi:g}] MHz", bad)
            else:  # optional context columns: blank the value instead of dropping the row
                if bad.any():
                    report.warnings.append(f"{int(bad.sum())} value(s) of {col} outside [{lo:g}, {hi:g}] set to missing")
                    df.loc[bad, col] = np.nan

    drop = pd.Series(False, index=df.index)
    for name, bad in reasons.items():
        report.dropped_reasons[name] = int(bad.sum())
        drop |= bad
    clean = df.loc[~drop].copy()

    dup_cols = [c for c in ("latitude", "longitude", "cell_id", "timestamp", "rsrp_dbm") if c in clean.columns]
    dups = clean.duplicated(subset=dup_cols, keep="first")
    if dups.any():
        report.dropped_reasons["exact duplicate rows"] = int(dups.sum())
        clean = clean.loc[~dups]

    report.n_rows_valid = len(clean)
    report.missing_by_column = {c: int(clean[c].isna().sum()) for c in clean.columns if clean[c].isna().any()}
    if clean.empty:
        report.ok = False
        report.errors.append("no valid rows remain after validation")
    elif report.n_dropped > 0:
        report.warnings.append(f"{report.n_dropped} of {report.n_rows_in} rows were dropped")
    if not clean.empty and "frequency_mhz" not in clean.columns:
        report.warnings.append("no frequency_mhz column: rows cannot be used for model training")
    elif not clean.empty and clean["frequency_mhz"].isna().all():
        report.warnings.append("frequency_mhz is empty: rows cannot be used for model training")
    if not clean.empty and clean.get("bs_latitude", pd.Series(dtype=float)).isna().all():
        report.warnings.append("no base-station coordinates (bs_latitude/bs_longitude): distance_km cannot be "
                               "derived, so ML training is not possible for this file")
    return clean, report
