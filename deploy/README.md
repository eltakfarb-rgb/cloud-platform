# Host deployment assets

These files prepare a Linux VM to run Cloud Platform's durable worker as a
managed systemd service. They do not create a cloud account or provision a VM.

## Prerequisites

- A Linux VM that you are authorized to administer.
- Docker Engine installed and enabled as `docker.service`.
- The Cloud Platform repository checked out on the VM.
- A database connection string supplied through the host's secret-management
  process. Do not commit it or paste it into shell history.
- A VM shape and disk that are within the cloud provider's explicitly
  Always Free allowance.

## Build the worker image

From the repository root:

```sh
docker build -f Dockerfile.worker -t cloud-platform-worker:latest .
```

The Dockerfile supports the platform's Python runtime and runs as an
unprivileged application user. The image contains no credentials.

## Configure runtime environment

Create `/etc/cloud-platform/worker.env` using the host's approved secret
management process. At minimum, it must contain:

```dotenv
CLOUD_DATABASE_URL=<secret database connection string>
WORKER_ID=cloud-worker-01
WORKER_LEASE_SECONDS=90
WORKER_POLL_SECONDS=5
LOG_LEVEL=INFO
```

Set ownership to root and permissions to `0600`. Do not add this file to Git,
the container image, or diagnostic output.

## Install the service

Copy `systemd/cloud-platform-worker.service` to
`/etc/systemd/system/cloud-platform-worker.service`, then run:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now cloud-platform-worker
sudo systemctl status cloud-platform-worker --no-pager
```

To inspect recent logs:

```sh
sudo journalctl -u cloud-platform-worker -n 100 --no-pager
```

## Safety and readiness

- The worker starts with no provider handlers registered and therefore claims
  no customer provisioning jobs.
- This service runs only the internal worker; it does not create customer VMs.
- Do not register a handler until a real provider adapter has passed integration
  tests against disposable resources.
- Monitor CPU, memory, disk, network, and provider idle-instance policies.
- The service uses a 512 MiB memory limit and one CPU by default; tune only
  after checking the VM's free-tier quota and workload needs.
