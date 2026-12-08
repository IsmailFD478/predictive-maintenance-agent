-- Schéma de la base de maintenance prédictive (TimescaleDB / PostgreSQL).
-- Exécuté automatiquement au PREMIER démarrage du conteneur (volume vide).
-- Les données de référence (machines, pièces, planning) sont chargées par `python -m db.seed`.

CREATE EXTENSION IF NOT EXISTS timescaledb;

-- ---------------------------------------------------------------------------
-- Référentiel
-- ---------------------------------------------------------------------------
CREATE TABLE machines (
    id            TEXT PRIMARY KEY,
    type          TEXT NOT NULL,
    site          TEXT NOT NULL,
    line          TEXT NOT NULL,
    criticality   TEXT NOT NULL CHECK (criticality IN ('low', 'medium', 'high')),
    install_date  DATE NOT NULL
);

CREATE TABLE spare_parts (
    part_id         TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    machine_type    TEXT NOT NULL,
    failure_modes   TEXT[] NOT NULL,
    stock_qty       INTEGER NOT NULL CHECK (stock_qty >= 0),
    lead_time_days  INTEGER NOT NULL CHECK (lead_time_days >= 0)
);
CREATE INDEX spare_parts_type_idx ON spare_parts (machine_type);

CREATE TABLE production_schedule (
    id          BIGSERIAL PRIMARY KEY,
    machine_id  TEXT NOT NULL REFERENCES machines (id),
    start_time  TIMESTAMPTZ NOT NULL,
    end_time    TIMESTAMPTZ NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('planned', 'idle', 'maintenance')),
    CHECK (end_time > start_time)
);
CREATE INDEX production_schedule_machine_idx ON production_schedule (machine_id, start_time);

-- ---------------------------------------------------------------------------
-- Séries temporelles (hypertables)
-- ---------------------------------------------------------------------------
CREATE TABLE telemetry (
    time           TIMESTAMPTZ NOT NULL,
    machine_id     TEXT NOT NULL REFERENCES machines (id),
    vibration_rms  DOUBLE PRECISION,   -- mm/s ; NULL = valeur manquante / rejetée
    temperature_c  DOUBLE PRECISION,
    current_a      DOUBLE PRECISION,
    rpm            DOUBLE PRECISION,
    UNIQUE (machine_id, time)          -- dédoublonnage des messages MQTT
);
SELECT create_hypertable('telemetry', 'time');

CREATE TABLE features (
    time          TIMESTAMPTZ NOT NULL,
    machine_id    TEXT NOT NULL REFERENCES machines (id),
    window_size   TEXT NOT NULL,       -- ex. '1min', '10min' ("window" est un mot réservé SQL)
    feature_name  TEXT NOT NULL,
    value         DOUBLE PRECISION,
    UNIQUE (machine_id, window_size, feature_name, time)
);
SELECT create_hypertable('features', 'time');

CREATE TABLE rul_predictions (
    time           TIMESTAMPTZ NOT NULL,
    machine_id     TEXT NOT NULL REFERENCES machines (id),
    rul_hours      DOUBLE PRECISION NOT NULL CHECK (rul_hours >= 0),
    ci_low         DOUBLE PRECISION NOT NULL,
    ci_high        DOUBLE PRECISION NOT NULL,
    model_version  TEXT NOT NULL,
    CHECK (ci_low <= rul_hours AND rul_hours <= ci_high)
);
SELECT create_hypertable('rul_predictions', 'time');
CREATE INDEX rul_predictions_machine_idx ON rul_predictions (machine_id, time DESC);

-- ---------------------------------------------------------------------------
-- Événements et décisions
-- ---------------------------------------------------------------------------
CREATE TABLE anomalies (
    id                BIGSERIAL PRIMARY KEY,
    time              TIMESTAMPTZ NOT NULL,
    machine_id        TEXT NOT NULL REFERENCES machines (id),
    score             DOUBLE PRECISION NOT NULL,
    severity          TEXT NOT NULL CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    top_contributors  JSONB NOT NULL DEFAULT '[]'::jsonb,
    model_version     TEXT
);
CREATE INDEX anomalies_machine_idx ON anomalies (machine_id, time DESC);

CREATE TABLE work_orders (
    id            BIGSERIAL PRIMARY KEY,
    machine_id    TEXT NOT NULL REFERENCES machines (id),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    priority      TEXT NOT NULL CHECK (priority IN ('low', 'medium', 'high', 'urgent')),
    window_start  TIMESTAMPTZ NOT NULL,
    window_end    TIMESTAMPTZ NOT NULL,
    diagnosis     TEXT NOT NULL,
    parts         JSONB NOT NULL DEFAULT '[]'::jsonb,
    gmao_ref      TEXT,
    status        TEXT NOT NULL DEFAULT 'draft'
                  CHECK (status IN ('draft', 'pending_approval', 'created', 'rejected', 'done')),
    CHECK (window_end > window_start)
);
CREATE INDEX work_orders_machine_idx ON work_orders (machine_id, created_at DESC);
