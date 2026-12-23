-- Cloud Platform control-plane foundation
-- PostgreSQL 15+. This migration creates metadata only; it does not provision infrastructure.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 2 AND 120),
    slug TEXT NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9][a-z0-9-]{1,62}$'),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','closed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE organization_memberships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    auth_subject TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('owner','admin','developer','billing_viewer','viewer')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('invited','active','suspended')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, auth_subject)
);
CREATE INDEX memberships_subject_idx ON organization_memberships(auth_subject, status);

CREATE TABLE projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 2 AND 120),
    slug TEXT NOT NULL CHECK (slug ~ '^[a-z0-9][a-z0-9-]{1,62}$'),
    environment TEXT NOT NULL DEFAULT 'production' CHECK (environment IN ('production','staging','development')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','archived')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, slug),
    UNIQUE (id, organization_id)
);
CREATE INDEX projects_org_created_idx ON projects(organization_id, created_at DESC);

-- Credentials must live in a dedicated secret manager. secret_ref is only an opaque pointer.
CREATE TABLE provider_connections (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    provider_code TEXT NOT NULL,
    display_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending_validation'
        CHECK (status IN ('pending_validation','active','degraded','disabled','invalid')),
    secret_ref TEXT,
    capabilities JSONB NOT NULL DEFAULT '{}'::jsonb,
    validated_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (id, organization_id)
);
CREATE INDEX provider_connections_org_idx ON provider_connections(organization_id, status);

CREATE TABLE cloud_resources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL,
    project_id UUID NOT NULL,
    provider_connection_id UUID,
    provider_resource_id TEXT,
    resource_type TEXT NOT NULL CHECK (resource_type IN ('compute_instance','volume','network','snapshot','object_bucket')),
    name TEXT NOT NULL,
    region TEXT,
    plan_code TEXT,
    lifecycle_state TEXT NOT NULL DEFAULT 'requested'
        CHECK (lifecycle_state IN ('requested','queued','provisioning','active','stopping','stopped','deleting','deleted','failed','unknown')),
    configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE CASCADE,
    FOREIGN KEY (provider_connection_id, organization_id) REFERENCES provider_connections(id, organization_id),
    UNIQUE (id, organization_id)
);
CREATE INDEX cloud_resources_project_idx ON cloud_resources(project_id, created_at DESC);
CREATE INDEX cloud_resources_org_state_idx ON cloud_resources(organization_id, lifecycle_state);

CREATE TABLE provisioning_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL,
    project_id UUID NOT NULL,
    resource_id UUID,
    operation TEXT NOT NULL CHECK (operation IN ('create','start','stop','restart','delete','resize')),
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','running','succeeded','failed','cancelled','retrying')),
    idempotency_key TEXT NOT NULL,
    request_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    result_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    error_code TEXT,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE CASCADE,
    FOREIGN KEY (resource_id, organization_id) REFERENCES cloud_resources(id, organization_id),
    UNIQUE (organization_id, idempotency_key)
);
CREATE INDEX provisioning_jobs_queue_idx ON provisioning_jobs(status, available_at, created_at)
    WHERE status IN ('queued','retrying');
CREATE INDEX provisioning_jobs_org_idx ON provisioning_jobs(organization_id, created_at DESC);

CREATE TABLE usage_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL,
    project_id UUID NOT NULL,
    resource_id UUID,
    source TEXT NOT NULL,
    metric TEXT NOT NULL,
    quantity NUMERIC(24,8) NOT NULL CHECK (quantity >= 0),
    unit TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    dimensions JSONB NOT NULL DEFAULT '{}'::jsonb,
    FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE CASCADE,
    FOREIGN KEY (resource_id, organization_id) REFERENCES cloud_resources(id, organization_id)
);
CREATE INDEX usage_events_org_time_idx ON usage_events(organization_id, observed_at DESC);
CREATE INDEX usage_events_project_metric_idx ON usage_events(project_id, metric, observed_at DESC);

CREATE TABLE audit_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    actor_subject TEXT,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id UUID,
    request_id TEXT,
    source_ip INET,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX audit_events_org_time_idx ON audit_events(organization_id, created_at DESC);

CREATE TABLE idempotency_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    idempotency_key TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    response_status INTEGER,
    response_body JSONB,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, idempotency_key)
);
CREATE INDEX idempotency_expiry_idx ON idempotency_records(expires_at);
