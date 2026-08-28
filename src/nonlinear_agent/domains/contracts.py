"""Machine-readable contracts for experiment domains."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


MetricDirection = Literal["minimize", "maximize"]


@dataclass(frozen=True)
class ObjectiveSpec:
    metric: str
    direction: MetricDirection
    target: float | None = None
    unit: str = ""

    def __post_init__(self) -> None:
        if not self.metric.strip():
            raise ValueError("objective metric must not be blank")
        if self.direction not in {"minimize", "maximize"}:
            raise ValueError("objective direction must be minimize or maximize")

    def is_better(self, candidate: float, incumbent: float) -> bool:
        if self.direction == "minimize":
            return candidate < incumbent
        return candidate > incumbent

    def target_hit(self, value: float) -> bool:
        if self.target is None:
            return False
        if self.direction == "minimize":
            return value <= self.target
        return value >= self.target


@dataclass(frozen=True)
class ArtifactSpec:
    name: str
    path: str
    kind: str
    required: bool = True

    def __post_init__(self) -> None:
        if not self.name.strip() or not self.path.strip() or not self.kind.strip():
            raise ValueError("artifact name, path and kind must not be blank")
        normalized = self.path.replace("\\", "/")
        if normalized.startswith("/") or ".." in normalized.split("/"):
            raise ValueError("artifact path must be relative and remain inside the run directory")


@dataclass(frozen=True)
class ObservationSpec:
    name: str
    kind: str = "scalar"
    unit: str = ""
    required: bool = False


@dataclass(frozen=True)
class DomainCapabilities:
    controlled_search: bool = True
    model_plugin: bool = False
    custom_loss: bool = False
    custom_trainer: bool = False
    research_sandbox: bool = False

    def __post_init__(self) -> None:
        if self.research_sandbox and not self.model_plugin:
            raise ValueError("research_sandbox requires model_plugin capability")
        if (self.custom_loss or self.custom_trainer) and not self.research_sandbox:
            raise ValueError("custom loss/trainer requires research_sandbox capability")

    def supports(self, freedom_level: str) -> bool:
        mapping = {
            "controlled": self.controlled_search,
            "model_plugin": self.model_plugin,
            "research_sandbox": self.research_sandbox,
        }
        if freedom_level not in mapping:
            raise ValueError(f"unknown freedom level: {freedom_level}")
        return mapping[freedom_level]


@dataclass(frozen=True)
class DomainContract:
    domain_id: str
    display_name: str
    version: str
    objective: ObjectiveSpec
    capabilities: DomainCapabilities = field(default_factory=DomainCapabilities)
    required_artifacts: tuple[ArtifactSpec, ...] = ()
    observations: tuple[ObservationSpec, ...] = ()

    def __post_init__(self) -> None:
        if not self.domain_id.strip() or not self.display_name.strip():
            raise ValueError("domain identity must not be blank")
        if not self.version.strip():
            raise ValueError("domain contract version must not be blank")
        names = [artifact.name for artifact in self.required_artifacts]
        if len(names) != len(set(names)):
            raise ValueError("artifact names must be unique")

