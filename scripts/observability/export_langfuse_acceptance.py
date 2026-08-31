"""Export a secret-free Langfuse acceptance summary for one trace."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "docs" / "observability" / "evidence" / "2026-08-31-v2"


def main(trace_id: str, session_id: str) -> None:
    sys.path.insert(0, str(ROOT / "src"))
    from nonlinear_agent.server import _load_dotenv
    from langfuse import get_client

    _load_dotenv(ROOT, override=True)
    api = get_client().api
    observations = []
    cursor = None
    while True:
        page = api.observations.get_many(
            trace_id=trace_id, limit=100, cursor=cursor
        )
        observations.extend(page.data)
        cursor = page.meta.cursor
        if not cursor:
            break
    scores = api.scores.get_many(trace_id=trace_id, limit=100).data
    trace = api.trace.get(trace_id)
    roots = [item for item in observations if item.is_root_observation]
    root = roots[0] if roots else None
    names = [item.name for item in observations]
    errors = [
        {"name": item.name, "level": str(item.level), "status": item.status_message}
        for item in observations
        if str(item.level).upper().endswith("ERROR")
    ]
    summary = {
        "trace_id": trace_id,
        "session_id": session_id,
        "observation_count": len(observations),
        "observation_types": dict(sorted(Counter(str(item.type) for item in observations).items())),
        "timeline_span_count": sum(name.startswith("timeline.") for name in names),
        "plan_gate_guardrail_count": names.count("guardrail.plan_gate"),
        "candidate_observation_count": sum(name.startswith("execution.candidate.") for name in names),
        "stage_observation_count": sum(name.startswith("execution.stage.") for name in names),
        "round_summary_count": sum(name.startswith("round.") and name.endswith(".summary") for name in names),
        "error_observations": errors,
        "scores": {
            item.name: item.value for item in scores
            if item.name in {
                "run_completed", "contract_valid", "candidate_success_rate",
                "best_metric", "target_hit"
            }
        },
        "root_level": str(root.level) if root else None,
        "trace_metadata": {
            key: trace.metadata.get(key)
            for key in (
                "service_name", "service_version", "git_commit", "config_hash",
                "provider", "domain", "rounds", "experiments_per_round",
                "objective_metric", "objective_direction", "objective_target",
                "candidate_parameter_count_max", "telemetry_summary"
            )
            if isinstance(trace.metadata, dict) and key in trace.metadata
        },
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "langfuse-acceptance-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({
        "trace_id": trace_id,
        "observation_count": summary["observation_count"],
        "candidate_observation_count": summary["candidate_observation_count"],
        "stage_observation_count": summary["stage_observation_count"],
        "scores": summary["scores"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: export_langfuse_acceptance.py TRACE_ID SESSION_ID")
    main(sys.argv[1], sys.argv[2])
