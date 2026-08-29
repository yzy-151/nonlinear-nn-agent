"""Fail-closed registry for experiment domain plugins."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from nonlinear_agent.domains.contracts import (
    ArtifactSpec,
    DomainCapabilities,
    DomainContract,
    ObjectiveSpec,
    ObservationSpec,
)


class DomainRegistry:
    def __init__(self) -> None:
        self._domains: dict[str, Any] = {}
        self._aliases: dict[str, str] = {}
        self._contracts: dict[str, DomainContract] = {}

    def register(
        self,
        domain: Any,
        *,
        aliases: Iterable[str] = (),
        contract: DomainContract | None = None,
    ) -> None:
        domain_id = _canonical_id(getattr(domain, "name", ""))
        if not domain_id:
            raise ValueError("domain must declare a non-blank name")
        keys = (domain_id, *(_canonical_id(alias) for alias in aliases))
        if any(not key for key in keys):
            raise ValueError("domain aliases must not be blank")
        for key in keys:
            if key in self._aliases:
                raise ValueError(f"domain key already registered: {key}")
        resolved_contract = contract or domain.domain_contract()
        if resolved_contract.domain_id != domain_id:
            raise ValueError("domain contract id must match domain name")
        self._domains[domain_id] = domain
        self._contracts[domain_id] = resolved_contract
        for key in keys:
            self._aliases[key] = domain_id

    def resolve(self, domain_id: str) -> Any:
        key = _canonical_id(domain_id)
        canonical = self._aliases.get(key)
        if canonical is None:
            available = ", ".join(self.domain_ids()) or "none"
            raise KeyError(f"unknown domain '{domain_id}'; available domains: {available}")
        return self._domains[canonical]

    def contract(self, domain_id: str) -> DomainContract:
        domain = self.resolve(domain_id)
        return self._contracts[domain.name]

    def domain_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._domains))


def build_default_domain_registry(workspace: Path | str | None = None) -> DomainRegistry:
    from nonlinear_agent.domains.nonlinear_modeling import NonlinearModelingDomain
    from nonlinear_agent.domains.pim_cancellation import PIMCancellationDomain
    from nonlinear_agent.domains.register_config import RegisterConfigDomain
    from nonlinear_agent.domains.synthetic_regression import SyntheticRegressionDomain

    registry = DomainRegistry()
    registry.register(
        NonlinearModelingDomain(),
        aliases=("nonlinear", "nn"),
        contract=DomainContract(
            domain_id="nonlinear-modeling",
            display_name="Nonlinear System Modeling",
            version="1",
            objective=ObjectiveSpec("nmse_db", "minimize", -35.0, "dB"),
            capabilities=DomainCapabilities(
                controlled_search=True,
                model_plugin=True,
            ),
            required_artifacts=(
                ArtifactSpec("metrics", "metrics.json", "json"),
                ArtifactSpec("psd", "psd.png", "image"),
            ),
            observations=(
                ObservationSpec("train_loss", "scalar_series"),
                ObservationSpec("nmse_db", unit="dB", required=True),
            ),
        ),
    )
    registry.register(
        SyntheticRegressionDomain(),
        aliases=("synthetic",),
        contract=DomainContract(
            domain_id="synthetic-regression",
            display_name="Synthetic Regression",
            version="1",
            objective=ObjectiveSpec("val_mse", "minimize"),
            capabilities=DomainCapabilities(controlled_search=True),
            required_artifacts=(ArtifactSpec("metrics", "metrics.json", "json"),),
        ),
    )
    registry.register(
        PIMCancellationDomain(),
        aliases=("pim",),
        contract=DomainContract(
            domain_id="pim-cancellation",
            display_name="PIM Cancellation",
            version="1",
            objective=ObjectiveSpec("res_db", "minimize", unit="dB"),
            capabilities=DomainCapabilities(controlled_search=True),
            required_artifacts=(ArtifactSpec("metrics", "metrics.json", "json"),),
        ),
    )
    registry.register(
        RegisterConfigDomain(),
        aliases=("register",),
        contract=DomainContract(
            domain_id="register-config",
            display_name="Register Configuration",
            version="1",
            objective=ObjectiveSpec("final_mse_db", "minimize", unit="dB"),
            capabilities=DomainCapabilities(controlled_search=True),
            required_artifacts=(ArtifactSpec("metrics", "metrics.json", "json"),),
        ),
    )
    if workspace is not None:
        _register_generated_domains(registry, Path(workspace))
    return registry


def _register_generated_domains(registry: DomainRegistry, workspace: Path) -> None:
    from nonlinear_agent.domains.generated import GeneratedBaselineDomain

    generated_root = workspace.resolve() / "generated-domains"
    if not generated_root.is_dir():
        return
    domain_roots = sorted(path for path in generated_root.iterdir() if path.is_dir())
    for domain_root in domain_roots:
        revisions = sorted(
            (path for path in domain_root.iterdir() if (path / "domain.json").is_file()),
            key=lambda path: (path.stat().st_mtime_ns, path.name),
            reverse=True,
        )
        for package in revisions:
            try:
                domain = GeneratedBaselineDomain(package, workspace)
                registry.register(domain, contract=domain.domain_contract())
                break
            except (ValueError, OSError, KeyError, TypeError):
                continue


def _canonical_id(value: object) -> str:
    return str(value or "").strip().lower().replace("_", "-")

