"""Domain plugins that decouple the Agent Harness from specific experiment domains."""

from nonlinear_agent.domains.base import DomainPlugin
from nonlinear_agent.domains.contracts import DomainContract
from nonlinear_agent.domains.registry import DomainRegistry, build_default_domain_registry

__all__ = [
    "DomainContract",
    "DomainPlugin",
    "DomainRegistry",
    "build_default_domain_registry",
]
