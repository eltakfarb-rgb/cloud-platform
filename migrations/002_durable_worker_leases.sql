-- Durable worker leasing and retry metadata. Additive migration; no provider calls are made.
ALTER TABLE provisioning_jobs
    ADD COLUMN IF NOT EXISTS max_attempts INTEGER NOT NULL DEFAULT 8,
    ADD COLUMN IF NOT EXISTS claimed_by TEXT,
    ADD COLUMN IF NOT EXISTS lease_expires_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS worker_heartbeat_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS last_attempt_at TIMESTAMPTZ;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'provisioning_jobs_max_attempts_positive'
    ) THEN
        ALTER TABLE provisioning_jobs
            ADD CONSTRAINT provisioning_jobs_max_attempts_positive
            CHECK (max_attempts BETWEEN 1 AND 100);
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'provisioning_jobs_lease_owner_pair'
    ) THEN
        ALTER TABLE provisioning_jobs
            ADD CONSTRAINT provisioning_jobs_lease_owner_pair
            CHECK ((claimed_by IS NULL) = (lease_expires_at IS NULL));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS provisioning_jobs_lease_expiry_idx
    ON provisioning_jobs(lease_expires_at)
    WHERE status = 'running';

CREATE INDEX IF NOT EXISTS provisioning_jobs_project_created_idx
    ON provisioning_jobs(project_id, created_at DESC);
