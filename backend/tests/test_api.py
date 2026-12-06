import io

import pytest

from conftest import wait_for_job

SYN = {"name": "syn-1", "n_sites": 4, "n_points": 900, "region_radius_km": 5, "bands": ["B3", "B5", "n78"], "seed": 3}
SIGNAL = {"user_latitude": 28.62, "user_longitude": 77.23, "bs_latitude": 28.60, "bs_longitude": 77.20, "band": "B3",
          "tx_power_dbm": 46, "antenna_height_m": 40, "antenna_gain_dbi": 17, "environment_type": "urban",
          "building_density": 0.6, "indoor": False}


def test_health_and_openapi(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["database"] == "ok" and h["model_loaded"] is None
    paths = client.get("/openapi.json").json()["paths"]
    for p in ("/api/predict/signal", "/api/predict/coverage", "/api/datasets/upload", "/api/datasets", "/api/models/metrics",
              "/api/models/comparison", "/api/network/analyze", "/api/network/recommend", "/api/health"):
        assert p in paths, p


def test_auth_flow_and_protection(client):
    assert client.post("/api/datasets/synthetic", json=SYN).status_code == 401
    r = client.post("/api/auth/register", json={"email": "a@b.com", "password": "short"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    ok = client.post("/api/auth/register", json={"email": "a@b.com", "password": "longenough1"})
    assert ok.status_code == 201 and ok.json()["user"]["role"] == "admin"
    assert client.post("/api/auth/register", json={"email": "A@B.com", "password": "longenough1"}).status_code == 409
    assert client.post("/api/auth/login", json={"email": "a@b.com", "password": "wrongpass1"}).status_code == 401
    tok = client.post("/api/auth/login", json={"email": "a@b.com", "password": "longenough1"}).json()["access_token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()["email"] == "a@b.com"
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_physics_prediction_before_any_model(client):
    r = client.post("/api/predict/signal", json=SIGNAL)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["primary_method"] == "physics" and d["ml"] is None and "no trained model" in d["ml_unavailable_reason"]
    assert d["propagation_model"] in ("TR 38.901 UMa", "COST-231 Hata") and -140 < d["rsrp_dbm"] < -40
    assert d["uncertainty"]["calibrated"] is False and "not a measurement" in d["data_note"]
    assert d["quality"] in ("Excellent", "Good", "Fair", "Poor", "Very poor") and d["prediction_id"] >= 1
    assert any("Path loss" in f["factor"] for f in d["contributing_factors"]["items"])
    assert abs(d["distance_m"] - d["distance_geodesic_wgs84_m"]) / d["distance_m"] < 0.01


def test_prediction_validation_errors(client):
    bad = {**SIGNAL, "user_latitude": 95}
    r = client.post("/api/predict/signal", json=bad)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    assert any(x["field"] == "user_latitude" for x in r.json()["error"]["details"])
    r = client.post("/api/predict/signal", json={**SIGNAL, "band": None, "frequency_mhz": 28000})
    assert r.status_code == 422
    r = client.post("/api/predict/signal", json={**SIGNAL, "band": "B99"})
    assert r.status_code == 422 and "unknown band" in r.json()["error"]["message"]
    r = client.post("/api/predict/signal", json={k: v for k, v in SIGNAL.items() if k != "band"})
    assert r.status_code == 422  # neither band nor frequency
    r = client.post("/api/predict/signal", json={**SIGNAL, "user_latitude": 28.60, "user_longitude": 77.20})
    assert r.status_code == 422 and "same location" in r.json()["error"]["message"]
    r = client.post("/api/predict/signal", json={**SIGNAL, "user_latitude": 29.5})  # ~100 km: beyond every model's range
    assert r.status_code == 422 and r.json()["error"]["code"] == "out_of_range"
    assert client.post("/api/predict/signal", json={**SIGNAL, "bogus": 1}).status_code == 422
    r = client.post("/api/predict/signal", json={**SIGNAL, "method": "ml"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "model_unavailable"


def test_dataset_upload_validation_and_provenance(client, auth):
    csv = ("lat,lon,rsrp,tech,freq_mhz,cell,bs_lat,bs_lon\n28.60,77.20,-85,LTE,1800,1,28.61,77.21\n"
           "28.61,77.21,-95,4G,1800,1,28.61,77.21\n28.62,77.22,-30,LTE,1800,1,28.61,77.21\n")
    files = {"file": ("drive.csv", io.BytesIO(csv.encode()), "text/csv")}
    data = {"name": "drive-test", "provenance": "measured", "source": "unit-test file"}
    v = client.post("/api/datasets/upload", files=files, data={**data, "validate_only": "true"}, headers=auth)
    assert v.status_code == 201 and v.json()["saved"] is False and v.json()["report"]["n_rows_valid"] == 2
    assert client.get("/api/datasets").json()["datasets"] == []
    files = {"file": ("drive.csv", io.BytesIO(csv.encode()), "text/csv")}
    r = client.post("/api/datasets/upload", files=files, data=data, headers=auth)
    assert r.status_code == 201, r.text
    ds = r.json()["dataset"]
    assert ds["provenance"] == "measured" and ds["row_count"] == 2 and ds["is_simulated"] is False
    again = client.post("/api/datasets/upload", files={"file": ("d.csv", io.BytesIO(csv.encode()), "text/csv")}, data=data, headers=auth)
    assert again.status_code == 409
    bad = client.post("/api/datasets/upload", files={"file": ("x.csv", io.BytesIO(b"a,b\n1,2\n"), "text/csv")},
                      data={**data, "name": "bad"}, headers=auth)
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "dataset_validation_failed"
    bad = client.post("/api/datasets/upload", files={"file": ("x.csv", io.BytesIO(csv.encode()), "text/csv")},
                      data={**data, "name": "n", "provenance": "real"}, headers=auth)
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_provenance"
    st = client.get(f"/api/datasets/{ds['id']}/stats").json()
    assert st["statistics"]["n_rows"] == 2 and "not independently verified" in st["provenance_notice"]
    assert client.get("/api/datasets/999").status_code == 404


def test_simulated_cannot_be_relabelled_as_measured_via_api(client, auth):
    ds = client.post("/api/datasets/synthetic", json=SYN, headers=auth).json()["dataset"]
    assert ds["provenance"] == "simulated" and "SIMULATED" in ds["source"] and ds["n_stations"] == 12
    pts = client.get(f"/api/datasets/{ds['id']}/measurements?limit=50").json()
    assert pts["provenance"] == "simulated" and pts["returned"] == 50 and pts["total"] == 900
    import pandas as pd
    from app.datasets.synthetic import SyntheticConfig, generate_synthetic_dataset
    _, m = generate_synthetic_dataset(SyntheticConfig(n_sites=2, n_points=100, seed=1, region_radius_km=3, min_site_spacing_km=1))
    r = client.post("/api/datasets/upload", headers=auth, data={"name": "fake", "provenance": "measured", "source": "claimed real"},
                    files={"file": ("m.csv", io.BytesIO(m.to_csv(index=False).encode()), "text/csv")})
    assert r.status_code == 422 and "must never be presented as measured" in r.json()["error"]["message"]


def test_coverage_analysis_and_reports_without_model(client, auth):
    ds = client.post("/api/datasets/synthetic", json=SYN, headers=auth).json()["dataset"]
    body = {"dataset_id": ds["id"], "technology": "LTE", "resolution_m": 500, "weak_threshold_dbm": -100,
            "compare_technologies": False}
    r = client.post("/api/predict/coverage", json=body)
    assert r.status_code == 200, r.text
    d = r.json()
    s = d["summary"]
    assert s["pct_strong"] + s["pct_moderate"] + s["pct_weak"] == pytest.approx(100.0)
    assert len(d["grid"]["lat"]) == s["n_cells"] and d["stations"] and d["data_note"]
    assert d["summary"]["station_comparison"] and isinstance(d["summary"]["coverage_gaps"], list)
    aid = d["analysis_id"]
    csv = client.get(f"/api/reports/coverage/{aid}.csv")
    assert csv.status_code == 200 and csv.text.splitlines()[0].startswith("latitude,longitude,rsrp_dbm")
    assert len(csv.text.splitlines()) == s["n_cells"] + 1 and "model-generated" in csv.text
    pdf = client.get(f"/api/reports/coverage/{aid}.pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and len(pdf.content) > 5000
    html = client.get(f"/api/reports/coverage/{aid}.html")
    assert html.status_code == 200 and "leaflet" in html.text.lower() and "SIM-S00-B3" in html.text
    both = client.post("/api/predict/coverage", json={**body, "technology": None, "compare_technologies": True})
    assert both.status_code == 200 and set(both.json()["technology_comparison"]["summaries"]) == {"LTE", "NR"}
    assert client.post("/api/predict/coverage", json={"dataset_id": ds["id"], "method": "ml"}).status_code == 409
    assert client.post("/api/predict/coverage", json={"dataset_id": 999}).status_code == 404
    assert client.post("/api/predict/coverage", json={}).status_code == 422
    bad = client.post("/api/predict/coverage", json={"dataset_id": ds["id"], "area": {
        "min_latitude": 20, "min_longitude": 70, "max_latitude": 30, "max_longitude": 80}, "resolution_m": 50})
    assert bad.status_code == 422 and "cells" in bad.json()["error"]["message"]
    assert client.get("/api/reports/coverage/9999.csv").status_code == 404


def test_network_analyze_and_recommend(client, auth):
    ds = client.post("/api/datasets/synthetic", json=SYN, headers=auth).json()["dataset"]
    base = {"dataset_id": ds["id"], "technology": "LTE", "band": "B3", "resolution_m": 500}
    a = client.post("/api/network/analyze", json={**base, "bands": ["B5", "B3"], "tx_powers_dbm": [40, 46],
                                                  "antenna_heights_m": [30, 50]})
    assert a.status_code == 200, a.text
    d = a.json()
    assert len(d["band_comparison"]) == 2 and len(d["tx_power_comparison"]) == 2 and d["assumptions"]
    rec = client.post("/api/network/recommend", json={**base, "k": 2, "weak_threshold_dbm": -95})
    assert rec.status_code == 200, rec.text
    r = rec.json()
    assert r["assumptions"] and "weak_area_before_km2" in r and "new_site_parameters" in r
    assert client.post("/api/network/analyze", json={**base, "bands": ["B99"]}).status_code == 422


def test_train_predict_explain_and_reports_end_to_end(client, auth):
    ds = client.post("/api/datasets/synthetic", json={**SYN, "n_points": 1200, "name": "train-set"}, headers=auth).json()["dataset"]
    r = client.post("/api/models/train", json={"dataset_id": ds["id"], "algorithms": ["linear_regression", "gradient_boosting"],
                                               "n_iter": 2, "n_splits": 3, "seed": 5})
    assert r.status_code == 401
    r = client.post("/api/models/train", json={"dataset_id": ds["id"], "algorithms": ["linear_regression", "gradient_boosting"],
                                               "n_iter": 2, "n_splits": 3, "seed": 5}, headers=auth)
    assert r.status_code == 202, r.text
    job = wait_for_job(client, r.json()["job_id"])
    assert job["status"] == "completed", job
    m = client.get("/api/models/metrics").json()
    assert m["available"] and m["metrics"]["test"]["rmse"] > 0 and "simulat" in m["interpretation"].lower()
    c = client.get("/api/models/comparison").json()
    assert set(c["models"]) == {"linear_regression", "gradient_boosting"} and c["feature_importance"] and c["error_distribution"]
    assert client.get("/api/models/versions").json()["versions"][0]["is_active"] is True

    p = client.post("/api/predict/signal", json=SIGNAL, headers=auth)
    assert p.status_code == 200, p.text
    d = p.json()
    assert d["primary_method"] == "ml" and d["ml"]["trained_on"] == {"simulated": 1200}
    assert d["uncertainty"]["calibrated"] and d["uncertainty"]["lower_dbm"] < d["rsrp_dbm"] < d["uncertainty"]["upper_dbm"]
    assert d["physics"]["rsrp_dbm"] != d["rsrp_dbm"] and "simulated" in d["data_note"]
    assert d["contributing_factors"]["items"][0].get("feature")
    # unsupported frequency -> falls back to physics with an explanation
    out = client.post("/api/predict/signal", json={**{k: v for k, v in SIGNAL.items() if k != "band"},
                                                    "frequency_mhz": 2100, "technology": "LTE"}).json()
    assert out["primary_method"] == "physics" and any("not present in the training data" in w for w in out["warnings"])
    forced = client.post("/api/predict/signal", json={**{k: v for k, v in SIGNAL.items() if k != "band"},
                                                       "frequency_mhz": 2100, "method": "ml"})
    assert forced.status_code == 409

    pid = d["prediction_id"]
    csv = client.get(f"/api/reports/predictions/{pid}.csv", headers=auth)
    assert csv.status_code == 200 and "result.rsrp_dbm" in csv.text and "input.band" in csv.text
    pdf = client.get(f"/api/reports/predictions/{pid}.pdf", headers=auth)
    assert pdf.content[:4] == b"%PDF"
    mp = client.get("/api/reports/model.pdf")
    assert mp.status_code == 200 and mp.content[:4] == b"%PDF"
    assert client.get(f"/api/reports/predictions/{pid}.csv").status_code == 404  # another (anonymous) viewer
    hist = client.get("/api/predictions", headers=auth).json()["predictions"]
    assert hist and hist[0]["id"] == pid

    cov = client.post("/api/predict/coverage", json={"dataset_id": ds["id"], "method": "ml", "technology": "LTE",
                                                      "resolution_m": 500})
    assert cov.status_code == 200 and cov.json()["method"] == "ml"
    dash = client.get("/api/dashboard").json()
    assert dash["model"]["version"] == "v0001" and dash["predicted"]["model_version"] == "v0001"
    assert dash["observed"]["n"] == 1200 and dash["coverage_overview"]["pct_weak"] is not None
    assert dash["measurements"]["provenance"] == "simulated"
    acts = client.post("/api/models/v9999/activate", headers=auth)
    assert acts.status_code == 409


def test_train_rejects_bad_requests(client, auth):
    assert client.post("/api/models/train", json={"dataset_id": 77}, headers=auth).status_code == 404
    ds = client.post("/api/datasets/synthetic", json=SYN, headers=auth).json()["dataset"]
    r = client.post("/api/models/train", json={"dataset_id": ds["id"], "algorithms": ["svm"]}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_algorithm"
    tiny = client.post("/api/datasets/upload", headers=auth, data={"name": "tiny", "provenance": "measured", "source": "tiny test"},
                       files={"file": ("t.csv", io.BytesIO(b"latitude,longitude,rsrp_dbm\n1,2,-90\n1.1,2.1,-95\n"), "text/csv")}).json()
    r = client.post("/api/models/train", json={"dataset_id": tiny["dataset"]["id"]}, headers=auth)
    job = wait_for_job(client, r.json()["job_id"])
    assert job["status"] == "failed" and "usable rows" in job["error"]
    assert client.get("/api/models/jobs/nope").status_code == 404


def test_dashboard_empty_state(client):
    d = client.get("/api/dashboard").json()
    assert d["dataset"] is None and d["model"] is None and d["notes"]
    assert client.get("/api/models/metrics").json()["available"] is False


def test_orm_matches_schema_sql():
    import re
    from pathlib import Path
    from app.db.models import Base
    sql = (Path(__file__).parents[1] / "db" / "schema.sql").read_text()
    tables = set(re.findall(r"CREATE TABLE (\w+)", sql))
    assert tables == set(Base.metadata.tables)
    for name, table in Base.metadata.tables.items():
        block = re.search(rf"CREATE TABLE {name} \((.*?)\n\);", sql, re.S).group(1)
        for col in table.columns:
            assert re.search(rf"^\s*{col.name}\s", block, re.M), f"{name}.{col.name} missing from schema.sql"


def test_spa_deep_links_fall_back_to_index(tmp_path, monkeypatch):
    """A browser refresh on /help or /map must return the SPA, but unknown API paths and assets stay 404."""
    from fastapi.testclient import TestClient
    from app.config import Settings
    from app.main import create_app

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><body>SPA-ROOT</body></html>")
    monkeypatch.setenv("CELLUSENSE_FRONTEND_DIST", str(dist))
    settings = Settings(database_url=f"sqlite:///{tmp_path / 't.db'}", model_dir=tmp_path / "m",
                        secret_key="test-secret-key-that-is-at-least-32-bytes-long", training_n_jobs=1)
    with TestClient(create_app(settings)) as c:
        assert "SPA-ROOT" in c.get("/help").text
        assert "SPA-ROOT" in c.get("/map").text
        assert c.get("/api/health").json()["status"] == "ok"
        assert c.get("/missing.js").status_code == 404
        assert c.get("/api/nope").status_code == 404
