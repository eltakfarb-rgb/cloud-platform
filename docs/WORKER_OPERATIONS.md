# Worker operations

## Runtime

The API remains on Vercel. The worker is a separate long-running container and
must not be deployed as a Vercel Function.

Build locally or in a container platform:

```sh
docker build -f Dockerfile.worker -t cloud-platform-worker .
docker run --rm \
  -e CLOUD_DATABASE_URL \
  -e WORKER_ID=cloud-worker-01 \
  cloud-platform-worker
```

Provide `CLOUD_DATABASE_URL` through the host's secret manager. Never put a
database URL or provider credential in the image, source code, or logs.

## Safe-by-default behavior

- `worker/handlers.py` starts with an empty handler registry.
- With no registered real provider handlers, the worker stays idle and does
  not claim any jobs.
- Only operations named in the handler registry can be claimed.
- Jobs are claimed with PostgreSQL row locking and time-bounded leases.
- The worker heartbeats its lease while a handler is running.
- A lost lease prevents the worker from committing a result.
- Provider credentials and provider adapters are deliberately not included.

## Before enabling a provider

1. Select a provider and verify its supported regions, quotas, and API terms.
2. Implement a real adapter with idempotent create, inspect, and delete flows.
3. Register only tested operation names in `HANDLERS`.
4. Supply provider credentials using the worker host's secret manager.
5. Run integration tests against a disposable provider project/account.
6. Add resource reconciliation, cancellation, rate limits, and operational alerts.

A running container is not evidence that VM provisioning works. Compute remains
disabled until a real adapter is configured and tested.
