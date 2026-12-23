# Cloud Platform

An independent multi-cloud infrastructure control plane. This repository is separate from HUBLY.

## Current status

The API provides health and capability reporting, PostgreSQL-backed tenant/project management, and Neon Managed Auth JWT verification. Tenant endpoints require a valid Bearer token and enforce organization membership before reading or changing project data.

**Important:** compute provisioning and customer billing are not enabled. The API does not create virtual machines. A real provider adapter, provider credentials held in a secret manager, an isolated worker, operational controls, and provider-side tests are required before offering infrastructure.

## Deploy

The repository is configured for Vercel's Python runtime.

- Entry point: `app.py`
- Dependencies: `requirements.txt`
- Database: Neon PostgreSQL, using server-side `CLOUD_DATABASE_URL`
- Authentication: Neon Managed Auth, using server-side `CLOUD_NEON_AUTH_BASE_URL` and `CLOUD_NEON_AUTH_JWKS_URL`

## API

- `GET /` service information
- `GET /health` health check
- `GET /docs` interactive OpenAPI documentation
- `GET /v1/status` control-plane, database, and auth configuration status
- `GET /v1/capabilities` enabled and unavailable capabilities
- `GET /v1/auth/me` current verified token identity (Bearer token required)
- `GET /v1/organizations` list organizations for the authenticated user
- `POST /v1/organizations` create an organization; creator becomes owner
- `GET /v1/organizations/{organization_id}/projects` list projects after membership check
- `POST /v1/organizations/{organization_id}/projects` create a project for owner/admin/developer roles
- `GET /v1/providers` verified provider integrations (empty initially)
- `GET /v1/compute/availability` returns HTTP 503 until a real provider is configured

## Tenant security

- Every tenant endpoint requires an EdDSA JWT verified against the configured Neon Auth JWKS and exact issuer.
- No user identity is accepted from request-body fields or arbitrary headers.
- Every organization/project query is scoped to the JWT subject's active membership.
- Project writes require owner, admin, or developer role.
- Cross-organization project/resource references remain constrained by composite foreign keys.
- Organization and project creation write audit events in the same database transaction.
- Raw tokens, database credentials, and provider secrets are never returned by the API.

## Infrastructure boundary

Vercel hosts the request/response API. A separate durable worker is still required for long-running provider operations. Compute provisioning, payment collection, and customer billing stay disabled until a real provider and billing design are connected and tested.

## Database

The initial metadata migration is `migrations/001_control_plane.sql`. It has been applied to the dedicated Neon `neon-apricot-basket` project and the nine control-plane tables were verified on the production branch.

## Durable worker queue primitives

The `worker.queue` module provides PostgreSQL-backed queue coordination for a separately hosted worker process:

- Atomic job claims using row locks and `SKIP LOCKED`
- Time-bounded worker leases and lease heartbeats
- Safe completion/failure transitions restricted to the current lease owner
- Exponential retry scheduling with a one-hour cap
- Terminal failure of jobs whose final worker lease expires

These are queue primitives, not a running worker service. They do not call cloud providers or provision virtual machines. A separately hosted process, a real provider adapter, provider credentials in a secret manager, and integration tests are still required before compute can be enabled.


## Standalone worker runtime

A separate container entrypoint is provided in `Dockerfile.worker` and
`worker.main`. It is designed for a long-running container host, not a Vercel
Function. See [Worker operations](docs/WORKER_OPERATIONS.md).

The default handler registry is intentionally empty. The process therefore
stays idle and cannot consume jobs until a real provider adapter is reviewed,
tested, and explicitly registered. No provider is currently connected and no
virtual machines are provisioned.
