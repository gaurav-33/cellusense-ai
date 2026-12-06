"""Import real-world (or third-party) cellular measurement CSV files."""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Union

import pandas as pd

from .preprocessing import finalize_measurements
from .validation import ValidationReport, validate_measurements

MAX_UPLOAD_BYTES = 50 * 1024 * 1024


@dataclass
class ImportResult:
    data: pd.DataFrame
    report: ValidationReport
    source: str
    provenance: str


def read_csv_bytes(content: Union[bytes, str, Path]) -> pd.DataFrame:
    if isinstance(content, (str, Path)):
        content = Path(content).read_bytes()
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValueError(f"file exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit")
    if not content.strip():
        raise ValueError("file is empty")
    try:
        return pd.read_csv(io.BytesIO(content), encoding="utf-8-sig", sep=None, engine="python")
    except Exception as exc:  # pandas raises several parser error types
        raise ValueError(f"could not parse file as CSV: {exc}") from exc


def import_measurement_csv(content: Union[bytes, str, Path], provenance: str, source: str) -> ImportResult:
    """Parse, validate and finalise a CSV. ``provenance`` is *declared by the uploader*; the platform
    cannot independently verify that a file is real, only reject files that contradict their label."""
    if not source or not source.strip():
        raise ValueError("a source/description of the data is required (data provenance)")
    raw = read_csv_bytes(content)
    clean, report = validate_measurements(raw, provenance)
    if not report.ok:
        return ImportResult(clean, report, source.strip(), provenance)
    clean = clean.copy()
    clean["source"] = source.strip()
    return ImportResult(finalize_measurements(clean), report, source.strip(), provenance)
