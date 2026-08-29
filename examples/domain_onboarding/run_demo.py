"""Convert a trusted baseline into a reviewable Domain package and verify it."""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from nonlinear_agent.domains.builder import (  # noqa: E402
    build_domain_draft,
    persist_domain_draft,
    verify_domain_baseline,
)


def main() -> int:
    baseline = Path(__file__).resolve().parent / "compact-nonlinear-baseline"
    command = (
        f"{sys.executable} train.py --width 16 --activation spline "
        "--learning-rate 0.01 --metrics-out outputs/metrics.json "
        "--report-out outputs/report.md"
    )
    draft = build_domain_draft(
        baseline,
        command,
        primary_metric="nmse_db",
        direction="minimize",
        target=-41.0,
    )
    package = persist_domain_draft(
        draft,
        generated_root=PROJECT_ROOT / "reports" / "domain-onboarding-demo" / "generated-domains",
        confirmed_by="demo-reviewer",
    )
    verification = verify_domain_baseline(draft, run_id="domain-onboarding-demo")
    print(
        json.dumps(
            {
                "domain_id": draft.contract.domain_id,
                "entry_script": draft.analysis.entry_script,
                "config_fields": [asdict(item) for item in draft.analysis.config_fields],
                "metric_artifact": draft.analysis.metric_artifact,
                "artifacts": [asdict(item) for item in draft.analysis.artifacts],
                "package": str(package),
                "package_files": sorted(path.name for path in package.iterdir()),
                "verification": asdict(verification),
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
