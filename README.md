# Cloud Platform

An independent multi-cloud infrastructure control-plane project. This repository is separate from HUBLY.

## Current status

This first deployable foundation provides a FastAPI control-plane shell, health checks, API documentation, and explicit capability reporting.

**Important:** compute provisioning, customer billing, and real infrastructure are not enabled. The API does not create virtual machines. A real provider contract, credentials, adapter implementation, and operational controls are required before offering infrastructure to customers.

## Deploy

The repository is configured for Vercel's Python runtime.

- Entry point: `app.py`
- Dependencies: `requirements.txt`
- Routing/build configuration: `vercel.json`

Connect this repository to the dedicated Cloud Platform Vercel team and deploy the production branch.

## Endpoints

- `GET /` service information
- `GET /health` health check
- `GET /docs` interactive OpenAPI documentation
- `GET /v1/status` control-plane and provider status
- `GET /v1/capabilities` enabled and unavailable capabilities
- `GET /v1/providers` verified provider integrations (empty initially)
- `GET /v1/compute/availability` returns HTTP 503 until a real provider is configured

## Database foundation

- PostgreSQL schema: `migrations/001_control_plane.sql`
- Design notes: `docs/CONTROL_PLANE.md`
- Includes organization memberships, projects, provider connection metadata, cloud resources, durable provisioning jobs, usage events, audit events, and idempotency records.
- Provider credentials are not stored in the database schema; only an opaque secret-manager reference is supported.
- The migration has been committed but has **not** been applied because no PostgreSQL database is connected yet.

## Architecture direction

1. API/control plane
2. PostgreSQL for durable tenancy, resource and operation state
3. Durable queue and separate worker service
4. Provider adapters with explicit capability contracts
5. Metering, audit trail and billing ledger
6. Authentication, authorization, quotas and abuse controls

Vercel is suitable for the dashboard and request/response API layer, not a permanently running provisioning worker. The worker will be deployed separately on an appropriate host.

## Security

Never commit provider credentials, database passwords, signing keys, or API tokens. Configure secrets through the hosting provider's encrypted environment-variable interface.
