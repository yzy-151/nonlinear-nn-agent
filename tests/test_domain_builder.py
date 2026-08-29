"""TDD coverage for the static-only Domain Builder draft helper."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from nonlinear_agent.domains.builder import build_domain_draft, persist_domain_draft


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


if __name__ == "__main__":
    unittest.main()
