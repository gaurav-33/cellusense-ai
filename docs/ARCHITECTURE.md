# CelluSense AI: Architecture and Development Roadmap

## 0. Honesty rules (apply to every module)

1. **Every dataset row carries provenance**: `measured`, `simulated`, or `imported_third_party`. The UI, API and reports always show it.
2. **Simulated is never presented as measured.** Synthetic RSRP labels are produced by the propagation engine plus random shadow fading. An ML model trained on them learns *the simulator*, not a real network. Metrics from such runs are labelled "simulator fidelity", never "real-world accuracy".
3. **No real operator data is invented.** No Jio/Airtel tower coordinates are shipped. Real data only enters via user-uploaded CSVs (e.g. open-source drive tests).
4. **Model metrics are only ever produced by running the pipeline.** Nothing in docs or UI is hardcoded.
5. **Propagation models are applied only inside their validity ranges.** Out of range raises an error (or an explicit, flagged fallback).

## 1. System architecture

```
 React + TS + Tailwind + Plotly + Leaflet
                  |  REST/JSON (OpenAPI)
                  v
 FastAPI backend ───────────────────────────────────────────────┐
   ├─ API layer (Pydantic validation, auth, error handling)     │
   ├─ Radio Propagation Engine   app/propagation   (pure, no I/O)
   ├─ ML Engine                  app/ml            (train/predict/explain)
   ├─ Dataset pipeline           app/datasets      (synthetic, import, validate)
   ├─ Geospatial Engine          app/geo           (GeoPandas/Shapely/Folium)
   └─ Optimization Engine        app/optimization  (gaps, what-if, siting)
                  |
                  v
 PostgreSQL + PostGIS   (schema: backend/db/schema.sql)
```

Design rules: the propagation engine has no dependency on FastAPI or the DB, so it is unit-testable and reusable by the dataset generator, ML feature engineering, the coverage grid and the optimizer.

### ML pipeline

```
Dataset → Validation → Preprocessing → Feature engineering
 → Spatial-grid group split (GroupKFold / GroupShuffleSplit)
 → Train LR / RF / GBR / XGB (hyperparameter search inside grouped CV)
 → Evaluate (MAE, RMSE, R², error distribution) on held-out geographic groups
 → Select best by validation score → Joblib + model_versions row → Prediction API
```

Spatial leakage control: each measurement gets a `spatial_cell_id` (grid cell, ~500 m). Whole cells are held out, so nearby correlated samples never straddle train/test.

## 2. Folder structure

```
cellusense/
├─ docs/ARCHITECTURE.md
├─ backend/
│  ├─ app/
│  │  ├─ propagation/      fspl, log_distance, hata, tr38901, losses, link_budget, selector, geo
│  │  ├─ datasets/         synthetic generator, CSV importer, validators, EDA
│  │  ├─ ml/               features, training, evaluation, explain (SHAP), registry
│  │  ├─ geo/              grid, coverage, weak-area polygons, Folium export
│  │  ├─ optimization/     gap detection, what-if, site suggestion
│  │  ├─ api/              routers, schemas, deps, errors
│  │  ├─ db/               SQLAlchemy/GeoAlchemy2 models, session
│  │  └─ main.py
│  ├─ db/schema.sql
│  ├─ tests/
│  ├─ requirements.txt, pytest.ini, Dockerfile
├─ frontend/               Vite + React + TS (pages: Dashboard, Prediction, Map, Analytics,
│                          Planning, Datasets, Reports)
├─ docker-compose.yml      postgis + backend + frontend
└─ README.md
```

## 3. Database schema

See `backend/db/schema.sql`. Tables: `users`, `datasets`, `base_stations`, `measurements`, `model_versions`, `prediction_history`, `coverage_analysis`. Locations use `geography(Point,4326)` with GiST indexes; provenance is a NOT NULL enum on `datasets`.

## 4. Dataset design

Unified measurement schema:

| field | notes |
|---|---|
| latitude, longitude | WGS84 degrees |
| cell_id | optional for synthetic, expected for real |
| frequency_mhz, technology (`LTE`/`NR`) | |
| rsrp_dbm, rsrq_db, sinr_db, rssi_dbm | targets; rsrp required, others optional |
| timestamp | real data |
| indoor, environment_type, building_density, terrain_category, obstruction_loss_db | context features (may be missing in real data → imputed + flagged) |
| **provenance, source** | required at dataset level |

Synthetic generator (Module 2): place base stations in a user-defined bounding box, sample UE points, compute `RSRP = link budget(propagation engine) + spatially correlated shadow fading`, assign `provenance=simulated`. Caveat documented: labels come from the same formulas the physics baseline uses, so ML-vs-physics comparison on synthetic data measures fit to the simulator only.

Real data importer: column mapping, range checks (RSRP −140..−44 dBm, RSRQ −34..2.5 dB, SINR −23..40 dB), duplicate and outlier detection, missing-data report.

## 5. Propagation model design

| Model | Valid range (as implemented) | Used for |
|---|---|---|
| FSPL | any d>0, f>0 | LOS reference baseline, sanity check |
| Log-distance | d ≥ d0, exponent 1.5–6 | generic fallback, to be fitted to measurements |
| Okumura-Hata | 150–1500 MHz, hb 30–200 m, hm 1–10 m, 1–20 km | LTE low bands (B5/B8) macro |
| COST-231 Hata | 1500–2000 MHz, hb 30–200 m, hm 1–10 m, 1–20 km | LTE mid band (B3) macro |
| 3GPP TR 38.901 UMa / UMi | 0.5–7.125 GHz in this project (FR1), 10 m–5 km, hUT 1.5–22.5 m | NR, and LTE where Hata is out of range |

Not implemented (stated explicitly): 38.901 RMa, FR2/mmWave blockage and oxygen absorption, terrain diffraction (needs DEM), interference/SINR (needs network-wide data).

Link budget: `RSRP = Ptx − 10·log10(12·N_RB) + G_tx + G_rx − PL − L_penetration − L_obstruction − L_other + X_σ`, where the 12·N_RB term converts total carrier power to per-resource-element power (RSRP is per RE).

Selection order is deterministic and logged with a reason string in every result.

## 6. Milestones (all implemented)

| # | Module | Where |
|---|---|---|
| M0 | Architecture, schema, roadmap | this file, `backend/db/schema.sql` |
| M1 | Propagation engine | `backend/app/propagation/` |
| M2 | Dataset pipeline (synthetic, import, validation, EDA) | `backend/app/datasets/` |
| M3 | ML pipeline (grouped CV, tuning, SHAP, Joblib registry) | `backend/app/ml/` |
| M4 | Geospatial coverage engine (GeoPandas/Shapely/Folium) | `backend/app/geo/` |
| M5 | Optimization module | `backend/app/optimization/` |
| M6 | FastAPI endpoints, DB layer, JWT auth | `backend/app/api/`, `app/db/`, `app/services/` |
| M7 | React frontend (7 pages, light/dark) | `frontend/` |
| M8 | Reports (CSV, PDF, Folium HTML) | `backend/app/services/reporting.py` |
| M9 | Docker, CI, deployment files | `docker-compose.yml`, `.github/workflows/ci.yml`, `render.yaml` |
| M10 | README | `README.md` |

Design decisions that deviate from the first sketch: coordinates are stored as plain latitude/longitude columns (portable to SQLite for tests) with PostGIS generated `geography` columns added on PostgreSQL; model artefacts live in a file registry (`active.json` + per-version folders) with a `model_versions` row per version; training runs in a background thread with a polled job status.
