"""Vendor-neutral contract for real compute provider adapters.

Implementations must call a real infrastructure API. Do not register a
provider until its credentials, idempotency, lifecycle, and integration tests
have been verified.
"""
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ComputeRequest:
    """Validated request to create one virtual machine."""

    name: str
    region: str
    image: str
    vcpu: int
    memory_mib: int
    disk_gib: int
    ssh_key_reference: str
    idempotency_key: str
    labels: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ComputeInstance:
    """Normalized VM state returned by a provider adapter."""

    provider_instance_id: str
    name: str
    state: str
    region: str
    ipv4_addresses: tuple[str, ...] = ()
    ipv6_addresses: tuple[str, ...] = ()
    vcpu: int | None = None
    memory_mib: int | None = None
    disk_gib: int | None = None
    raw_status: str | None = None


class ComputeProvider(Protocol):
    """Minimal lifecycle contract for a real compute provider."""

    provider_id: str

    def create_instance(self, request: ComputeRequest) -> ComputeInstance:
        """Create or recover an instance using the idempotency key."""
        ...

    def get_instance(self, provider_instance_id: str) -> ComputeInstance:
        """Read the authoritative state from the provider."""
        ...

    def delete_instance(self, provider_instance_id: str, idempotency_key: str) -> None:
        """Delete an instance idempotently."""
        ...

    def list_regions(self) -> list[dict[str, Any]]:
        """Return regions actually available to the configured account."""
        ...
