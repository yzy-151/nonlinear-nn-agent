"""TDD coverage for the static-only Domain Builder draft helper."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from nonlinear_agent.domains.builder import (
    build_domain_draft,
    persist_domain_draft,
    verify_domain_baseline,
)


class TestDomainBuilder(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name) / "compact-nonlinear"
        self.root.mkdir()
        (self.root / "model.py").write_text("class BaselineModel:\n    pass\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def test_builds_reviewable_draft_from_safe_baseline_metadata(self) -> None:
        draft = build_domain_draft(
            baseline_root=self.root,
            baseline_command="python train.py --config configs/base.yaml",
            primary_metric="nmse_db",
            direction="minimize",
            target=-41.0,
            model_entrypoint="model.py:BaselineModel",
        )

        self.assertEqual(draft.contract.domain_id, "compact-nonlinear")
        self.assertEqual(draft.contract.objective.metric, "nmse_db")
        self.assertEqual(draft.contract.objective.direction, "minimize")
        self.assertEqual(draft.contract.objective.target, -41.0)
        self.assertTrue(draft.contract.capabilities.controlled_search)
        self.assertFalse(draft.contract.capabilities.model_plugin)
        self.assertEqual(draft.model_entrypoint, "model.py:BaselineModel")
        self.assertIn("domain_id", draft.inference_sources)
        self.assertIn("baseline_root", draft.inference_sources)
        self.assertTrue(any("not executed" in warning for warning in draft.warnings))

    def test_rejects_blank_primary_metric(self) -> None:
        with self.assertRaisesRegex(ValueError, "primary metric"):
            build_domain_draft(self.root, "python train.py", "   ", "minimize")

    def test_rejects_invalid_direction(self) -> None:
        with self.assertRaisesRegex(ValueError, "direction"):
            build_domain_draft(self.root, "python train.py", "nmse_db", "lower")

    def test_rejects_missing_baseline_root(self) -> None:
        with self.assertRaisesRegex(FileNotFoundError, "baseline root"):
            build_domain_draft(self.root / "missing", "python train.py", "nmse_db", "minimize")

    def test_rejects_model_entrypoint_that_escapes_baseline_root(self) -> None:
        with self.assertRaisesRegex(ValueError, "inside baseline root"):
            build_domain_draft(
                self.root,
                "python train.py",
                "nmse_db",
                "minimize",
                model_entrypoint="../outside.py:Model",
            )

    def test_rejects_obviously_dangerous_command_without_executing_it(self) -> None:
        sentinel = self.root / "must-not-exist"
        command = f'python -c "open(r\'{sentinel}\', \'w\').write(\'unsafe\')"'

        with self.assertRaisesRegex(ValueError, "unsafe baseline command"):
            build_domain_draft(self.root, command, "nmse_db", "minimize")

        self.assertFalse(sentinel.exists())

    def test_confirm_persists_only_a_generated_domain_package(self) -> None:
        draft = build_domain_draft(
            self.root,
            "python train.py --config configs/base.yaml",
            "nmse_db",
            "minimize",
        )
        generated_root = Path(self.tempdir.name) / "generated-domains"

        result = persist_domain_draft(
            draft,
            generated_root=generated_root,
            confirmed_by="test-reviewer",
        )

        self.assertEqual(result.parent.parent, generated_root.resolve())
        self.assertTrue((result / "domain.json").is_file())
        self.assertTrue((result / "README.md").is_file())
        self.assertFalse((self.root / "domain.json").exists())

    def test_static_analysis_materializes_and_verifies_baseline_contract(self) -> None:
        train = self.root / "train.py"
        train.write_text(
            """import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--width', type=int, default=8, choices=[4, 8, 16])
parser.add_argument('--activation', default='tanh', choices=['relu', 'tanh'])
parser.add_argument('--metrics-out', default='outputs/metrics.json')
parser.add_argument('--report-out', default='outputs/report.md')
args = parser.parse_args()
score = -40.0 - args.width / 10.0
metrics_path = Path(args.metrics_out)
report_path = Path(args.report_out)
metrics_path.parent.mkdir(parents=True, exist_ok=True)
metrics_path.write_text(json.dumps({'nmse_db': score}), encoding='utf-8')
report_path.write_text(f'# Result\\n\\nNMSE: {score} dB\\n', encoding='utf-8')
""",
            encoding="utf-8",
        )
        command = (
            f"{sys.executable} train.py --width 8 --activation tanh "
            "--metrics-out outputs/metrics.json --report-out outputs/report.md"
        )

        draft = build_domain_draft(
            self.root,
            command,
            "nmse_db",
            "minimize",
            target=-40.0,
        )

        fields = {item.name: item for item in draft.analysis.config_fields}
        self.assertEqual(fields["width"].choices, (4, 8, 16))
        self.assertEqual(fields["activation"].choices, ("relu", "tanh"))
        self.assertEqual(draft.analysis.metric_artifact, "outputs/metrics.json")
        self.assertEqual(
            {item.path for item in draft.contract.required_artifacts},
            {"outputs/metrics.json", "outputs/report.md"},
        )

        package = persist_domain_draft(
            draft,
            generated_root=Path(self.tempdir.name) / "generated-domains",
            confirmed_by="test-reviewer",
        )
        for filename in (
            "domain.json",
            "baseline_manifest.json",
            "config_schema.json",
            "tool_contract.json",
            "artifact_contract.json",
        ):
            self.assertTrue((package / filename).is_file(), filename)

        verification = verify_domain_baseline(draft, run_id="builder-test")

        self.assertEqual(verification.status, "completed")
        self.assertEqual(verification.metrics["nmse_db"], -40.8)
        self.assertEqual(
            set(verification.artifacts),
            {"outputs/metrics.json", "outputs/report.md"},
        )

    def test_wrong_metric_name_is_reported_as_filename_only_inference(self) -> None:
        train = self.root / "train.py"
        train.write_text(
            "import json\nfrom pathlib import Path\n"
            "Path('metrics.json').write_text(json.dumps({'nmse_db': -40.0}))\n",
            encoding="utf-8",
        )

        draft = build_domain_draft(
            self.root,
            "python train.py",
            "NMSE",
            "minimize",
            target=-40.0,
        )

        self.assertTrue(
            any(
                "primary metric NMSE was not found" in warning
                for warning in draft.analysis.warnings
            )
        )


if __name__ == "__main__":
    unittest.main()
