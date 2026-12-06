# CelluSense AI

**AI-assisted cellular signal prediction and coverage analysis for 4G LTE and 5G NR (FR1).**
A full-stack platform: radio propagation engine, machine-learning pipeline with geographic validation, geospatial coverage engine, network-planning module, REST API (FastAPI) and a React analytics dashboard.

![Dashboard](docs/screenshots/dashboard.png)

> **Data honesty, read this first.** This repository ships **no real operator data** and makes no claim about any real network (Jio, Airtel or otherwise). The built-in dataset is **simulated**: RSRP labels are produced by the propagation engine plus random shadow fading. A model trained on it learns the *simulator*, so its metrics measure **simulator fidelity, not real-world accuracy**. Every dataset carries a mandatory provenance label (`measured`, `simulated`, `imported_third_party`) that is shown throughout the UI, API and reports. Real measurements can be imported as CSV.

---

## 1. Problem statement

Operators and planners need to know where signal is strong or weak, how a band, power or antenna-height change shifts coverage, and where a new site would help. Pure physics models ignore local effects; pure ML models trained on drive tests can silently extrapolate beyond the data and often leak spatial information between train and test sets. Both need to be used with their validity limits made explicit.

## 2. Proposed solution

CelluSense combines (a) validity-checked propagation models, (b) ML regression validated on whole geographic groups, (c) a coverage grid engine, and (d) scenario analysis, behind an API and dashboard that always state *what kind of data and model* produced a number.

## 3. Features

| Area | What it does |
|---|---|
| Propagation | FSPL, log-distance, Okumura-Hata, COST-231 Hata, 3GPP TR 38.901 UMa/UMi; shadow fading; O2I building penetration; antenna gains; link budget to per-resource-element **RSRP**; automatic model selection with a stated reason; out-of-range inputs raise errors |
| Datasets | Synthetic generator (labelled simulated), CSV importer with alias mapping, validation, missing-data and outlier reports, EDA, provenance enforcement (simulated rows cannot be uploaded as "measured") |
| ML | Linear Regression, Random Forest, Gradient Boosting, XGBoost; grouped train/test split + GroupKFold CV + random-search tuning; MAE/RMSE/R², error distribution; permutation importance; SHAP; calibrated 90 % prediction intervals; Joblib model registry with versions |
| Geospatial | Best-server RSRP grids, weak-area polygons (GeoPandas/Shapely), WGS84 geodesic distances (pyproj), 4G vs 5G comparison, Folium interactive HTML export |
| Optimization | Weak-area/gap detection, band / antenna-height / power what-if, per-station footprint comparison, greedy site-placement suggestions with explicit assumptions |
| App | Dashboard, Signal Prediction, Coverage Map, Model Analytics, Network Planning, Dataset Management, Reports (CSV, PDF, HTML); JWT auth; light/dark theme |
| User experience | "Aurora" violet/cyan design, animated transitions and counters (respects reduced-motion), mobile drawer + bottom tab bar, "What is this page?" guides, field tooltips, dashboard setup checklist, and a full **Help & Guide** page (why use it, how it works, quick start, glossary, FAQ) |

## 4. Real-world telecom applications

Coverage-gap screening, link-budget what-ifs during pre-planning, frequency-layer comparison (low band vs mid band vs n78), antenna tilt/height and power sensitivity studies, teaching and interview demonstrations of RF fundamentals. **It is not a replacement for a planning tool with terrain, clutter, interference, traffic and drive-test calibration.**

## 5. Technology stack

Backend: Python, FastAPI, Pydantic, SQLAlchemy, Pandas, NumPy, SciPy, scikit-learn, XGBoost, SHAP, GeoPandas, Shapely, pyproj, Folium, ReportLab, Matplotlib · Database: PostgreSQL + PostGIS (SQLite for quick start/tests) · Frontend: React 18, TypeScript, Tailwind CSS, Plotly, Leaflet, Vite · Infra: Docker, docker compose, GitHub Actions, pytest.

## 6. System architecture

```
 React + TS + Tailwind + Plotly + Leaflet
                  |  REST/JSON
                  v
 FastAPI ─ auth/API layer ─ propagation ─ ML ─ geospatial ─ optimization
                  |
                  v
        PostgreSQL + PostGIS   (SQLite fallback)
```
ML pipeline: dataset → validation → preprocessing → feature engineering → geographic split → training → evaluation → best-model selection → prediction API. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [backend/db/schema.sql](backend/db/schema.sql).

