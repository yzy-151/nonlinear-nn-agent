"""Thread-safe human approval control for long-running agent roles."""

from __future__ import annotations

import threading
import time
import uuid
import hashlib
import json
import re
from dataclasses import asdict, dataclass
from typing import Any

from nonlinear_agent.control_plane import RuntimeControlPlane


@dataclass(frozen=True)
class ApprovalDecision:
    approval_id: str
    approved: bool
    reason: str = ""


class ApprovalController:
    def __init__(
        self,
        run_id: str,
        mode: str = "auto",
        timeout_seconds: float = 3600.0,
        control_plane: RuntimeControlPlane | None = None,
    ) -> None:
        if mode not in {"auto", "review"}:
            raise ValueError("approval mode must be auto or review")
        self.run_id = str(run_id)
        self.mode = mode
        self.timeout_seconds = max(1.0, float(timeout_seconds))
        self._control_plane = control_plane
        self._lock = threading.Lock()
        self._pending: dict[str, dict[str, Any]] = {}

    def review(self, role: str, phase: str, payload: dict[str, Any]) -> ApprovalDecision:
        if self.mode == "auto":
            return ApprovalDecision("auto", True, "auto mode")
        if self._control_plane is not None:
            return self._review_persistent(role, phase, payload)
        approval_id = uuid.uuid4().hex[:16]
        signal = threading.Event()
        record = {
            "approval_id": approval_id,
            "run_id": self.run_id,
            "role": str(role),
            "phase": str(phase),
            "status": "pending",
            "created_at": time.time(),
            "payload": _bounded_payload(payload),
            "signal": signal,
            "decision": None,
        }
        with self._lock:
            self._pending[approval_id] = record
        if not signal.wait(self.timeout_seconds):
            with self._lock:
                self._pending.pop(approval_id, None)
            return ApprovalDecision(approval_id, False, "human review timed out")
        decision = record["decision"]
        with self._lock:
            self._pending.pop(approval_id, None)
        return decision

    def pending(self) -> list[dict[str, Any]]:
        if self._control_plane is not None:
            return self._control_plane.pending_approvals(self.run_id)
        with self._lock:
            return [
                {key: value for key, value in record.items() if key not in {"signal", "decision"}}
                for record in self._pending.values()
            ]

    def decide(self, approval_id: str, approved: bool, reason: str = "") -> dict[str, Any]:
        if self._control_plane is not None:
            row = self._control_plane.decide_approval(
                str(approval_id), bool(approved), str(reason).strip()
            )
            return asdict(_decision_from_row(row))
        with self._lock:
            record = self._pending.get(str(approval_id))
            if record is None:
                raise KeyError("approval request not found")
            decision = ApprovalDecision(str(approval_id), bool(approved), str(reason).strip())
            record["decision"] = decision
            record["status"] = "approved" if approved else "rejected"
            record["signal"].set()
        return asdict(decision)

    def _review_persistent(
        self,
        role: str,
        phase: str,
        payload: dict[str, Any],
    ) -> ApprovalDecision:
        bounded = _bounded_payload(payload)
        approval_id = _stable_approval_id(self.run_id, role, phase, bounded)
        row = self._control_plane.create_approval(
            approval_id=approval_id,
            run_id=self.run_id,
            role=str(role),
            phase=str(phase),
            payload=bounded,
        )
        if row["status"] != "pending":
            return _decision_from_row(self._consume_if_needed(row))

        deadline = time.monotonic() + self.timeout_seconds
        while time.monotonic() < deadline:
            row = self._control_plane.get_approval(approval_id)
            if row is None:
                raise KeyError("approval request not found")
            if row["status"] != "pending":
                return _decision_from_row(self._consume_if_needed(row))
            time.sleep(min(0.05, max(0.0, deadline - time.monotonic())))

        try:
            row = self._control_plane.expire_approval(approval_id)
        except RuntimeError:
            row = self._control_plane.get_approval(approval_id)
            if row is None:
                raise
        return _decision_from_row(self._consume_if_needed(row))

    def _consume_if_needed(self, row: dict[str, Any]) -> dict[str, Any]:
        if row.get("status") in {"approved", "rejected", "expired"}:
            return self._control_plane.consume_approval(str(row["approval_id"]))
        return row


def _bounded_payload(payload: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "goal", "reason", "risk", "round_index", "hypotheses", "plan",
        "candidate_count", "candidates", "historical_best", "input", "output",
        "metrics", "usage_summary", "artifacts",
    }
    filtered = {
        key: _redact(value, key)
        for key, value in payload.items()
        if key in allowed
    }
    encoded = json.dumps(filtered, ensure_ascii=False, sort_keys=True, default=str)
    if len(encoded.encode("utf-8")) <= 16_384:
        return filtered
    return {
        "truncated": True,
        "sha256": hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
        "preview": encoded[:8_000],
    }


_SECRET_VALUE = re.compile(r"(?i)(?:\bsk-[a-z0-9_-]+\b|\bbearer\s+\S+)")


def _redact(value: Any, key: str = "") -> Any:
    normalized = str(key).lower().replace("-", "_")
    if any(part in normalized for part in ("api_key", "token", "secret", "password", "authorization")):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(item_key): _redact(item, str(item_key)) for item_key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact(item) for item in value]
    if isinstance(value, str):
        return _SECRET_VALUE.sub("[REDACTED]", value)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)


def _stable_approval_id(
    run_id: str,
    role: str,
    phase: str,
    payload: dict[str, Any],
) -> str:
    identity = json.dumps(
        [str(run_id), str(role), str(phase), payload],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]


def _decision_from_row(row: dict[str, Any]) -> ApprovalDecision:
    status = str(row.get("status") or "")
    return ApprovalDecision(
        approval_id=str(row["approval_id"]),
        approved=bool(row.get("approved")) if status == "consumed" else status == "approved",
        reason=str(row.get("reason") or ""),
    )
