"""Build safe, portable manifests for experiment and agent runs."""

from __future__ import annotations

import json
import hashlib
import platform
import re
import subprocess
import sys
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Mapping

from nonlinear_agent.domains.contracts import DomainContract


_SENSITIVE_KEY_PARTS = (
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "cookie",
    "password",
    "secret",
    "token",
)
_SENSITIVE_VALUE = re.compile(
    r"(?i)(?:\bsk-[a-z0-9_-]+\b|\bbearer\s+\S+|"
    r"\b(?:api[_-]?key|token|password|secret)\s*[:=]\s*\S+)"
)
_REDACTED = "[REDACTED]"


def build_reproducibility_manifest(
    *,
    domain_contract: DomainContract | Mapping[str, Any],
    seed: int,
    budget: Mapping[str, Any] | None,
    outcome: Mapping[str, Any] | None,
    latency_ms: float | None,
    cost_usd: float | None,
    commit: str | None = None,
) -> dict[str, Any]:
    """Create a JSON-safe run record without retaining sensitive inputs."""
    contract = asdict(domain_contract) if is_dataclass(domain_contract) else dict(domain_contract)
    runtime = {
        "python_version": ".".join(map(str, sys.version_info[:3])),
        "platform": platform.platform(),
    }
    runtime["environment_fingerprint"] = hashlib.sha256(
        json.dumps(runtime, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return _sanitize(
        {
            "schema_version": 1,
            "source": {"commit": commit if commit is not None else resolve_git_commit()},
            "runtime": runtime,
            "domain_contract": contract,
            "seed": int(seed),
            "budget": dict(budget or {}),
            "outcome": dict(outcome or {}),
            "observability": {
                "latency_ms": _optional_float(latency_ms),
                "cost_usd": _optional_float(cost_usd),
            },
        }
    )


def write_reproducibility_manifest(
    path: Path | str,
    **kwargs: Any,
) -> dict[str, Any]:
    """Write a deterministic manifest and return the exact persisted payload."""
    manifest = build_reproducibility_manifest(**kwargs)
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest


def resolve_git_commit(cwd: Path | str | None = None) -> str:
    """Return the current commit when Git metadata is available, else ``unknown``."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            check=True,
            text=True,
            timeout=1,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return result.stdout.strip() or "unknown"


def _sanitize(value: Any, key: str = "") -> Any:
    if _is_sensitive_key(key):
        return _REDACTED
    if is_dataclass(value):
        return _sanitize(asdict(value), key)
    if isinstance(value, Mapping):
        return {str(item_key): _sanitize(item, str(item_key)) for item_key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_sanitize(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, str):
        return _REDACTED if _SENSITIVE_VALUE.search(value) else value
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _is_sensitive_key(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(part in normalized for part in _SENSITIVE_KEY_PARTS)


def _optional_float(value: float | None) -> float | None:
    return None if value is None else float(value)
