"""Deterministic analysis for reports with arbitrary domain metrics."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable

from nonlinear_agent.domains.contracts import ObjectiveSpec


@dataclass(frozen=True)
class DomainRunEvidence:
    run_id: str
    status: str
    metric_name: str
    metric_value: float | None
    target_hit: bool
    round_index: int | None
    model_type: str
    implementation_source: str
    config: dict[str, Any]
    metrics: dict[str, Any]
    artifacts: tuple[str, ...]
    cost_usd: float | None
    evaluation_kind: str = "search"

    @classmethod
    def from_dict(
        cls,
        value: dict[str, Any] | None,
        objective: ObjectiveSpec,
        *,
        evaluation_kind: str = "search",
    ) -> "DomainRunEvidence | None":
        if not isinstance(value, dict) or not value:
            return None
        metrics = dict(value.get("metrics") or {})
        raw_metric = value.get("primary_metric_value", metrics.get(objective.metric))
        metric_value = _to_float(raw_metric)
        raw_round = value.get("round_index")
        return cls(
            run_id=str(value.get("run_id") or value.get("experiment_id") or "unknown"),
            status=str(value.get("status") or "unknown"),
            metric_name=str(value.get("primary_metric_name") or objective.metric),
            metric_value=metric_value,
            target_hit=(
                objective.target_hit(metric_value)
                if metric_value is not None and objective.target is not None
                else bool(value.get("target_hit", False))
            ),
            round_index=_to_int(raw_round),
            model_type=str(value.get("model_type") or ""),
            implementation_source=str(value.get("implementation_source") or ""),
            config=dict(value.get("config") or {}),
            metrics=metrics,
            artifacts=tuple(str(item) for item in value.get("artifacts") or []),
            cost_usd=_to_float(value.get("cost_usd")),
            evaluation_kind=evaluation_kind,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DomainReportAnalysis:
    metric_name: str
    direction: str
    unit: str
    target: float | None
    search_runs: tuple[DomainRunEvidence, ...]
    best_search: DomainRunEvidence | None
    final_evaluation: DomainRunEvidence | None
    round_best: tuple[DomainRunEvidence, ...]
    successful_count: int
    failed_count: int
    target_hit_count: int
    baseline_value: float | None
    improvement_from_baseline: float | None
    target_gap: float | None
    final_generalization_gap: float | None
    total_cost_usd: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def analyze_domain_report(source: dict[str, Any]) -> DomainReportAnalysis:
    objective = _objective(source)
    search_runs = tuple(
        run
        for item in source.get("executions") or []
        if (run := DomainRunEvidence.from_dict(item, objective)) is not None
    )
    successful = tuple(
        run
        for run in search_runs
        if run.status == "completed" and run.metric_value is not None
    )
    best_search = _best(successful, objective)
    final_evaluation = DomainRunEvidence.from_dict(
        source.get("final_evaluation"), objective, evaluation_kind="final"
    )
    round_best = tuple(
        best
        for round_index in sorted(
            {run.round_index for run in successful if run.round_index is not None}
        )
        if (
            best := _best(
                (run for run in successful if run.round_index == round_index),
                objective,
            )
        )
        is not None
    )
    baseline_value = _baseline_value(source, objective)
    improvement = None
    target_gap = None
    if best_search is not None and best_search.metric_value is not None:
        if baseline_value is not None:
            improvement = _directional_gain(
                baseline_value, best_search.metric_value, objective.direction
            )
        if objective.target is not None:
            target_gap = _target_gap(
                best_search.metric_value, objective.target, objective.direction
            )
    final_gap = None
    if (
        best_search is not None
        and best_search.metric_value is not None
        and final_evaluation is not None
        and final_evaluation.metric_value is not None
    ):
        final_gap = abs(final_evaluation.metric_value - best_search.metric_value)
    return DomainReportAnalysis(
        metric_name=objective.metric,
        direction=objective.direction,
        unit=objective.unit,
        target=objective.target,
        search_runs=search_runs,
        best_search=best_search,
        final_evaluation=final_evaluation,
        round_best=round_best,
        successful_count=len(successful),
        failed_count=len(search_runs) - len(successful),
        target_hit_count=sum(1 for run in successful if run.target_hit),
        baseline_value=baseline_value,
        improvement_from_baseline=improvement,
        target_gap=target_gap,
        final_generalization_gap=final_gap,
        total_cost_usd=_to_float(source.get("cost_usd")),
    )


def _objective(source: dict[str, Any]) -> ObjectiveSpec:
    value = dict(source.get("objective") or {})
    return ObjectiveSpec(
        metric=str(value.get("metric") or "metric"),
        direction=str(value.get("direction") or "minimize"),
        target=_to_float(value.get("target")),
        unit=str(value.get("unit") or ""),
    )


def _best(
    runs: Iterable[DomainRunEvidence], objective: ObjectiveSpec
) -> DomainRunEvidence | None:
    incumbent: DomainRunEvidence | None = None
    for candidate in runs:
        if candidate.metric_value is None:
            continue
        if (
            incumbent is None
            or incumbent.metric_value is None
            or objective.is_better(candidate.metric_value, incumbent.metric_value)
        ):
            incumbent = candidate
    return incumbent


def _baseline_value(source: dict[str, Any], objective: ObjectiveSpec) -> float | None:
    baseline = dict(source.get("baseline") or {})
    metrics = dict(baseline.get("metrics") or {})
    return _to_float(
        baseline.get("primary_metric_value", metrics.get(objective.metric))
    )


def _directional_gain(baseline: float, candidate: float, direction: str) -> float:
    return baseline - candidate if direction == "minimize" else candidate - baseline


def _target_gap(value: float, target: float, direction: str) -> float:
    return value - target if direction == "minimize" else target - value


def _to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