## 7. Radio propagation mathematics

Distances in km, frequency *f* in MHz unless noted, *h* in m.

* **FSPL:** `PL = 32.45 + 20·log10(d_km) + 20·log10(f_MHz)`
* **Log-distance:** `PL(d) = FSPL(d0) + 10·n·log10(d/d0)`, exponent *n* 1.5–6 (illustrative environment defaults, not calibrated)
* **Okumura-Hata** (150-1500 MHz, 1-20 km, h_b 30-200 m, h_m 1-10 m): `PL = 69.55 + 26.16 log f − 13.82 log h_b − a(h_m) + (44.9 − 6.55 log h_b) log d`, with suburban/open corrections
* **COST-231 Hata** (1500-2000 MHz, same geometry limits, no rural): `PL = 46.3 + 33.9 log f − 13.82 log h_b − a(h_m) + (44.9 − 6.55 log h_b) log d + C_m`
* **3GPP TR 38.901 UMa/UMi** (0.5-100 GHz in the standard; this project limits to FR1 ≤ 7.125 GHz, 10 m-5 km): dual-slope LOS with breakpoint `d'_BP = 4 h'_BS h'_UT f_c / c`, NLOS `max(PL_LOS, PL'_NLOS)`, LOS probability, shadow σ (4 / 6 dB UMa, 4 / 7.82 dB UMi). The effective environment height is fixed at 1 m (the spec draws it randomly).
* **O2I penetration (38.901 §7.4.3):** `PL_tw = 5 − 10·log10(Σ p_i·10^(−L_i/10))` for low-loss/high-loss buildings plus `0.5 dB/m` indoor depth
* **Link budget:** `RSRP = P_tx − 10·log10(12·N_RB) + G_tx + G_rx − PL − L_pen − L_obstruction − L_other + X_σ`. RSRP is a *per-resource-element* power, so total carrier power is spread over `12·N_RB` subcarriers (e.g. N_RB = 100 for 20 MHz LTE, 273 for 100 MHz NR at 30 kHz SCS).

Model selection (deterministic, with a reason string in every result): LTE macro 1.5-2.0 GHz → COST-231; LTE macro < 1.5 GHz → Okumura-Hata; otherwise TR 38.901 (with warnings); nothing valid → `OutOfRangeError`, or an explicitly flagged log-distance fallback if enabled. **Not implemented:** 38.901 RMa, mmWave/FR2 (blockage, oxygen absorption), terrain diffraction, interference/SINR.

## 8. ML methodology

* **Target:** RSRP (dBm). RSRQ/SINR/RSSI columns are importable and stored but **not modelled**: they need interference/load data that the simulator does not have, and inventing them would fabricate measurements.
* **Features:** distance (and its log), frequency, TX power, antenna height/gain, building density, obstruction loss, base-station height, user latitude/longitude; categorical: indoor/outdoor, environment, terrain (unknown categories handled).
* **Preprocessing:** median imputation with missing-indicator flags, one-hot encoding, scaling for the linear model only.
* **Spatial leakage control:** points are grouped into 500 m grid squares; a hold-out of whole groups (`GroupShuffleSplit`) is touched once; tuning uses `GroupKFold` + randomised search on the rest. The best model is chosen by **grouped-CV RMSE**, never training score.
* **Explainability:** permutation importance on held-out groups (distance and log-distance shuffled together), SHAP (Tree/Linear explainers, aggregated back to original features), per-prediction contributions.
* **Uncertainty:** split-conformal-style interval from out-of-fold residuals; empirical hold-out coverage is reported next to it.
* **Guard rails:** the API refuses to use the ML model for frequencies or distances outside its training support and falls back to physics with an explanation.
* **Reproducibility:** fixed seeds; the test-suite asserts identical metrics across repeated runs.

**Example run** (`python -m app.cli seed --points 1500`-style run: 1,500 simulated points, 5 sites, 614 spatial groups, 2 search iterations; your numbers will differ with other settings):

| Model | CV RMSE (dB) | Hold-out MAE | Hold-out RMSE | Hold-out R² |
|---|---|---|---|---|
| Linear Regression | 11.27 | 9.14 | 11.60 | 0.690 |
| Random Forest | 8.03 | 6.16 | 8.15 | 0.847 |
| **Gradient Boosting** (selected) | 7.89 | 5.96 | 7.78 | 0.860 |
| XGBoost | 8.08 | 6.20 | 8.11 | 0.848 |
| *Physics baseline (not trained)* | – | 5.99 | 7.61 | 0.866 |

