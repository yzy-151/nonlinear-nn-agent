"""Static-only helper for drafting a reviewable experiment domain contract.

This module deliberately does not execute a baseline command, import project
code, or persist any generated contract.  It only validates user-supplied
metadata and records exactly where each draft field came from.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import asdict
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
from typing import Dict, Optional, Union

from nonlinear_agent.domains.contracts import (
    DomainCapabilities,
    DomainContract,
    ObjectiveSpec,
    ObservationSpec,
)


_DANGEROUS_EXECUTABLES = {
    "bash",
    "certutil",
    "cmd",
    "curl",
    "del",
    "erase",
    "fish",
    "format",
    "iwr",
    "invoke-webrequest",
    "pwsh",
    "powershell",
    "reboot",
    "rm",
    "rmdir",
    "shutdown",
    "sh",
    "wget",
    "zsh",
}
_DANGEROUS_ARGUMENTS = {"-c", "/c", "-command", "-encodedcommand"}
_SHELL_SYNTAX = (";", "|", "&", ">", "<", "`", "$(", "\n", "\r")


@dataclass(frozen=True)
class DomainDraft:
    """An in-memory contract proposal that still requires human confirmation."""

    contract: DomainContract
    baseline_root: Path
    baseline_command: str
    model_entrypoint: Optional[str]
    inference_sources: Dict[str, str]
    warnings: tuple[str, ...]


def build_domain_draft(
    baseline_root: Union[str, Path],
    baseline_command: str,
    primary_metric: str,
    direction: str,
    *,
    target: Optional[float] = None,
    model_entrypoint: Optional[str] = None,
) -> DomainDraft:
    """Validate metadata and return a conservative, review-only domain draft.

    ``baseline_command`` is parsed only to reject obvious shell or destructive
    forms.  It is never executed, and no baseline file is modified.
    """

    root = _validate_baseline_root(baseline_root)
    metric = _validate_metric(primary_metric)
    validated_direction = _validate_direction(direction)
    _validate_target(target)
    command = _validate_baseline_command(baseline_command)
    entrypoint = _validate_model_entrypoint(root, model_entrypoint)

    domain_id = _domain_id_from_directory(root.name)
    display_name = domain_id.replace("-", " ").title()
    objective = ObjectiveSpec(metric, validated_direction, target)
    contract = DomainContract(
        domain_id=domain_id,
        display_name=display_name,
        version="draft-1",
        objective=objective,
        capabilities=DomainCapabilities(controlled_search=True),
        observations=(ObservationSpec(metric, required=True),),
    )

    sources = {
        "baseline_root": "User supplied path; existence and directory type checked statically.",
        "baseline_command": "User supplied command; parsed statically only and never executed.",
        "domain_id": "Derived from the baseline root directory name.",
        "display_name": "Derived from the generated domain id.",
        "objective.metric": "User supplied primary metric; runtime output was not inspected.",
        "objective.direction": "User supplied optimization direction.",
        "objective.target": "User supplied target." if target is not None else "No target supplied.",
        "capabilities": "Conservative default: controlled search only.",
        "observations": "Primary metric recorded as a required observation from user input.",
    }
    if entrypoint is not None:
        sources["model_entrypoint"] = (
            "User supplied relative entrypoint; path was checked statically inside baseline root."
        )

    warnings = [
        "Baseline command was not executed; output metrics, artifacts, and data shapes are unverified.",
        "The primary metric and optimization direction are user assertions and require reviewer confirmation.",
        "No output artifact contract was inferred from static inspection.",
        "This preview is not active until a reviewer confirms its immutable metadata package.",
    ]
    if entrypoint is None:
        warnings.append(
            "No model entrypoint was supplied; model-plugin generation remains disabled."
        )
    else:
        warnings.append(
            "The model entrypoint exists, but its interface was not imported or verified."
        )

    return DomainDraft(
        contract=contract,
        baseline_root=root,
        baseline_command=command,
        model_entrypoint=entrypoint,
        inference_sources=sources,
        warnings=tuple(warnings),
    )


def persist_domain_draft(
    draft: DomainDraft,
    *,
    generated_root: Union[str, Path],
    confirmed_by: str,
) -> Path:
    """Persist a confirmed draft as an immutable generated-domain revision.

    The baseline tree is never modified. The revision ID is content-addressed,
    so confirming the same reviewed draft is idempotent.
    """
    reviewer = str(confirmed_by or "").strip()
    if not reviewer:
        raise ValueError("confirmed_by must not be blank")
    root = Path(generated_root).expanduser().resolve()
    payload = {
        "schema_version": 1,
        "status": "confirmed",
        "confirmed_by": reviewer,
        "contract": asdict(draft.contract),
        "baseline": {
            "root": str(draft.baseline_root),
            "command": draft.baseline_command,
            "model_entrypoint": draft.model_entrypoint,
        },
        "inference_sources": dict(draft.inference_sources),
        "warnings": list(draft.warnings),
    }
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    revision = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]
    destination = (root / draft.contract.domain_id / revision).resolve()
    try:
        destination.relative_to(root)
    except ValueError as exc:
        raise ValueError("generated domain path must remain inside generated_root") from exc
    if destination.is_dir():
        return destination

    destination.mkdir(parents=True, exist_ok=False)
    domain_path = destination / "domain.json"
    temporary = destination / "domain.json.tmp"
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, domain_path)
    (destination / "README.md").write_text(
        "# Generated Domain Draft\n\n"
        f"- Domain: `{draft.contract.domain_id}`\n"
        f"- Revision: `{revision}`\n"
        f"- Confirmed by: `{reviewer}`\n\n"
        "This package records reviewed metadata only. The baseline command was "
        "not executed during onboarding, and the baseline source tree was not modified.\n",
        encoding="utf-8",
    )
    return destination


def _validate_baseline_root(value: Union[str, Path]) -> Path:
    raw_path = Path(value).expanduser()
    if ".." in raw_path.parts:
        raise ValueError("baseline root must not contain parent path traversal")
    if not raw_path.exists():
        raise FileNotFoundError(f"baseline root does not exist: {raw_path}")
    if not raw_path.is_dir():
        raise ValueError(f"baseline root must be a directory: {raw_path}")
    return raw_path.resolve()


def _validate_metric(value: str) -> str:
    metric = str(value or "").strip()
    if not metric:
        raise ValueError("primary metric must not be blank")
    return metric


def _validate_direction(value: str) -> str:
    direction = str(value or "").strip().lower()
    if direction not in {"minimize", "maximize"}:
        raise ValueError("direction must be 'minimize' or 'maximize'")
    return direction


def _validate_target(value: Optional[float]) -> None:
    if value is None:
        return
    if isinstance(value, bool):
        raise ValueError("target must be a finite number")
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("target must be a finite number") from exc
    if not math.isfinite(numeric):
        raise ValueError("target must be a finite number")


def _validate_baseline_command(value: str) -> str:
    command = str(value or "").strip()
    if not command:
        raise ValueError("baseline command must not be blank")
    if any(token in command for token in _SHELL_SYNTAX):
        raise ValueError("unsafe baseline command: shell syntax is not allowed")
    try:
        tokens = shlex.split(command, posix=False)
    except ValueError as exc:
        raise ValueError("unsafe baseline command: invalid quoting") from exc
    if not tokens:
        raise ValueError("baseline command must not be blank")

    executable = Path(tokens[0].strip('"\'')).name.lower()
    normalized_executable = executable.removesuffix(".exe")
    normalized_arguments = {token.lower() for token in tokens[1:]}
    if normalized_executable in _DANGEROUS_EXECUTABLES:
        raise ValueError("unsafe baseline command: dangerous executable is not allowed")
    if _DANGEROUS_ARGUMENTS.intersection(normalized_arguments):
        raise ValueError("unsafe baseline command: code-evaluation arguments are not allowed")
    return command


def _validate_model_entrypoint(root: Path, value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    entrypoint = value.strip()
    if not entrypoint:
        raise ValueError("model entrypoint must not be blank")

    relative_path, separator, symbol = entrypoint.partition(":")
    if not separator or not symbol.strip():
        raise ValueError("model entrypoint must use '<relative.py>:<symbol>'")
    candidate_path = Path(relative_path)
    if candidate_path.is_absolute() or ".." in candidate_path.parts:
        raise ValueError("model entrypoint must remain inside baseline root")
    if candidate_path.suffix != ".py":
        raise ValueError("model entrypoint must reference a Python file")

    resolved = (root / candidate_path).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("model entrypoint must remain inside baseline root") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"model entrypoint file does not exist: {candidate_path}")
    return f"{candidate_path.as_posix()}:{symbol.strip()}"


def _domain_id_from_directory(name: str) -> str:
    domain_id = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not domain_id:
        raise ValueError("baseline root directory name cannot produce a domain id")
    return domain_id
