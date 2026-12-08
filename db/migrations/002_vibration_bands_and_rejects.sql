-- Jalon 2 : bandes vibratoires et traçabilité des rejets d'ingestion.
-- Idempotent : peut être rejoué sans effet (appliqué par `python -m db.migrate`).

-- Énergie vibratoire à la fréquence de rotation (1×) et en haute fréquence (mm/s RMS).
-- Permettent de distinguer un balourd (1× ↑) d'un défaut de roulement (HF ↑).
ALTER TABLE telemetry ADD COLUMN IF NOT EXISTS vib_1x DOUBLE PRECISION;
ALTER TABLE telemetry ADD COLUMN IF NOT EXISTS vib_hf DOUBLE PRECISION;

-- Messages rejetés (entiers ou partiellement) par le service d'ingestion.
CREATE TABLE IF NOT EXISTS ingestion_rejects (
    id           BIGSERIAL PRIMARY KEY,
    received_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    machine_id   TEXT,                 -- NULL si illisible
    msg_time     TIMESTAMPTZ,          -- horodatage annoncé par le message, s'il est lisible
    topic        TEXT NOT NULL,
    reason       TEXT NOT NULL,        -- malformed_json, schema, unknown_machine, out_of_bounds…
    detail       JSONB NOT NULL DEFAULT '{}'::jsonb,
    payload      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ingestion_rejects_reason_idx ON ingestion_rejects (reason, received_at DESC);