Interpretation: on simulated data the physics baseline is as good as or better than every ML model, which is **expected** (the labels *are* physics plus noise); the ML models essentially re-learn that formula. The 90 % interval was ±12.6 dB with 90.7 % hold-out coverage. Frequency tops the importance ranking in this run, which largely reflects the simulator's model switches (Okumura-Hata vs TR 38.901) and per-band resource-element power, not a universal physical law. ML only becomes meaningful when trained on real measurements.

![Model analytics](docs/screenshots/model-analytics.png)

## 9. Dataset description and limitations

Unified schema: `latitude, longitude, cell_id, bs_latitude, bs_longitude, distance_km, technology, band, frequency_mhz, tx_power_dbm, antenna_height_m, antenna_gain_dbi, base_station_height, building_density, indoor_outdoor, environment_type, terrain_category, obstruction_loss_db, rsrp_dbm, rsrq_db, sinr_db, rssi_dbm, timestamp, provenance, source`. Required for import: `latitude, longitude, rsrp_dbm`. Common aliases (`lat`, `lon`, `rsrp`, `tech`…) are mapped; ranges are validated (e.g. RSRP −140…−44 dBm); bad rows are dropped with counted reasons; duplicates removed.

Limitations (please read):
* Synthetic data comes from the same formulas as the physics baseline; site layout, terrain and building density are invented (the default centre is an arbitrary demo location).
* Provenance of uploads is **declared by the uploader** and cannot be verified; files containing rows marked `simulated` are rejected as `measured`.
* Real-data ML training needs `bs_latitude/bs_longitude` (to derive distance) and `frequency_mhz`; without them the file can be stored and explored but not used for training.
* Stations imported from CSV only have the parameters present in the file; stations lacking TX power or antenna height are skipped in coverage analysis and reported.

## 10. Installation

Requirements: Python 3.11-3.13 (3.14 may lack wheels for SHAP/numba and XGBoost; the app still runs without SHAP), Node 20+, optionally Docker. PostgreSQL/PostGIS is optional for local use.

**Windows PowerShell (5.x does not support `&&`; use separate lines or `;`):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest
```
**macOS / Linux:**
```bash
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && python -m pytest
```
Frontend: `cd frontend && npm ci` (or `npm install`).

## 11. How to run locally

```powershell
# terminal 1: API on http://127.0.0.1:8000 (Swagger at /docs). Uses SQLite in backend/data/ by default.
cd backend
python -m app.cli seed          # optional: simulated dataset + trained models (a few minutes)
uvicorn app.main:create_app --factory --port 8000

# terminal 2: UI on http://localhost:5173 (proxies /api to :8000)
cd frontend
npm run dev
```
Without `seed`, use the **Datasets** page: log in/register, *Generate simulated dataset*, then *Train*.

**Docker (PostGIS + API + UI):** copy `.env.example` to `.env`, set `CELLUSENSE_SECRET_KEY`, then `docker compose up --build` → UI http://localhost:8080, API docs http://localhost:8000/docs.

**Single container** (for Render and similar): `Dockerfile.render` builds the UI and serves it from the API.

Configuration (environment): `CELLUSENSE_DATABASE_URL` (SQLite or `postgresql://…`), `CELLUSENSE_MODEL_DIR`, `CELLUSENSE_SECRET_KEY`, `CELLUSENSE_CORS_ORIGINS`, `CELLUSENSE_ALLOW_REGISTRATION`, `CELLUSENSE_FRONTEND_DIST`.

### Using it on a phone

The UI is responsive (tested from 320 px wide up): slide-out menu, bottom tab bar, touch-sized controls and 16 px inputs so iPhones do not zoom. Options:

* **Same Wi-Fi as your computer:** run the backend with `uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000`, build the UI (`cd frontend && npm run build`), start the API with `CELLUSENSE_FRONTEND_DIST=../frontend/dist` (PowerShell: `$env:CELLUSENSE_FRONTEND_DIST="../frontend/dist"`), allow port 8000 in the firewall, then open `http://<your-computer-IP>:8000` on the phone.
* **Anyone, anywhere:** deploy the single container (`Dockerfile.render` / `render.yaml`) and share the public URL.
* **Install like an app:** in the phone browser choose *Add to Home Screen* (a web-app manifest is included).

## 12. API documentation

