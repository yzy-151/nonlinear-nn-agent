"""Resolved domain inputs shared by Multi-Agent workers and the supervisor."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nonlinear_agent.domains.contracts import DomainContract


@dataclass(frozen=True)
class DomainRuntimeContext:
    plugin: Any
    contract: DomainContract
    freedom_level: str
    dataset_hash: str
    knowledge_roots: tuple[Path, ...] = ()
    priors: tuple[dict[str, Any], ...] = ()

    def __post_init__(self) -> None:
        if self.plugin.name != self.contract.domain_id:
            raise ValueError("domain plugin name must match contract id")
        if not self.contract.capabilities.supports(self.freedom_level):
            raise ValueError(
                f"domain {self.contract.domain_id} does not support "
                f"freedom level {self.freedom_level}"
            )

