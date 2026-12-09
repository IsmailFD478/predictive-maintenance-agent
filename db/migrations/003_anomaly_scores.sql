-- Jalon 3 : scores d'anomalie par fenêtre et typage des alertes.
-- Idempotent (appliqué par `python -m db.migrate`).

-- Un score par machine et par fenêtre (toutes les 10 min) : courbes Grafana, audit.
CREATE TABLE IF NOT EXISTS anomaly_scores (
    time           TIMESTAMPTZ NOT NULL,       -- fin de la fenêtre d'1 h
    machine_id     TEXT NOT NULL REFERENCES machines (id),
    model_version  TEXT NOT NULL,
    score          DOUBLE PRECISION,           -- NULL : fenêtre non évaluable (capteurs absents)
    smoothed       DOUBLE PRECISION,
    threshold      DOUBLE PRECISION NOT NULL,
    alarm          BOOLEAN NOT NULL,
    severity       TEXT,
    dq_issue       TEXT NOT NULL DEFAULT '',
    scored_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (machine_id, time)
);
SELECT create_hypertable('anomaly_scores', 'time', if_not_exists => TRUE);

-- 'machine' : comportement anormal de la machine ; 'data_quality' : défaut de capteur.
ALTER TABLE anomalies ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT 'machine';
ALTER TABLE anomalies ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();
-- Un événement par (machine, instant, type, sévérité) : le scorer peut repasser sans doublon.
CREATE UNIQUE INDEX IF NOT EXISTS anomalies_event_uq ON anomalies (machine_id, time, kind, severity);