Interactive docs: `/docs` (Swagger) and `/openapi.json`. Errors always use `{"error": {"code", "message", "details"}}` (422 validation / out-of-range, 401/403 auth, 404, 409 conflict or model unavailable).

| Method & path | Purpose |
|---|---|
| `POST /api/predict/signal` | Single-link RSRP: physics + ML (when valid), path loss, model used and why, quality class, calibrated interval, contributing factors |
| `POST /api/predict/coverage` | Best-server grid, summary, weak-area polygon, gaps, station comparison, optional 4G/5G comparison |
| `POST /api/datasets/upload` | Multipart CSV + `provenance` + `source` (+ `validate_only`) *(auth)* |
| `POST /api/datasets/synthetic` | Generate a simulated dataset *(auth)* |
| `GET /api/datasets`, `/{id}`, `/{id}/stats`, `/{id}/stations`, `/{id}/measurements` | Browse datasets |
| `GET /api/models/metrics`, `/api/models/comparison` | Active model summary / full comparison, importance, SHAP, error distribution |
| `POST /api/models/train` *(auth)*, `GET /api/models/jobs/{id}` | Background training with progress |
| `POST /api/network/analyze`, `/api/network/recommend` | Band / height / power what-if and site suggestions |
| `GET /api/reports/predictions/{id}.csv\|.pdf`, `/coverage/{id}.csv\|.pdf\|.html`, `/model.pdf` | Exports |
| `GET /api/dashboard`, `GET /api/health`, `POST /api/auth/register\|login` | Dashboard data, health, auth |

Example:
```bash
curl -X POST localhost:8000/api/predict/signal -H 'content-type: application/json' -d '{
  "user_latitude": 28.62, "user_longitude": 77.23, "bs_latitude": 28.60, "bs_longitude": 77.20,
  "band": "B3", "tx_power_dbm": 46, "antenna_height_m": 40, "antenna_gain_dbi": 17,
  "environment_type": "urban", "building_density": 0.6, "indoor": false }'
```

## 13. Screenshots

| | |
|---|---|
| ![Help & guide](docs/screenshots/help.png) | ![Signal prediction](docs/screenshots/prediction.png) |
| ![Coverage map](docs/screenshots/coverage-map.png) | ![Network planning](docs/screenshots/network-planning.png) |
| ![Mobile](docs/screenshots/mobile.png) | ![Dark theme](docs/screenshots/dashboard-dark.png) |

(Base-map tiles are blank in these captures because they were taken offline; in a normal browser OpenStreetMap tiles load.)

## 14. Testing and verification

`cd backend && python -m pytest` runs the backend tests: propagation (hand-calculated reference values, breakpoint continuity, validity ranges), vectorised-vs-scalar consistency, dataset validation/provenance, ML pipeline (grouped split, reproducibility, no hard-coded metrics), geospatial/optimisation, and API integration (auth, upload, train → predict → explain → reports, error handling). Set `CELLUSENSE_TEST_DB_URL=postgresql://…` to run the API tests on PostgreSQL. The UI was exercised end-to-end in a real browser (register, generate, train, predict, map, analytics, planning, downloads).

Known verification gaps: the **PostGIS** generated-geography columns could not be tested in the build environment (plain PostgreSQL 16 was tested; without the extension the app logs warnings and continues); the 3GPP TR 38.901 formulas were implemented from the specification tables and should be cross-checked against your copy of the standard; model results on real measurements have not been evaluated because none were available.

## 15. Limitations and future improvements

Rural handling is a known weak spot: Okumura-Hata open-area (below 1.5 GHz) is optimistic while TR 38.901 UMa is used as a proxy at higher frequencies, so band comparisons in rural zones mix frequency effects with model differences (the UI says so). Other gaps: no terrain/DEM or clutter data, no interference/SINR, no traffic or capacity, no handover/antenna patterns (isotropic sectors), a single-process in-memory job queue, basic auth without refresh tokens or rate limiting. Ideas: 38.901 RMa, DEM-based diffraction, antenna patterns and tilt, calibration of path-loss exponents to real drive tests, RSRQ/SINR with an interference model, Celery/Redis jobs, tile-based coverage for large areas.

## Contributing

Issues and pull requests are welcome. Keep new radio models behind validity checks, add tests with hand-computed reference values, never present simulated data as measured, and run `python -m pytest` and `npm run build` before opening a PR. Format Python with a 120-column line length.

## License

Educational / portfolio project. Add the licence of your choice before publishing.
