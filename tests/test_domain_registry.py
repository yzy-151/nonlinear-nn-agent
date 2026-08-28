from __future__ import annotations

import unittest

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


if __name__ == "__main__":
    unittest.main()
