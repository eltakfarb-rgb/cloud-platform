# First free cloud host

## Decision

The first infrastructure host will be a **free-tier cloud VM**, not a dedicated
bare-metal server and not a physical machine owned by the project. The initial
candidate is Oracle Cloud Infrastructure (OCI) Always Free, subject to current
eligibility, account verification, home-region availability, and capacity.

This is a separate product from HUBLY.

## What this first VM is for

The first VM is an operational host for Cloud Platform's own infrastructure:

- Run the long-lived durable worker.
- Run internal monitoring and reconciliation processes.
- Host small internal services needed for early development.
- Connect to the Vercel control plane and Neon metadata database.

**It is not a pool of customer VMs.** One free VM does not make Cloud Platform
a commercial IaaS provider and must never be presented as customer-provisionable
compute capacity. Customer VM provisioning remains disabled until a permitted
compute provider, capacity, networking, storage, isolation, support, and
operational model are implemented.

## Current free-tier facts to plan around

OCI's official Always Free documentation currently describes:

- Compute resources available only in the tenancy's **home region**.
- For Ampere A1: a total allowance equivalent to 2 OCPUs and 12 GB RAM for an
  Always Free tenancy, subject to the monthly OCPU-hour and memory-hour limits.
- Up to 200 GB total Always Free block-volume storage in the home region,
  including boot volumes.
- Capacity is not guaranteed. An "out of host capacity" response means the
  selected home region currently lacks available capacity; retrying later or
  using another availability domain may help, but the home region itself is
  not freely interchangeable after account setup.
- Idle Always Free compute instances may be reclaimed when the documented
  low-utilization conditions are met over a seven-day period.

The Free Trial's promotional credits are temporary and are **not** part of the
zero-cost operating assumption. Only resources explicitly labelled
"Always Free" in the console may be used for the free-host plan. Never create
paid resources or upgrade an account as part of this plan without an explicit,
separate decision.

Oracle states that most sign-ups require a mobile phone number and payment card
for identity verification; the card is not charged unless the account is
upgraded. Registration and acceptance of provider terms must follow the
provider's eligibility and account rules.

## Target topology

```text
Dashboard / API clients
        |
        v
Cloud Platform API (Vercel)
        |
        +---- Neon PostgreSQL
        |       tenants / projects / resources / durable jobs
        |
        v
OCI Always Free VM (initial host, if provisioned)
        |
        +---- Durable Worker (long-running process)
        +---- Health / heartbeat reporting
        +---- Internal reconciliation services
        |
        v
Provider-neutral adapter boundary
        |
        v
No customer compute provider registered yet
```

Vercel remains the short-lived control plane. Neon remains the metadata
database and durable queue. The cloud VM is the first long-running execution
host. Keep database and provider credentials out of Git, browser code, Docker
images, logs, and customer-visible API responses. Use runtime-injected secrets,
least privilege, TLS, and restricted inbound access.

## Provider adapter contract

The vendor-neutral interface is in `providers/contracts.py`. It normalizes
create, inspect, delete, and region discovery. A concrete customer-compute
adapter must not be registered until a real provider is selected and all of
the following are implemented and tested:

- Validate image, CPU, memory, disk, region, quota, and actual capacity.
- Use stable idempotency keys so retries cannot create duplicate resources.
- Persist provider resource identifiers before reporting success.
- Poll asynchronous operations and reconcile actual provider state.
- Support safe cancellation, deletion, timeout, and retry behavior.
- Translate provider errors into stable, redacted error codes.
- Enforce tenant ownership, quotas, and audit records for every operation.

The worker's handler registry remains empty for customer provisioning until a
real adapter passes integration tests. Never add a fake handler that reports
successful VM creation.

## Rollout plan

### Phase 0 — code foundation

1. Keep the existing Vercel control plane and Neon durable queue.
2. Keep the provider-neutral contracts and resource state transitions.
3. Add contract tests using mocked responses only; label them as tests, never
   as real provisioning.
4. Keep Compute unavailable until a real customer-compute provider exists.

### Phase 1 — first free host

1. Confirm that the chosen cloud account and region are eligible and that the
   console explicitly marks the intended VM shape and storage as Always Free.
2. Check home-region capacity before planning around a particular VM size.
3. Create only resources explicitly within Always Free allowances.
4. Configure a minimal Linux host, restricted SSH access, firewall rules,
   automatic security updates, monitoring, and recovery access.
5. Deploy the worker as a long-running service and verify heartbeat, queue
   lease, graceful shutdown, and restart behavior.
6. Monitor utilization so the instance is not treated as idle under the
   provider's reclamation policy.

### Phase 2 — real customer-compute integration

1. Select a provider whose terms explicitly permit the intended hosting model.
2. Implement its adapter against the provider's documented API.
3. Keep customer workloads isolated from the internal worker host.
4. Test create/inspect/stop/delete on disposable resources with real provider
   capacity before enabling any customer workflow.
5. Verify idempotent retries, lease loss, host outage, reconciliation, and
   quota enforcement.

### Phase 3 — controlled service

1. Enable only VM sizes and images that are actually supported.
2. Add capacity reservations, per-tenant quotas, metering, abuse controls,
   alerts, backups, and incident procedures.
3. Enable customer provisioning only after technical, operational, and legal
   readiness. Do not promise unlimited or permanently free customer compute.

## Current readiness

- Control plane API: deployed separately on Vercel.
- Metadata database: Neon configured.
- Durable worker source: present; deployment to a long-running host is pending.
- Initial free cloud VM: candidate selected; not yet provisioned or connected.
- Provider adapter: contract only; no concrete customer-compute provider.
- Customer VM provisioning: disabled.
- Customer billing: disabled.
