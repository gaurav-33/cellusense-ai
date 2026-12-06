import numpy as np
import pandas as pd
import pytest

from app.datasets.eda import dataset_statistics
from app.datasets.importer import import_measurement_csv
from app.datasets.synthetic import SyntheticConfig, generate_synthetic_dataset

SMALL = SyntheticConfig(n_sites=3, n_points=300, seed=5, region_radius_km=5.0, min_site_spacing_km=1.0)


def test_synthetic_is_labelled_simulated_and_reproducible():
    st1, m1 = generate_synthetic_dataset(SMALL)
    st2, m2 = generate_synthetic_dataset(SMALL)
    pd.testing.assert_frame_equal(m1, m2)
    assert (m1["provenance"] == "simulated").all() and "SIMULATED" in m1["source"].iloc[0]
    assert (st1["provenance"] == "simulated").all()
    assert len(st1) == 3 * len(SMALL.bands) and len(m1) == 300


def test_synthetic_has_no_fabricated_quality_metrics_and_valid_ranges():
    _, m = generate_synthetic_dataset(SMALL)
    assert m[["rsrq_db", "sinr_db", "rssi_dbm"]].isna().all().all()
    assert m["rsrp_dbm"].between(-140, -44).all()
    assert m["distance_km"].between(0.03, 4.6).all()
    assert m["spatial_cell_id"].nunique() > 5
    assert set(m["technology"]) <= {"LTE", "NR"}


def test_synthetic_different_seed_differs_and_validation():
    _, a = generate_synthetic_dataset(SMALL)
    _, b = generate_synthetic_dataset(SyntheticConfig(**{**SMALL.__dict__, "seed": 6}))
    assert not np.allclose(a["rsrp_dbm"].to_numpy(), b["rsrp_dbm"].to_numpy())
    for bad in (dict(n_points=1), dict(bands=("B99",)), dict(missing_rate=0.9), dict(max_link_km=9)):
        with pytest.raises(ValueError):
            SyntheticConfig(**{**SMALL.__dict__, **bad})


def test_synthetic_missing_injection():
    _, m = generate_synthetic_dataset(SyntheticConfig(**{**SMALL.__dict__, "missing_rate": 0.2}))
    assert 0.05 < m["building_density"].isna().mean() < 0.4


CSV_OK = (
    "Lat,Lng,RSRP,Tech,Freq_MHz,Cell,Timestamp,bs_lat,bs_lon\n"
    "28.60,77.20,-85,4G,1800,111,2025-01-01T10:00:00Z,28.61,77.21\n"
    "28.61,77.21,-95,LTE,1800,111,2025-01-01T10:01:00Z,28.61,77.21\n"
    "28.62,77.22,-105,5G NR,3500,222,2025-01-01T10:02:00Z,28.61,77.21\n"
    "95.0,77.22,-100,LTE,1800,222,2025-01-01T10:03:00Z,28.61,77.21\n"
    "28.62,77.22,-30,LTE,1800,222,2025-01-01T10:04:00Z,28.61,77.21\n"
    "28.60,77.20,-85,4G,1800,111,2025-01-01T10:00:00Z,28.61,77.21\n"
    "28.63,77.23,-100,GSM,900,333,2025-01-01T10:05:00Z,28.61,77.21\n"
)


def test_import_maps_aliases_and_drops_bad_rows():
    res = import_measurement_csv(CSV_OK.encode(), "measured", "unit-test drive data")
    assert res.report.ok
    d = res.data
    assert len(d) == 3 and set(d["technology"]) == {"LTE", "NR"}
    assert (d["provenance"] == "measured").all() and (d["source"] == "unit-test drive data").all()
    assert d["distance_km"].notna().all() and d["spatial_cell_id"].notna().all()
    reasons = res.report.dropped_reasons
    assert any("latitude" in k for k in reasons) and any("rsrp_dbm outside" in k for k in reasons)
    assert any("duplicate" in k for k in reasons) and any("technology" in k for k in reasons)
    assert res.report.column_mapping["Lat"] == "latitude"


def test_import_requires_source_and_required_columns():
    with pytest.raises(ValueError):
        import_measurement_csv(CSV_OK.encode(), "measured", "  ")
    res = import_measurement_csv(b"foo,bar\n1,2\n", "measured", "x")
    assert not res.report.ok and "missing required" in res.report.errors[0]
    with pytest.raises(ValueError):
        import_measurement_csv(b"", "measured", "x")


def test_import_rejects_simulated_rows_declared_as_measured():
    _, m = generate_synthetic_dataset(SMALL)
    csv = m.to_csv(index=False).encode()
    bad = import_measurement_csv(csv, "measured", "claimed real")
    assert not bad.report.ok and "Simulated data must never be presented as measured" in bad.report.errors[0]
    good = import_measurement_csv(csv, "simulated", "re-import of synthetic export")
    assert good.report.ok and len(good.data) == len(m)


def test_import_invalid_provenance_and_no_bs_warning():
    res = import_measurement_csv(CSV_OK.encode(), "made_up", "x")
    assert not res.report.ok
    res = import_measurement_csv(b"latitude,longitude,rsrp_dbm\n1,2,-90\n", "measured", "x")
    assert res.report.ok and any("base-station" in w for w in res.report.warnings)


def test_eda_statistics_structure():
    _, m = generate_synthetic_dataset(SMALL)
    s = dataset_statistics(m)
    assert s["n_rows"] == 300 and s["missing"]["rsrp_dbm"]["count"] == 0
    assert len(s["histograms"]["rsrp_dbm"]["counts"]) == 20 and s["categories"]["provenance"] == {"simulated": 300}
    assert s["correlation_with_rsrp"]["distance_km"] < 0  # RSRP falls with distance
    assert "iqr_outliers" in s["outliers"]["rsrp_dbm"]
