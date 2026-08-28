"""Run-scoped ownership for local processes and sandbox containers."""

from __future__ import annotations

import threading
from typing import Any, Protocol


class ExecutionOwner(Protocol):
    def terminate(self, grace_seconds: float) -> dict[str, Any]: ...


class ProcessRegistry:
    """Track exactly one active execution owner per run.

    The registry never scans host processes. Cancellation is dispatched only
    to an owner that was explicitly registered for the requested run.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._owners: dict[str, ExecutionOwner] = {}

    def register(self, run_id: str, owner: ExecutionOwner) -> None:
        key = _run_id(run_id)
        with self._lock:
            if key in self._owners:
                raise ValueError(f"run '{key}' already owns an active execution")
            self._owners[key] = owner

    def get(self, run_id: str) -> ExecutionOwner | None:
        with self._lock:
            return self._owners.get(_run_id(run_id))

    def unregister(self, run_id: str, owner: ExecutionOwner) -> bool:
        key = _run_id(run_id)
        with self._lock:
            if self._owners.get(key) is not owner:
                return False
            del self._owners[key]
            return True

    def cancel(self, run_id: str, grace_seconds: float = 3.0) -> dict[str, Any]:
        key = _run_id(run_id)
        with self._lock:
            owner = self._owners.get(key)
        if owner is None:
            return {"run_id": key, "status": "not_running"}
        try:
            details = dict(owner.terminate(max(0.0, float(grace_seconds))))
            status = "terminated" if details.get("terminated") else "termination_failed"
            return {"run_id": key, "status": status, **details}
        finally:
            self.unregister(key, owner)


def _run_id(value: object) -> str:
    normalized = str(value or "").strip()
    if not normalized:
        raise ValueError("run_id must not be blank")
    return normalized

