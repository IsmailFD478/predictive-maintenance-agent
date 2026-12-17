-- Chaîne SCANIA Component X (données réelles) dans l'infrastructure commune.
-- Les pas de temps SCANIA sont anonymisés : ils ne sont JAMAIS convertis en heures.
-- received_at / scored_at sont des horodatages techniques (moment de l'ingestion ou du calcul).

-- Parc rejoué : véhicules de développement uniquement (jamais les véhicules réservés).
CREATE TABLE IF NOT EXISTS scania_vehicles (
    vehicle_id      INTEGER PRIMARY KEY,
    source          TEXT NOT NULL,          -- demo (jeu figé d'Asmaa) ou development
    category        TEXT,                   -- catégorie du jeu de démonstration, si connue
    specifications  JSONB NOT NULL DEFAULT '{}'::jsonb,
    registered_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Relevés opérationnels reçus par MQTT (105 compteurs et histogrammes anonymisés).
CREATE TABLE IF NOT EXISTS scania_readouts (
    vehicle_id   INTEGER NOT NULL,
    time_step    DOUBLE PRECISION NOT NULL CHECK (time_step >= 0),
    received_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    missing      INTEGER NOT NULL,          -- nombre de capteurs absents dans ce relevé
    sensor_values JSONB NOT NULL,           -- {"171_0": 1234.0, ...} ; null = valeur absente
    PRIMARY KEY (vehicle_id, time_step)
);

-- Score de risque C1 après chaque relevé, avec son explication SHAP.
CREATE TABLE IF NOT EXISTS scania_risk (
    vehicle_id      INTEGER NOT NULL,
    time_step       DOUBLE PRECISION NOT NULL,
    scored_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    risk_score      DOUBLE PRECISION NOT NULL,   -- score non calibré, PAS une probabilité
    threshold       DOUBLE PRECISION NOT NULL,
    alert           BOOLEAN NOT NULL,
    data_incomplete BOOLEAN NOT NULL,
    readouts_used   INTEGER NOT NULL,
    model_name      TEXT NOT NULL,
    model_version   TEXT NOT NULL,
    model_sha256    TEXT NOT NULL,
    factors         JSONB NOT NULL DEFAULT '[]'::jsonb,  -- principaux facteurs SHAP
    families        JSONB NOT NULL DEFAULT '[]'::jsonb,  -- contributions agrégées par famille
    PRIMARY KEY (vehicle_id, time_step, model_name, model_version)
);
CREATE INDEX IF NOT EXISTS scania_risk_latest_idx ON scania_risk (vehicle_id, time_step DESC);

-- Propositions de l'agent (copie de suivi ; la GMAO simulée reste la référence).
CREATE TABLE IF NOT EXISTS scania_proposals (
    draft_id     TEXT PRIMARY KEY,
    vehicle_id   INTEGER NOT NULL,
    time_step    DOUBLE PRECISION NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    action       TEXT NOT NULL,          -- INSPECTION_REVIEW, DATA_REVIEW, MONITOR
    priority     TEXT NOT NULL,
    risk_score   DOUBLE PRECISION NOT NULL,
    slot_start   TIMESTAMPTZ,
    slot_end     TIMESTAMPTZ,
    plan_status  TEXT NOT NULL,
    status       TEXT NOT NULL,          -- PENDING_HUMAN_APPROVAL, APPROVED
    order_id     TEXT,
    approver     TEXT,
    approved_at  TIMESTAMPTZ,
    diagnosis    JSONB NOT NULL DEFAULT '{}'::jsonb,
    trace        JSONB NOT NULL DEFAULT '[]'::jsonb
);
CREATE INDEX IF NOT EXISTS scania_proposals_vehicle_idx ON scania_proposals (vehicle_id, time_step DESC);

-- Notifications émises par l'agent (canal « journal » : visibles dans Grafana).
CREATE TABLE IF NOT EXISTS notifications (
    id          BIGSERIAL PRIMARY KEY,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    channel     TEXT NOT NULL,
    subject     TEXT NOT NULL,
    message     TEXT NOT NULL,
    ref         TEXT
);

-- Les rejets SCANIA réutilisent ingestion_rejects (machine_id = identifiant du véhicule).

-- État du parc : dernier score de chaque véhicule et dernière proposition de l'agent.
CREATE OR REPLACE VIEW scania_fleet_status AS
SELECT v.vehicle_id,
       v.source,
       v.category,
       (SELECT count(*) FROM scania_readouts r WHERE r.vehicle_id = v.vehicle_id) AS readouts,
       s.time_step AS last_time_step,
       round(s.risk_score::numeric, 4) AS risk_score,
       round(s.threshold::numeric, 4) AS threshold,
       s.alert,
       s.data_incomplete,
       s.factors -> 0 ->> 'label' AS main_factor,
       p.action AS proposal_action,
       p.priority AS proposal_priority,
       p.status AS proposal_status,
       p.slot_start
FROM scania_vehicles v
LEFT JOIN LATERAL (
    SELECT * FROM scania_risk s WHERE s.vehicle_id = v.vehicle_id
    ORDER BY s.time_step DESC LIMIT 1
) s ON TRUE
LEFT JOIN LATERAL (
    SELECT * FROM scania_proposals p WHERE p.vehicle_id = v.vehicle_id
    ORDER BY p.created_at DESC LIMIT 1
) p ON TRUE;
