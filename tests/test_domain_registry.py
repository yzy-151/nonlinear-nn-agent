from __future__ import annotations

import unittest
import json
import tempfile
from pathlib import Path

from nonlinear_agent.domains.contracts import (
    ArtifactSpec,
    DomainCapabilities,
    DomainContract,
    ObjectiveSpec,
)
from nonlinear_agent.domains.registry import DomainRegistry, build_default_domain_registry


class _Domain:
    def __init__(self, name: str = "example-domain") -> None:
        self.name = name

    def domain_contract(self) -> DomainContract:
        return DomainContract(
            domain_id=self.name,
            display_name="Example Domain",
            version="1",
            objective=ObjectiveSpec("score", "minimize"),
            capabilities=DomainCapabilities(controlled_search=True),
            required_artifacts=(ArtifactSpec("metrics", "metrics.json", "json"),),
        )


class TestDomainRegistry(unittest.TestCase):
    def test_resolves_canonical_id_and_alias(self):
        registry = DomainRegistry()
        domain = _Domain()
        registry.register(domain, aliases=("example",))

        self.assertIs(registry.resolve("example-domain"), domain)
        self.assertIs(registry.resolve("example"), domain)

    def test_unknown_domain_fails_closed(self):
        registry = DomainRegistry()

        with self.assertRaisesRegex(KeyError, "unknown domain"):
            registry.resolve("does-not-exist")

    def test_duplicate_alias_is_rejected(self):
        registry = DomainRegistry()
        registry.register(_Domain("first"), aliases=("shared",))

        with self.assertRaisesRegex(ValueError, "already registered"):
            registry.register(_Domain("second"), aliases=("shared",))

    def test_contract_rejects_unsafe_research_capability(self):
        with self.assertRaisesRegex(ValueError, "research_sandbox"):
            DomainCapabilities(research_sandbox=True, model_plugin=False)

    def test_default_registry_contains_builtin_domains(self):
        registry = build_default_domain_registry()

        self.assertEqual(
            set(registry.domain_ids()),
            {
                "nonlinear-modeling",
                "synthetic-regression",
                "pim-cancellation",
                "register-config",
            },
        )
        self.assertEqual(registry.resolve("synthetic").name, "synthetic-regression")

    def test_workspace_registry_loads_latest_confirmed_generated_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / "generated-domains" / "quality-demo" / "rev-a"
            package.mkdir(parents=True)
            (package / "domain.json").write_text(
                json.dumps(
                    {
                        "status": "confirmed",
                        "contract": {
                            "domain_id": "quality-demo",
                            "display_name": "Quality Demo",
                            "version": "draft-1",
                            "objective": {
                                "metric": "quality_score",
                                "direction": "maximize",
                                "target": 0.9,
                                "unit": "%",
                            },
                            "capabilities": {"controlled_search": True},
                            "required_artifacts": [
                                {"name": "metrics", "path": "outputs/metrics.json", "kind": "json", "required": True}
                            ],
                            "observations": [
                                {"name": "quality_score", "kind": "scalar", "unit": "%", "required": True}
                            ],
                        },
                        "baseline": {"root": str(root), "command": "python train.py"},
                        "analysis": {"config_fields": []},
                    }
                ),
                encoding="utf-8",
            )
            (package / "config_schema.json").write_text(
                json.dumps({"type": "object", "properties": {}}), encoding="utf-8"
            )

            registry = build_default_domain_registry(root)
            generated = registry.resolve("quality-demo")

        self.assertEqual(registry.contract("quality-demo").objective.metric, "quality_score")
        self.assertEqual(generated.default_constraints()["metric"], "quality_score")


if __name__ == "__main__":
    unittest.main()
