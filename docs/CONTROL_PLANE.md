# Control-plane architecture

## Implemented foundation

- Neon PostgreSQL stores organization, membership, project, provider-connection metadata, cloud-resource state, durable provisioning jobs, usage events, audit events, and idempotency records.
- Neon Managed Auth provides user identity. The API verifies EdDSA JWTs using the branch JWKS endpoint and exact configured issuer.
- Tenant API routes derive identity only from the verified token subject.
- Organization membership is checked on every organization/project read or write.
- Project creation is limited to owner, admin, and developer roles.
- Organization and project writes create audit events in the same transaction.

## API contract

- `GET /v1/auth/me`: verified token identity.
- `GET /v1/organizations`: organizations where the subject has active membership.
- `POST /v1/organizations`: create organization and owner membership atomically.
- `GET /v1/organizations/{id}/projects`: list projects after membership check.
- `POST /v1/organizations/{id}/projects`: create project for writable roles.

All these routes require `Authorization: Bearer <Neon Auth JWT>`. The token must be issued by the configured Managed Auth issuer and signed by the configured JWKS. The API does not accept a caller-supplied organization owner or role.

## Tenant model

- Every customer-owned record carries an `organization_id`.
- A project is unique by organization and slug.
- Composite foreign keys prevent a project/resource/provider reference from crossing organization boundaries.
- Membership roles are owner, admin, developer, billing_viewer, and viewer.
- Auth subject values are the immutable `sub` claim from a verified identity token.

## Provisioning model

A future API request should create a durable `provisioning_jobs` record with a unique organization-scoped idempotency key. A separate persistent worker will claim queued jobs, call a validated provider adapter, and update `cloud_resources.lifecycle_state`. Do not run long-lived provisioning loops inside Vercel Functions.

## Secrets

Never store provider API keys or passwords in these tables, source control, logs, or client responses. `provider_connections.secret_ref` is only an opaque reference for a future secret manager.

## Deployment sequence

1. Neon PostgreSQL schema is applied and verified.
2. Neon Managed Auth is enabled on the production branch.
3. API verifies JWT signature, issuer, expiry, and subject using JWKS.
4. Enforce organization membership on every tenant request.
5. Deploy a persistent queue worker.
6. Integrate one real provider in a sandbox account and validate create/read/stop/delete plus cleanup.
7. Add metering, ledger, quotas, and billing only after provider usage is verifiable.

## Current truth

Tenant and project management is implemented in the API but requires a valid Neon Auth Bearer token at runtime. Compute provisioning and billing remain disabled until real provider and billing integrations are implemented and tested.


## Operations visibility and worker contract

- Organization members can inspect their provisioning job history through
  `GET /v1/organizations/{id}/provisioning-jobs`, with optional status filtering
  and bounded pagination.
- Organization members can inspect immutable audit history through
  `GET /v1/organizations/{id}/audit-events`.
- Project resources can be listed through `GET /v1/projects/{id}/resources`;
  project-to-organization ownership is resolved server-side before membership is checked.
- Migration `002_durable_worker_leases.sql` adds bounded retry metadata,
  worker ownership, lease expiry, heartbeat timestamps, and queue indexes.
- A future worker must claim jobs transactionally (for example with
  `FOR UPDATE SKIP LOCKED`), set a finite lease, heartbeat while processing,
  and safely reclaim expired leases. Provider calls must use idempotent operation
  identifiers and must never run inside the Vercel request lifecycle.

These changes provide queue metadata and visibility only. No worker is deployed,
no provider credentials are stored, and no infrastructure is provisioned.


## Authenticated workspace UI

The root dashboard includes a Neon Managed Auth browser client and an authenticated
workspace panel. It supports email sign-in/sign-up, session restoration, sign-out,
organization listing/creation, project listing/creation, and read-only views of
project resources, provisioning jobs, and audit events. The browser obtains a
short-lived access token through the official `@neon/auth` client and keeps the
API token in memory only; it is not written to local storage. The public Auth
base URL is served by `GET /v1/auth/config`; signing keys and credentials are
never exposed by that endpoint.

Compute creation remains unavailable until a real provider adapter and worker
are integrated. The workspace displays only database-backed resources and
operations; empty states are not simulated records.


## Provider inventory and usage reporting

Authenticated organization endpoints expose only registered provider connection
metadata and aggregated usage events:

- `GET /v1/organizations/{organization_id}/providers` returns connection IDs,
  provider codes, display names, status, declared capabilities and validation time.
  Secret references and credentials are intentionally excluded.
- `GET /v1/organizations/{organization_id}/usage?days=30` aggregates actual
  `usage_events` by metric and unit for a bounded time window.

Both endpoints enforce active organization membership. The dashboard uses these
endpoints for provider inventory and usage summaries; empty states mean no
corresponding database records exist. Neon Auth access tokens are obtained using
the supported `getJWTToken()` API.
