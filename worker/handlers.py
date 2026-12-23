"""Provider operation registry.

Keep this registry empty until a real provider adapter is configured, tested,
and its credentials are supplied through the worker host's secret manager.
"""
from collections.abc import Callable
from typing import Any

JobHandler = Callable[[dict[str, Any]], dict[str, Any]]

# operation name -> handler. No mock handlers are registered.
HANDLERS: dict[str, JobHandler] = {}
