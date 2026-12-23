# Self-hosted compute foundation

## Decision

The first infrastructure target is a **single dedicated bare-metal server**
running a hypervisor (initial candidate: Proxmox VE with KVM). Cloud Platform
will treat that hypervisor as its first compute provider through a provider
adapter. This is separate from HUBLY.

A normal rented VPS is not automatically suitable: nested virtualization may
be unavailable or prohibited. The host must explicitly support hardware
virtualization and permit running guest VMs. Do not assume a VPS can become a
VM-selling platform.

## Important boundary

The current Cloud Platform API on Vercel is the control plane, and Neon stores
metadata and durable jobs. The worker code exists but is not deployed. There is
no hypervisor, dedicated server, provider credential, or real VM capacity
connected yet. Therefore this design does not enable customer VM creation or
claim that any compute is live.

A true zero-capital launch can build and test the control plane, but cannot
guarantee production VM capacity, network transit, storage, backups, or
availability. A real host and ongoing operating budget will eventually be
required. Provider registration, contracts, and purchases must be completed
by an eligible account holder; do not bypass provider age or billing rules.

## Target topology

```text
Customer / Dashboard
        |
        v
Cloud Platform API (Vercel)
        |
        +---- Neon PostgreSQL
        |       organizations / projects / resources
        |       provisioning_jobs / usage_events / audit_events
        |
        v
Durable Worker (long-running container)
        |
        | restricted provider API credentials
        v
Provider Adapter: self-hosted-kvm
        |
        | private management network / TLS
        v
Dedicated bare-metal host
        |
        v
Proxmox VE / KVM
        |
        +---- Guest VM A
        +---- Guest VM B
        +---- Guest VM ...
```

The hypervisor management interface must not be exposed publicly. The worker
should reach it over a private network or tightly restricted management
connection. Use a dedicated least-privilege API identity, rotate credentials,
and keep secrets in the worker host's secret manager. Never put credentials in
Git, browser code, Docker images, logs, or customer-visible API responses.

## Provider adapter contract

The vendor-neutral interface is in `providers/contracts.py`. It normalizes
create, inspect, delete, and region discovery. A concrete Proxmox adapter must
not be registered until all of the following are implemented and tested:

- Map a Cloud Platform resource request to a supported VM template and node.
- Validate CPU, memory, disk, image/template, region, quota, and capacity.
- Pass a stable idempotency key through the provisioning workflow so retries
  cannot create duplicate guests.
- Persist the provider VM identifier before reporting success.
- Poll asynchronous hypervisor tasks and reconcile actual VM state.
- Support safe delete, cancellation, timeout, and retry behavior.
- Translate provider errors into redacted, stable error codes.
- Enforce tenant ownership, quotas, and an audit record for every operation.

The worker's handler registry remains empty until this adapter passes tests.
Never add a fake provider handler to simulate successful VM creation.

## Rollout plan

### Phase 0 — code foundation (can be done before renting hardware)
1. Keep the existing control plane and durable queue.
2. Define provider-neutral contracts and resource state transitions.
3. Add adapter unit tests using mocked HTTP responses only for contract tests;
   these tests must never be presented as real provisioning.
4. Add an explicit provider readiness record and keep Compute unavailable.

### Phase 1 — host qualification
1. Select a dedicated server plan only after verifying virtualization support,
   permitted resale/hosting use, region, network, storage, backup options,
   and total recurring cost.
2. Confirm an eligible account holder can accept the provider's terms.
3. Install a supported hypervisor using its documented installation process.
4. Keep the management plane private and establish a recovery/backup path.

### Phase 2 — real integration
1. Create a restricted hypervisor API identity.
2. Implement the Proxmox adapter against the documented API.
3. Deploy the worker as a long-running service with secrets injected at runtime.
4. Run create/inspect/reboot/stop/delete integration tests on disposable VMs.
5. Verify idempotent retries, lease loss, host outage, and reconciliation.

### Phase 3 — controlled service
1. Enable only explicitly supported VM sizes and images.
2. Add per-tenant quotas, capacity reservations, metering, abuse controls,
   alerts, backups, and incident procedures.
3. Enable customer provisioning only after operational and legal readiness.

## Current readiness

- Control plane API: deployed separately on Vercel.
- Metadata database: Neon configured.
- Durable worker source: present; not deployed.
- Provider adapter: contract only; no concrete provider.
- Hypervisor / dedicated host: not connected.
- VM provisioning: disabled.
- Customer billing: disabled.
