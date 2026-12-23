# Control-plane foundation

## Status
This repository contains the first PostgreSQL metadata schema for a multi-tenant cloud control plane. The migration stores organization, project, provider-connection metadata, resource lifecycle records, provisioning jobs, usage events, audit events, and idempotency records.

**It does not create virtual machines, storage, networks, provider accounts, customer charges, or payment transactions.** No database is currently attached to the production deployment, and no real infrastructure provider has been validated.

## Tenant model
- Every customer-owned record carries an `organization_id`.
- A project is unique by organization and slug.
- Composite foreign keys prevent a project/resource/provider reference from crossing organization boundaries.
- Membership roles are owner, admin, developer, billing_viewer, and viewer.
- Authentication subject values are supplied by the future identity provider; this schema does not implement login.

## Provisioning model
API requests should create a durable `provisioning_jobs` record with a unique organization-scoped idempotency key. A separate persistent worker will claim queued jobs, call a validated provider adapter, and update `cloud_resources.lifecycle_state`. Do not run long-lived provisioning loops inside Vercel Functions.

## Secrets
Never store provider API keys or passwords in these tables, source control, logs, or client responses. `provider_connections.secret_ref` is an opaque reference for a future secret manager.

## Deployment sequence
1. Attach a PostgreSQL provider and configure its connection string as a server-side secret.
2. Apply migrations in order.
3. Add authentication and enforce organization membership on every request.
4. Add database row-level security / transaction-scoped tenant context before exposing tenant data.
5. Deploy a persistent queue worker.
6. Integrate one real provider in a sandbox account and validate create/read/stop/delete plus cleanup.
7. Only then expose billable compute plans.

## Current truth
The API remains a control-plane scaffold. Compute provisioning and billing stay disabled until the above integrations are implemented and tested.
