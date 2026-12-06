# CelluSense AI


<div align="center">

# 📡 CelluSense AI
### AI-Powered 4G & 5G Signal Prediction and Network Coverage Analysis

**Predict Signal Strength | Visualize Network Coverage | Optimize Network Planning**

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Machine Learning](https://img.shields.io/badge/Machine%20Learning-FF9800?style=for-the-badge)

</div>

---

## 🚀 About The Project

**CelluSense AI** is an AI-powered telecom analytics platform designed to predict cellular signal strength, analyze 4G LTE and 5G NR coverage, and support intelligent network planning.

The platform combines radio frequency (RF) propagation models, machine learning algorithms, geospatial analysis, and interactive visualization to estimate Reference Signal Received Power (RSRP) at different geographical locations.

It helps users understand signal quality, identify weak coverage areas, compare network scenarios, and explore possible improvements in cellular network deployment.

## 🎯 Problem Statement

Network coverage planning is an important challenge in modern telecommunications.

Traditional propagation models provide theoretical signal estimates, while real-world cellular coverage is influenced by several factors, including:

- Distance between the user and base station.
- Transmission power and antenna height.
- Operating frequency and bandwidth.
- Building density and environmental conditions.
- Indoor and outdoor signal penetration.
- Obstacles and propagation losses.

CelluSense AI addresses these challenges by integrating physics-based propagation models with machine learning and geospatial analysis.

## 💡 Key Features

### 📶 1. Intelligent Signal Prediction
- Predict RSRP (Reference Signal Received Power).
- Estimate cellular signal quality at a given location.
- Analyze the impact of transmission power, frequency, and antenna parameters.
- Combine physics-based models with ML predictions when applicable.

### 🗺️ 2. Interactive Coverage Mapping
- Generate geographical signal coverage maps.
- Identify weak-signal areas.
- Visualize base-station coverage.
- Compare 4G LTE and 5G NR scenarios.
- Generate coverage grids and weak-area polygons.

### 🤖 3. Machine Learning Models
Implemented and evaluated multiple regression algorithms:

- Linear Regression
- Random Forest Regressor
- Gradient Boosting Regressor
- XGBoost Regressor

Model performance is evaluated using:
- Mean Absolute Error (MAE)
- Root Mean Squared Error (RMSE)
- R² Score

### 📡 4. Radio Propagation Models

Implemented important RF propagation models:

- Free Space Path Loss (FSPL)
- Log-Distance Path Loss Model
- Okumura-Hata Model
- COST-231 Hata Model
- 3GPP TR 38.901 (UMa and UMi)

These models estimate path loss under different propagation conditions.

### 📊 5. Network Planning & Optimization
- Identify potential weak coverage areas.
- Analyze changes in transmission power.
- Evaluate antenna-height variations.
- Compare frequency bands.
- Explore potential base-station placement suggestions.

### 📂 6. Dataset Management
- Generate synthetic telecom datasets.
- Upload custom CSV datasets.
- Validate missing values and outliers.
- Perform exploratory data analysis.
- Track dataset provenance.

### 📈 7. Model Explainability
- Feature importance analysis.
- SHAP-based explanations.
- Prediction error visualization.
- Prediction uncertainty intervals.

### 📄 8. Reports & Analytics
- Generate prediction reports.
- Export coverage analysis.
- Download CSV, PDF, and HTML reports.
- Interactive analytics dashboard.

---

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Programming Languages | Python, TypeScript, JavaScript |
| Frontend | React.js, Tailwind CSS, Vite |
| Backend | FastAPI, Pydantic, SQLAlchemy |
| Machine Learning | Scikit-learn, XGBoost, SHAP |
| Data Processing | Pandas, NumPy, SciPy |
| Geospatial Analysis | GeoPandas, Shapely, PyProj, Folium |
| Visualization | Plotly, Leaflet, Matplotlib |
| Database | PostgreSQL, PostGIS, SQLite |
| Testing | Pytest |
| Deployment | Docker, Docker Compose |

---

## 🏗️ System Architecture

```text
             USER
               |
               v
       React Dashboard
       (TypeScript + Tailwind)
               |
               v
          REST API
            FastAPI
               |
       +-------+--------+
       |       |        |
       v       v        v
   RF Engine   ML    Geospatial
   Propagation Pipeline  Engine
       |       |        |
       +-------+--------+
               |
               v
       Network Optimization
               |
               v
       PostgreSQL + PostGIS
               |
               v
       Prediction & Coverage
          Visualization
```

## 🧮 Radio Frequency Concepts Used

### 1. Free Space Path Loss (FSPL)

FSPL estimates signal power loss during propagation through free space.

Formula:

`FSPL = 32.45 + 20log10(d) + 20log10(f)`

Where:
- d = Distance in kilometers
- f = Frequency in MHz

### 2. RSRP (Reference Signal Received Power)

RSRP represents the received power of reference signals in LTE and NR networks.

It is an important measurement used to understand cellular signal coverage and quality.

### 3. Path Loss

Path loss represents the reduction in signal power as radio waves travel from a transmitter to a receiver.

### 4. Antenna Parameters

The platform considers:
- Transmission power.
- Antenna height.
- Antenna gain.
- Operating frequency.
- Environmental losses.

---

## 🤖 Machine Learning Workflow

```text
Dataset Generation / CSV Upload
             |
             v
       Data Validation
             |
             v
     Data Preprocessing
             |
             v
     Feature Engineering
             |
             v
    Geographic Data Split
             |
             v
      Model Training
             |
             v
     Model Evaluation
             |
             v
      Best Model Selection
             |
             v
      RSRP Prediction
             |
             v
      Dashboard Visualization
```

The ML pipeline uses geographic grouping during training and validation to reduce spatial data leakage.

**Important:** The built-in dataset is simulated using propagation formulas and random shadow fading. Therefore, model evaluation scores represent performance on simulated data, not verified real-world cellular network accuracy. Real measurement data is needed for real-world validation.

---

## 📁 Project Structure

```text
CelluSense-AI/
│
├── backend/
│   ├── app/
│   ├── data/
│   ├── requirements.txt
│   └── tests/
│
├── frontend/
│   ├── src/
│   ├── public/
│   └── package.json
│
├── docs/
│   ├── screenshots/
│   └── ARCHITECTURE.md
│
├── Dockerfile.render
├── docker-compose.yml
├── render.yaml
└── README.md
```

---

## ⚙️ Installation & Setup

### Prerequisites

- Python 3.11+
- Node.js 20+
- npm
- Git

### Step 1: Clone Repository

```bash
git clone https://github.com/kajal2304069/cellusense-ai.git

cd cellusense-ai
```

### Step 2: Setup Backend

```bash
cd backend

python -m venv .venv
```

Activate virtual environment on Windows:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

### Step 3: Start Backend

Optionally generate a simulated dataset:

```bash
python -m app.cli seed
```

Start FastAPI:

```bash
uvicorn app.main:create_app --factory --port 8000
```

Backend runs at:

`http://127.0.0.1:8000`

API Documentation:

`http://127.0.0.1:8000/docs`

### Step 4: Setup Frontend

Open another terminal:

```bash
cd frontend

npm install

npm run dev
```

Frontend runs at:

`http://localhost:5173`

---

## 🔌 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/predict/signal` | Predict cellular signal strength |
| POST | `/api/predict/coverage` | Generate coverage analysis |
| POST | `/api/datasets/upload` | Upload telecom dataset |
| POST | `/api/datasets/synthetic` | Generate synthetic dataset |
| GET | `/api/datasets` | Retrieve datasets |
| GET | `/api/models/metrics` | View model performance |
| GET | `/api/models/comparison` | Compare ML models |
| POST | `/api/models/train` | Train ML models |
| POST | `/api/network/analyze` | Analyze network scenarios |
| POST | `/api/network/recommend` | Generate site recommendations |

---

## 🌍 Real-World Applications

CelluSense AI demonstrates concepts useful in:

- 4G LTE and 5G network coverage analysis.
- RF propagation and path-loss estimation.
- Cellular network planning.
- Base-station deployment studies.
- Signal-strength analysis.
- Antenna parameter optimization.
- Telecom engineering education and research.

**Note:** This is an educational and portfolio-oriented project, not a replacement for commercial RF-planning software. It currently does not model terrain diffraction, interference, SINR, traffic, or drive-test calibration.

## 🔮 Future Enhancements

- Integration of real-world telecom drive-test datasets.
- Advanced terrain and building-aware propagation.
- More 5G propagation scenarios.
- Interference and SINR estimation.
- Antenna radiation patterns and tilt optimization.
- Advanced network optimization algorithms.
- Improved real-time coverage analytics.

## 👩‍💻 Author

**Kajal Singh**

B.Tech | Electronics & Communication Engineering

Interested in Software Development, Artificial Intelligence, Machine Learning, Telecommunications, and VLSI Technologies.

GitHub: [@kajal2304069](https://github.com/kajal2304069)

---

<div align="center">

### 📡 CelluSense AI
**Bridging Telecommunications, Machine Learning & Intelligent Network Planning.**

⭐ If you find this project interesting, consider giving it a star!

</div>
