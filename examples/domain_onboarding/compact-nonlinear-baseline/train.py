"""Small trusted baseline used by the Domain Builder onboarding demo."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


parser = argparse.ArgumentParser()
parser.add_argument("--width", type=int, default=8, choices=[4, 8, 16])
parser.add_argument("--activation", default="tanh", choices=["relu", "tanh", "spline"])
parser.add_argument("--learning-rate", type=float, default=0.01, choices=[0.001, 0.01])
parser.add_argument("--metrics-out", default="outputs/metrics.json")
parser.add_argument("--report-out", default="outputs/report.md")
args = parser.parse_args()

# Deterministic stand-in for a user-owned training pipeline.
activation_bonus = {"relu": 0.0, "tanh": -0.5, "spline": -1.0}[args.activation]
nmse_db = -39.0 - args.width / 10.0 + activation_bonus
metrics_path = Path(args.metrics_out)
report_path = Path(args.report_out)
metrics_path.parent.mkdir(parents=True, exist_ok=True)
report_path.parent.mkdir(parents=True, exist_ok=True)
metrics_path.write_text(
    json.dumps(
        {
            "nmse_db": nmse_db,
            "width": args.width,
            "activation": args.activation,
            "learning_rate": args.learning_rate,
        },
        indent=2,
        sort_keys=True,
    )
    + "\n",
    encoding="utf-8",
)
report_path.write_text(
    f"# Baseline result\n\n- NMSE: {nmse_db:.2f} dB\n",
    encoding="utf-8",
)
print(json.dumps({"nmse_db": nmse_db, "metrics": str(metrics_path)}))
