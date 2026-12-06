-- CelluSense AI schema (PostgreSQL 15+ with PostGIS). Mirrors app/db/models.py (checked by tests/test_api.py).
-- The application creates these tables itself on start-up (SQLAlchemy create_all) and then adds the
-- generated geography columns / GiST indexes in the "PostGIS layer" section. This file is provided for DBAs
-- and for provisioning the database manually.
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE users (
    id            BIGSERIAL PRIMARY KEY,
    email         VARCHAR(254) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          VARCHAR(16) NOT NULL DEFAULT 'analyst' CHECK (role IN ('admin', 'analyst', 'viewer')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE datasets (
    id                BIGSERIAL PRIMARY KEY,
    name              VARCHAR(200) NOT NULL UNIQUE,
    provenance        VARCHAR(32) NOT NULL CHECK (provenance IN ('measured', 'simulated', 'imported_third_party')),
    source            TEXT NOT NULL,                 -- mandatory data provenance description
    description       TEXT,
    row_count         INTEGER NOT NULL DEFAULT 0,
    validation_report JSONB,
    uploaded_by       BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE base_stations (
    id               BIGSERIAL PRIMARY KEY,
    dataset_id       BIGINT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    external_cell_id VARCHAR(100),
    technology       VARCHAR(8) NOT NULL,
    band             VARCHAR(16),
    frequency_mhz    DOUBLE PRECISION NOT NULL,
    bandwidth_mhz    DOUBLE PRECISION,
    scs_khz          INTEGER,
    tx_power_dbm     DOUBLE PRECISION,
    antenna_height_m DOUBLE PRECISION,
    antenna_gain_dbi DOUBLE PRECISION,
    environment_type VARCHAR(16),
    latitude         DOUBLE PRECISION NOT NULL,
    longitude        DOUBLE PRECISION NOT NULL,
    is_simulated     BOOLEAN NOT NULL DEFAULT TRUE,
    notes            TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_bs_coords CHECK (latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180),
    CONSTRAINT uq_bs_dataset_cell UNIQUE (dataset_id, external_cell_id)
);
CREATE INDEX idx_base_stations_dataset ON base_stations (dataset_id);
CREATE INDEX idx_base_stations_latlon ON base_stations (latitude, longitude);

CREATE TABLE measurements (
    id                  BIGSERIAL PRIMARY KEY,
    dataset_id          BIGINT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    cell_id             VARCHAR(100),
    latitude            DOUBLE PRECISION NOT NULL,
    longitude           DOUBLE PRECISION NOT NULL,
    bs_latitude         DOUBLE PRECISION,
    bs_longitude        DOUBLE PRECISION,
    distance_km         DOUBLE PRECISION,
    spatial_cell_id     VARCHAR(40) NOT NULL,        -- 500 m grid square, used for group-based validation
    measured_at         TIMESTAMPTZ,
    technology          VARCHAR(8),
    band                VARCHAR(16),
    frequency_mhz       DOUBLE PRECISION,
    tx_power_dbm        DOUBLE PRECISION,
    antenna_height_m    DOUBLE PRECISION,
    antenna_gain_dbi    DOUBLE PRECISION,
    base_station_height DOUBLE PRECISION,
    building_density    DOUBLE PRECISION,
    indoor_outdoor      VARCHAR(8),
    environment_type    VARCHAR(16),
    terrain_category    VARCHAR(16),
    obstruction_loss_db DOUBLE PRECISION,
    rsrp_dbm            DOUBLE PRECISION,
    rsrq_db             DOUBLE PRECISION,
    sinr_db             DOUBLE PRECISION,
    rssi_dbm            DOUBLE PRECISION,
    baseline_rsrp_dbm   DOUBLE PRECISION,
    propagation_model   VARCHAR(32),
    CONSTRAINT ck_meas_coords CHECK (latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180),
    CONSTRAINT ck_meas_rsrp CHECK (rsrp_dbm IS NULL OR rsrp_dbm BETWEEN -140 AND -44)
);
CREATE INDEX idx_measurements_dataset ON measurements (dataset_id);
CREATE INDEX idx_measurements_spatial_cell ON measurements (spatial_cell_id);
CREATE INDEX idx_measurements_latlon ON measurements (latitude, longitude);

CREATE TABLE model_versions (
    id                    BIGSERIAL PRIMARY KEY,
    name                  VARCHAR(100) NOT NULL,
    algorithm             VARCHAR(40) NOT NULL,
    version               VARCHAR(16) NOT NULL,
    target                VARCHAR(32) NOT NULL DEFAULT 'rsrp_dbm',
    trained_on_dataset_id BIGINT REFERENCES datasets(id) ON DELETE SET NULL,
    trained_on_provenance VARCHAR(64) NOT NULL,
    hyperparameters       JSONB NOT NULL DEFAULT '{}',
    metrics               JSONB NOT NULL DEFAULT '{}',   -- written only by the training pipeline
    validation_scheme     TEXT NOT NULL,
    random_seed           INTEGER,
    artifact_path         TEXT NOT NULL,
    is_active             BOOLEAN NOT NULL DEFAULT FALSE,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_model_name_version UNIQUE (name, version)
);

CREATE TABLE prediction_history (
    id                 BIGSERIAL PRIMARY KEY,
    user_id            BIGINT REFERENCES users(id) ON DELETE SET NULL,
    model_version_id   BIGINT REFERENCES model_versions(id) ON DELETE SET NULL,
    request            JSONB NOT NULL,
    user_latitude      DOUBLE PRECISION NOT NULL,
    user_longitude     DOUBLE PRECISION NOT NULL,
    bs_latitude        DOUBLE PRECISION NOT NULL,
    bs_longitude       DOUBLE PRECISION NOT NULL,
    predicted_rsrp_dbm DOUBLE PRECISION NOT NULL,
    path_loss_db       DOUBLE PRECISION,
    propagation_model  VARCHAR(32),
    primary_method     VARCHAR(16) NOT NULL,
    result             JSONB NOT NULL,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_prediction_history_user ON prediction_history (user_id, created_at);

CREATE TABLE coverage_analysis (
    id                 BIGSERIAL PRIMARY KEY,
    user_id            BIGINT REFERENCES users(id) ON DELETE SET NULL,
    model_version_id   BIGINT REFERENCES model_versions(id) ON DELETE SET NULL,
    dataset_id         BIGINT REFERENCES datasets(id) ON DELETE SET NULL,
    kind               VARCHAR(16) NOT NULL DEFAULT 'coverage',   -- coverage | analysis | recommendation
    method             VARCHAR(16) NOT NULL DEFAULT 'physics',
    parameters         JSONB NOT NULL DEFAULT '{}',
    weak_threshold_dbm DOUBLE PRECISION NOT NULL DEFAULT -100,
    grid_resolution_m  DOUBLE PRECISION,
    summary            JSONB NOT NULL DEFAULT '{}',
    grid               JSONB,
    weak_area_geojson  JSONB,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_coverage_dataset ON coverage_analysis (dataset_id);

-- ---------------------------------------------------------------------------------------------
-- PostGIS layer (applied automatically by app/db/session.py when running on PostgreSQL)
-- ---------------------------------------------------------------------------------------------
ALTER TABLE base_stations ADD COLUMN IF NOT EXISTS location geography(Point,4326) GENERATED ALWAYS AS
    (ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography) STORED;
ALTER TABLE measurements ADD COLUMN IF NOT EXISTS location geography(Point,4326) GENERATED ALWAYS AS
    (ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)::geography) STORED;
ALTER TABLE prediction_history ADD COLUMN IF NOT EXISTS user_location geography(Point,4326) GENERATED ALWAYS AS
    (ST_SetSRID(ST_MakePoint(user_longitude, user_latitude), 4326)::geography) STORED;
ALTER TABLE prediction_history ADD COLUMN IF NOT EXISTS bs_location geography(Point,4326) GENERATED ALWAYS AS
    (ST_SetSRID(ST_MakePoint(bs_longitude, bs_latitude), 4326)::geography) STORED;
CREATE INDEX IF NOT EXISTS idx_base_stations_location ON base_stations USING GIST (location);
CREATE INDEX IF NOT EXISTS idx_measurements_location ON measurements USING GIST (location);
CREATE UNIQUE INDEX IF NOT EXISTS uq_model_versions_active_per_target ON model_versions (target) WHERE is_active;
