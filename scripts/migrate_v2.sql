-- GhostOps V2 migration (additive, idempotent).
-- Run inside the running postgres container, e.g.:
--   docker compose -f docker-compose.prod.yml exec -T postgres \
--     psql -U ghostops ghostops < scripts/migrate_v2.sql
-- Safe on the existing VPS database: no data is deleted or rewritten;
-- the previous application version ignores the new columns/tables.

-- V2: AI enrichment queue ------------------------------------------------
CREATE TABLE IF NOT EXISTS diagnosis_jobs (
    id                 UUID PRIMARY KEY,
    org_id             UUID NOT NULL,
    incident_id        UUID NOT NULL,
    status             VARCHAR(20) NOT NULL DEFAULT 'pending',
    attempts           INTEGER NOT NULL DEFAULT 0,
    max_attempts       INTEGER NOT NULL DEFAULT 3,
    lease_expires_at   TIMESTAMPTZ,
    claimed_by         VARCHAR(100),
    claimed_at         TIMESTAMPTZ,
    finished_at        TIMESTAMPTZ,
    error              TEXT,
    evidence_snapshot  JSONB NOT NULL DEFAULT '[]',
    engine             VARCHAR(30),
    model              VARCHAR(100),
    inference_ms       INTEGER,
    fallback_reason    VARCHAR(200),
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_dj_claim ON diagnosis_jobs (status, created_at);
CREATE INDEX IF NOT EXISTS ix_dj_incident ON diagnosis_jobs (incident_id);
CREATE INDEX IF NOT EXISTS ix_dj_org ON diagnosis_jobs (org_id);

-- V2: diagnosis attribution ----------------------------------------------
ALTER TABLE diagnoses ADD COLUMN IF NOT EXISTS provisional BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE diagnoses ADD COLUMN IF NOT EXISTS fallback_reason VARCHAR(200);
ALTER TABLE diagnoses ADD COLUMN IF NOT EXISTS inference_ms INTEGER;

-- V2: incident resolution attribution -------------------------------------
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS resolution_mode VARCHAR(20);
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS resolved_by VARCHAR(64);

-- V2: service container telemetry -----------------------------------------
ALTER TABLE services ADD COLUMN IF NOT EXISTS cpu_percent DOUBLE PRECISION;
ALTER TABLE services ADD COLUMN IF NOT EXISTS telemetry_state VARCHAR(20);

-- UUID format note: application writes UUID hex UUIDs; existing tables
-- use SQLAlchemy's native UUID handling, verified compatible on Postgres.
