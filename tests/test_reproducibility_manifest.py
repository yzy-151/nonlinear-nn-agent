import json
import sys
import tempfile
import unittest
from pathlib import Path

from nonlinear_agent.domains.contracts import DomainContract, ObjectiveSpec
from nonlinear_agent.reproducibility import (
    build_reproducibility_manifest,
    write_reproducibility_manifest,
)


class ReproducibilityManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = DomainContract(
            domain_id="synthetic-regression",
            display_name="Synthetic Regression",
            version="1.0",
            objective=ObjectiveSpec(metric="val_mse", direction="minimize", target=0.01),
        )

    def test_builds_a_traceable_manifest_for_a_completed_run(self) -> None:
        manifest = build_reproducibility_manifest(
            domain_contract=self.contract,
            seed=17,
            budget={"max_experiments": 9, "cost_budget_usd": 0.25},
            outcome={"status": "completed", "metrics": {"val_mse": 0.008}},
            latency_ms=1234.5,
            cost_usd=0.0123,
            commit="abc123",
        )

        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(manifest["source"]["commit"], "abc123")
        self.assertEqual(manifest["runtime"]["python_version"], ".".join(map(str, sys.version_info[:3])))
        self.assertEqual(len(manifest["runtime"]["environment_fingerprint"]), 64)
        self.assertEqual(manifest["domain_contract"]["domain_id"], "synthetic-regression")
        self.assertEqual(manifest["seed"], 17)
        self.assertEqual(manifest["budget"]["max_experiments"], 9)
        self.assertEqual(manifest["outcome"]["metrics"]["val_mse"], 0.008)
        self.assertEqual(manifest["observability"], {"latency_ms": 1234.5, "cost_usd": 0.0123})

    def test_redacts_secrets_before_returning_or_writing_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            written = write_reproducibility_manifest(
                path,
                domain_contract=self.contract,
                seed=42,
                budget={"authorization": "Bearer top-secret", "token_budget": 1000},
                outcome={
                    "api_key": "sk-should-not-leak",
                    "nested": {"password": "not-for-disk", "note": "safe"},
                    "raw": "token=abcdef; key=sk-another-secret",
                },
                latency_ms=1.0,
                cost_usd=0.0,
                commit="clean",
            )
            payload = json.loads(path.read_text(encoding="utf-8"))

        serialized = json.dumps(payload, sort_keys=True)
        self.assertEqual(written, payload)
        self.assertIn("[REDACTED]", serialized)
        self.assertNotIn("top-secret", serialized)
        self.assertNotIn("should-not-leak", serialized)
        self.assertNotIn("not-for-disk", serialized)
        self.assertNotIn("another-secret", serialized)
        self.assertEqual(payload["outcome"]["nested"]["note"], "safe")


if __name__ == "__main__":
    unittest.main()
