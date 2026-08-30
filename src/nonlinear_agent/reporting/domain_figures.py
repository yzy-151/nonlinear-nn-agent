"""Scientific figures derived from domain-neutral report evidence."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nonlinear_agent.reporting.domain_analysis import (
    DomainReportAnalysis,
    analyze_domain_report,
)


_BLUE = "#2463A7"
_CYAN = "#159D9A"
_AMBER = "#D38A19"
_RED = "#B94949"
_GRID = "#D7DEE8"


def best_so_far_values(source: dict[str, Any]) -> list[float]:
    analysis = analyze_domain_report(source)
    values: list[float] = []
    incumbent: float | None = None
    for run in analysis.search_runs:
        if run.status != "completed" or run.metric_value is None:
            continue
        if incumbent is None:
            incumbent = run.metric_value
        elif analysis.direction == "minimize":
            incumbent = min(incumbent, run.metric_value)
        else:
            incumbent = max(incumbent, run.metric_value)
        values.append(incumbent)
    return values


def write_domain_figures(
    source: dict[str, Any], output_dir: Path | str
) -> dict[str, str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    analysis = analyze_domain_report(source)
    paths = {
        "candidate_comparison": out / "candidate-comparison.png",
        "best_so_far": out / "best-so-far.png",
        "round_best": out / "round-best.png",
    }
    _candidate_comparison(analysis, paths["candidate_comparison"], plt)
    _best_so_far(analysis, paths["best_so_far"], plt)
    _round_best(analysis, paths["round_best"], plt)
    return {name: str(path) for name, path in paths.items()}


def _candidate_comparison(analysis: DomainReportAnalysis, path: Path, plt: Any) -> None:
    runs = [
        run
        for run in analysis.search_runs
        if run.status == "completed" and run.metric_value is not None
    ]
    labels = [run.run_id for run in runs]
    values = [float(run.metric_value) for run in runs]
    colors = [
        _CYAN if analysis.best_search and run.run_id == analysis.best_search.run_id else _BLUE
        for run in runs
    ]
    fig, ax = plt.subplots(figsize=(10.5, 5.6), constrained_layout=True)
    positions = list(range(len(runs)))
    ax.bar(positions, values, color=colors, edgecolor="#17324D", linewidth=0.6)
    if runs:
        ax.set_xticks(positions, labels, rotation=45, ha="right", fontsize=8)
    _reference_lines(ax, analysis)
    if analysis.final_evaluation and analysis.final_evaluation.metric_value is not None:
        ax.axhline(
            analysis.final_evaluation.metric_value,
            color=_RED,
            linewidth=1.5,
            linestyle="-.",
            label=f"Final evaluation: {_format_value(analysis.final_evaluation.metric_value, analysis)}",
        )
    _decorate(
        ax,
        analysis,
        "Candidate performance comparison",
        "Search candidate",
    )
    _legend(ax)
    _save(fig, path, plt)


def _best_so_far(analysis: DomainReportAnalysis, path: Path, plt: Any) -> None:
    successful = [
        run
        for run in analysis.search_runs
        if run.status == "completed" and run.metric_value is not None
    ]
    incumbents: list[float] = []
    best: float | None = None
    for run in successful:
        value = float(run.metric_value)
        best = (
            value
            if best is None
            else min(best, value) if analysis.direction == "minimize" else max(best, value)
        )
        incumbents.append(best)
    fig, ax = plt.subplots(figsize=(9.2, 5.2), constrained_layout=True)
    steps = list(range(1, len(incumbents) + 1))
    ax.plot(steps, incumbents, color=_CYAN, linewidth=2.2, marker="o", markersize=4)
    _reference_lines(ax, analysis)
    _decorate(ax, analysis, "Best-so-far convergence", "Completed experiment")
    _legend(ax)
    _save(fig, path, plt)


def _round_best(analysis: DomainReportAnalysis, path: Path, plt: Any) -> None:
    rounds = [int(run.round_index) for run in analysis.round_best if run.round_index is not None]
    values = [float(run.metric_value) for run in analysis.round_best if run.metric_value is not None]
    fig, ax = plt.subplots(figsize=(9.2, 5.2), constrained_layout=True)
    ax.plot(rounds, values, color=_BLUE, linewidth=2.2, marker="s", markersize=5)
    if rounds:
        ax.set_xticks(rounds)
    _reference_lines(ax, analysis)
    _decorate(ax, analysis, "Best result by planning round", "Round")
    _legend(ax)
    _save(fig, path, plt)


def _reference_lines(ax: Any, analysis: DomainReportAnalysis) -> None:
    if analysis.target is not None:
        ax.axhline(
            analysis.target,
            color=_AMBER,
            linewidth=1.4,
            linestyle="--",
            label=f"Target: {_format_value(analysis.target, analysis)}",
        )
    if analysis.baseline_value is not None:
        ax.axhline(
            analysis.baseline_value,
            color="#66788A",
            linewidth=1.3,
            linestyle=":",
            label=f"Baseline: {_format_value(analysis.baseline_value, analysis)}",
        )


def _decorate(ax: Any, analysis: DomainReportAnalysis, title: str, xlabel: str) -> None:
    direction = "lower is better" if analysis.direction == "minimize" else "higher is better"
    ax.set_title(
        f"{title}\n{analysis.metric_name} ({direction})",
        fontsize=13,
        fontweight="semibold",
        pad=10,
    )
    ax.set_xlabel(xlabel, fontsize=10)
    ax.set_ylabel(
        f"{analysis.metric_name}{f' ({analysis.unit})' if analysis.unit else ''}",
        fontsize=10,
    )
    ax.grid(axis="y", color=_GRID, linewidth=0.8, alpha=0.85)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def _legend(ax: Any) -> None:
    handles, labels = ax.get_legend_handles_labels()
    if handles:
        ax.legend(handles, labels, frameon=False, fontsize=8, loc="best")


def _format_value(value: float, analysis: DomainReportAnalysis) -> str:
    return f"{value:.5g}{f' {analysis.unit}' if analysis.unit else ''}"


def _save(fig: Any, path: Path, plt: Any) -> None:
    fig.savefig(path, dpi=180, facecolor="white", bbox_inches="tight")
    plt.close(fig)
