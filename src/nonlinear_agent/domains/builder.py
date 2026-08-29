"""Static-only helper for drafting a reviewable experiment domain contract.

This module deliberately does not execute a baseline command, import project
code, or persist any generated contract.  It only validates user-supplied
metadata and records exactly where each draft field came from.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from dataclasses import asdict
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
from typing import Any, Dict, Optional, Union

from nonlinear_agent.domains.contracts import (
    ArtifactSpec,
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
class BaselineConfigField:
    """One CLI-backed configuration field found by static AST inspection."""

    name: str
    option: str
    value_type: str
    default: Any = None
    choices: tuple[Any, ...] = ()
    command_value: Any = None
    source: str = ""


@dataclass(frozen=True)
class BaselineArtifact:
    """One statically discovered baseline output."""

    name: str
    path: str
    kind: str
    required: bool
    source: str


@dataclass(frozen=True)
class BaselineAnalysis:
    """Reviewable facts extracted without importing or executing user code."""

    entry_script: str | None
    source_files: tuple[dict[str, str], ...]
    config_fields: tuple[BaselineConfigField, ...]
    metric_artifact: str | None
    artifacts: tuple[BaselineArtifact, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class BaselineVerification:
    """Evidence returned by the explicit trusted-local verification step."""

    status: str
    backend: str
    security_boundary: bool
    metrics: dict[str, float]
    artifacts: tuple[str, ...]
    stdout: str
    stderr: str
    elapsed_seconds: float


@dataclass(frozen=True)
class DomainDraft:
    """An in-memory contract proposal that still requires human confirmation."""

    contract: DomainContract
    baseline_root: Path
    baseline_command: str
    model_entrypoint: Optional[str]
    analysis: BaselineAnalysis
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
    analysis = _inspect_baseline(root, command, metric)

    domain_id = _domain_id_from_directory(root.name)
    display_name = domain_id.replace("-", " ").title()
    objective = ObjectiveSpec(metric, validated_direction, target)
    contract = DomainContract(
        domain_id=domain_id,
        display_name=display_name,
        version="draft-1",
        objective=objective,
        capabilities=DomainCapabilities(controlled_search=True),
        required_artifacts=tuple(
            ArtifactSpec(item.name, item.path, item.kind, item.required)
            for item in analysis.artifacts
        ),
        observations=(ObservationSpec(metric, required=True),),
    )

    sources = {
        "baseline_root": "User supplied path; existence and directory type checked statically.",
        "baseline_command": "User supplied command; parsed statically only and never executed.",
        "domain_id": "Derived from the baseline root directory name.",
        "display_name": "Derived from the generated domain id.",
        "objective.metric": (
            f"User supplied metric; statically linked to {analysis.metric_artifact}."
            if analysis.metric_artifact
            else "User supplied primary metric; no static output binding was found."
        ),
        "objective.direction": "User supplied optimization direction.",
        "objective.target": "User supplied target." if target is not None else "No target supplied.",
        "capabilities": "Conservative default: controlled search only.",
        "observations": "Primary metric recorded as a required observation from user input.",
        "config_schema": "Derived from argparse.add_argument calls in the entry script.",
        "artifacts": "Derived from static output-write calls; existence is still unverified.",
    }
    if entrypoint is not None:
        sources["model_entrypoint"] = (
            "User supplied relative entrypoint; path was checked statically inside baseline root."
        )

    warnings = [
        "Baseline command was not executed; output metrics, artifacts, and data shapes are unverified.",
        "The primary metric and optimization direction are user assertions and require reviewer confirmation.",
        "This preview is not active until a reviewer confirms its immutable metadata package.",
    ]
    warnings.extend(analysis.warnings)
    if not analysis.artifacts:
        warnings.append("No output artifact contract was inferred from static inspection.")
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
        analysis=analysis,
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
        "analysis": asdict(draft.analysis),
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
    _write_json(
        destination / "baseline_manifest.json",
        {
            "schema_version": 1,
            "entry_script": draft.analysis.entry_script,
            "command": draft.baseline_command,
            "argv": _command_tokens(draft.baseline_command),
            "source_files": list(draft.analysis.source_files),
            "model_entrypoint": draft.model_entrypoint,
            "execution_policy": {
                "preview_executes_code": False,
                "verification_backend": "trusted_local",
                "security_boundary": False,
            },
        },
    )
    schema = _config_schema(draft.analysis.config_fields)
    _write_json(destination / "config_schema.json", schema)
    _write_json(
        destination / "tool_contract.json",
        {
            "schema_version": 1,
            "tools": [
                {
                    "name": "run_baseline",
                    "description": "Run the reviewed baseline command and collect declared artifacts.",
                    "input_schema": schema,
                    "command": _command_tokens(draft.baseline_command),
                    "error_policy": "return_structured_failure",
                }
            ],
        },
    )
    _write_json(
        destination / "artifact_contract.json",
        {
            "schema_version": 1,
            "objective": asdict(draft.contract.objective),
            "metric_artifact": draft.analysis.metric_artifact,
            "artifacts": [asdict(item) for item in draft.analysis.artifacts],
        },
    )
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


def verify_domain_baseline(
    draft: DomainDraft,
    *,
    run_id: str = "domain-baseline-verification",
    timeout_seconds: float = 120.0,
) -> BaselineVerification:
    """Explicitly execute a reviewed baseline and validate declared outputs.

    This is intentionally separate from preview/confirm. It uses the trusted
    local backend and therefore must only be called for code the user trusts.
    """
    from nonlinear_agent.execution_backends import ExecutionRequest, LocalProcessBackend

    root = draft.baseline_root.resolve()
    result = LocalProcessBackend().run(
        ExecutionRequest(
            run_id=run_id,
            command=tuple(_command_tokens(draft.baseline_command)),
            workspace=root,
            output_dir=root,
            timeout_seconds=timeout_seconds,
        )
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"baseline verification failed with exit code {result.returncode}: "
            f"{result.stderr.strip()}"
        )

    missing: list[str] = []
    verified: list[str] = []
    for artifact in draft.analysis.artifacts:
        path = _inside_root(root, artifact.path, "artifact")
        if not path.is_file():
            if artifact.required:
                missing.append(artifact.path)
            continue
        verified.append(artifact.path)
    if missing:
        raise RuntimeError("baseline verification missing artifacts: " + ", ".join(missing))
    if not draft.analysis.metric_artifact:
        raise RuntimeError("baseline verification has no statically bound metric artifact")

    metric_path = _inside_root(root, draft.analysis.metric_artifact, "metric artifact")
    try:
        payload = json.loads(metric_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"cannot read metric artifact: {metric_path}") from exc
    raw_metrics = payload.get("metrics", payload) if isinstance(payload, dict) else {}
    value = raw_metrics.get(draft.contract.objective.metric)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RuntimeError(
            f"metric artifact does not contain numeric {draft.contract.objective.metric}"
        )
    return BaselineVerification(
        status="completed",
        backend=result.backend,
        security_boundary=result.security_boundary,
        metrics={draft.contract.objective.metric: float(value)},
        artifacts=tuple(verified),
        stdout=result.stdout,
        stderr=result.stderr,
        elapsed_seconds=result.elapsed_seconds,
    )


def _validate_baseline_root(value: Union[str, Path]) -> Path:
    raw_path = Path(value).expanduser()
    if ".." in raw_path.parts:
        raise ValueError("baseline root must not contain parent path traversal")
    if not raw_path.exists():
        raise FileNotFoundError(f"baseline root does not exist: {raw_path}")
    if not raw_path.is_dir():
        raise ValueError(f"baseline root must be a directory: {raw_path}")
    return raw_path.resolve()


def _inspect_baseline(root: Path, command: str, primary_metric: str) -> BaselineAnalysis:
    tokens = _command_tokens(command)
    command_values = _command_option_values(tokens)
    entry_script = _entry_script(root, tokens)
    warnings: list[str] = []
    if entry_script is None:
        return BaselineAnalysis(
            entry_script=None,
            source_files=(),
            config_fields=(),
            metric_artifact=None,
            artifacts=(),
            warnings=("No Python entry script was found in the baseline command.",),
        )

    source_path = root / entry_script
    source = source_path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=entry_script)
    except SyntaxError as exc:
        return BaselineAnalysis(
            entry_script=entry_script,
            source_files=(_source_manifest(root, source_path),),
            config_fields=(),
            metric_artifact=None,
            artifacts=(),
            warnings=(f"Entry script could not be parsed statically: {exc.msg}.",),
        )

    fields = _argparse_fields(tree, entry_script, command_values)
    path_bindings = _path_bindings(tree, command_values)
    artifact_map: dict[str, BaselineArtifact] = {}
    metric_artifact: str | None = None
    metric_bound_by_name = False
    metric_artifact_inferred_by_filename = False
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr not in {"write_text", "write_bytes", "savefig", "to_csv", "to_json"}:
            continue
        path = _resolve_output_path(node.func.value, command_values, path_bindings)
        if not path:
            continue
        normalized = _relative_output_path(path)
        kind = _artifact_kind(normalized)
        contains_metric = any(
            isinstance(item, ast.Constant) and item.value == primary_metric
            for item in ast.walk(node)
        )
        artifact = BaselineArtifact(
            name=_unique_artifact_name(normalized, artifact_map),
            path=normalized,
            kind=kind,
            required=True,
            source=f"{entry_script}:{getattr(node, 'lineno', 0)}",
        )
        artifact_map[normalized] = artifact
        if contains_metric:
            metric_artifact = normalized
            metric_bound_by_name = True
        elif (
            metric_artifact is None
            and kind == "json"
            and "metric" in Path(normalized).stem.lower()
        ):
            metric_artifact = normalized
            metric_artifact_inferred_by_filename = True

    if not fields:
        warnings.append("No argparse configuration fields were found statically.")
    if not artifact_map:
        warnings.append("No supported output-write calls were found statically.")
    if artifact_map and metric_artifact is None:
        warnings.append(
            f"Artifacts were found, but none was statically linked to metric {primary_metric}."
        )
    elif metric_artifact_inferred_by_filename and not metric_bound_by_name:
        warnings.append(
            f"Metric artifact {metric_artifact} was inferred only from its filename; "
            f"primary metric {primary_metric} was not found in the output-writing code."
        )
    return BaselineAnalysis(
        entry_script=entry_script,
        source_files=(_source_manifest(root, source_path),),
        config_fields=tuple(fields),
        metric_artifact=metric_artifact,
        artifacts=tuple(artifact_map.values()),
        warnings=tuple(warnings),
    )


def _argparse_fields(
    tree: ast.AST,
    entry_script: str,
    command_values: dict[str, str],
) -> list[BaselineConfigField]:
    fields: list[BaselineConfigField] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr != "add_argument" or not node.args:
            continue
        option = _literal(node.args[0])
        if not isinstance(option, str) or not option.startswith("--"):
            continue
        keywords = {item.arg: item.value for item in node.keywords if item.arg}
        name = option[2:].replace("-", "_")
        value_type = _type_name(keywords.get("type"))
        default = _literal(keywords.get("default"))
        raw_choices = _literal(keywords.get("choices"))
        choices = tuple(raw_choices) if isinstance(raw_choices, (list, tuple)) else ()
        command_value = _coerce_value(command_values.get(name), value_type)
        fields.append(
            BaselineConfigField(
                name=name,
                option=option,
                value_type=value_type,
                default=default,
                choices=choices,
                command_value=command_value,
                source=f"{entry_script}:{getattr(node, 'lineno', 0)}",
            )
        )
    return fields


def _entry_script(root: Path, tokens: list[str]) -> str | None:
    for token in tokens[1:]:
        if not token.lower().endswith(".py"):
            continue
        candidate = Path(token)
        if candidate.is_absolute() or ".." in candidate.parts:
            continue
        resolved = (root / candidate).resolve()
        try:
            resolved.relative_to(root)
        except ValueError:
            continue
        if resolved.is_file():
            return candidate.as_posix()
    return None


def _command_tokens(command: str) -> list[str]:
    return [token.strip('"\'') for token in shlex.split(command, posix=False)]


def _command_option_values(tokens: list[str]) -> dict[str, str]:
    values: dict[str, str] = {}
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.startswith("--"):
            key = token[2:].replace("-", "_")
            if "=" in key:
                key, value = key.split("=", 1)
                values[key] = value
            elif index + 1 < len(tokens) and not tokens[index + 1].startswith("-"):
                values[key] = tokens[index + 1]
                index += 1
        index += 1
    return values


def _path_bindings(tree: ast.AST, command_values: dict[str, str]) -> dict[str, str]:
    bindings: dict[str, str] = {}
    assignments = [item for item in ast.walk(tree) if isinstance(item, ast.Assign)]
    for _ in range(len(assignments) + 1):
        changed = False
        for node in assignments:
            if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                continue
            value = _resolve_output_path(node.value, command_values, bindings)
            if value is not None and bindings.get(node.targets[0].id) != value:
                bindings[node.targets[0].id] = value
                changed = True
        if not changed:
            break
    return bindings


def _resolve_output_path(
    node: ast.AST,
    command_values: dict[str, str],
    path_bindings: dict[str, str] | None = None,
) -> str | None:
    if isinstance(node, ast.Name):
        return (path_bindings or {}).get(node.id)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Path":
        if not node.args:
            return None
        return _resolve_path_value(node.args[0], command_values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left = _resolve_output_path(node.left, command_values, path_bindings) or _resolve_path_value(node.left, command_values)
        right = _resolve_path_value(node.right, command_values)
        if left and right:
            return (Path(left) / right).as_posix()
    return None


def _resolve_path_value(node: ast.AST, command_values: dict[str, str]) -> str | None:
    value = _literal(node)
    if isinstance(value, str):
        return value
    if (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "args"
    ):
        return command_values.get(node.attr)
    return None


def _relative_output_path(value: str) -> str:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("statically inferred artifact path must remain inside baseline root")
    return path.as_posix()


def _artifact_kind(path: str) -> str:
    suffix = Path(path).suffix.lower()
    if suffix == ".json":
        return "json"
    if suffix in {".png", ".jpg", ".jpeg", ".svg"}:
        return "image"
    if suffix in {".md", ".txt"}:
        return "text"
    if suffix in {".csv", ".tsv"}:
        return "table"
    if suffix == ".pdf":
        return "pdf"
    return "file"


def _unique_artifact_name(path: str, existing: dict[str, BaselineArtifact]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", Path(path).stem.lower()).strip("-") or "artifact"
    used = {item.name for item in existing.values()}
    if base not in used:
        return base
    index = 2
    while f"{base}-{index}" in used:
        index += 1
    return f"{base}-{index}"


def _source_manifest(root: Path, path: Path) -> dict[str, str]:
    return {
        "path": path.relative_to(root).as_posix(),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def _literal(node: ast.AST | None) -> Any:
    if node is None:
        return None
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError):
        return None


def _type_name(node: ast.AST | None) -> str:
    if isinstance(node, ast.Name) and node.id in {"int", "float", "str", "bool"}:
        return node.id
    return "str"


def _coerce_value(value: str | None, value_type: str) -> Any:
    if value is None:
        return None
    converters = {"int": int, "float": float, "str": str}
    try:
        return converters.get(value_type, str)(value)
    except (TypeError, ValueError):
        return value


def _config_schema(fields: tuple[BaselineConfigField, ...]) -> dict[str, Any]:
    type_map = {"int": "integer", "float": "number", "str": "string", "bool": "boolean"}
    properties: dict[str, Any] = {}
    for field in fields:
        spec: dict[str, Any] = {
            "type": type_map.get(field.value_type, "string"),
            "x-cli-option": field.option,
            "x-source": field.source,
        }
        if field.default is not None:
            spec["default"] = field.default
        if field.choices:
            spec["enum"] = list(field.choices)
        if field.command_value is not None:
            spec["x-baseline-value"] = field.command_value
        properties[field.name] = spec
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object", "properties": properties, "additionalProperties": False}


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _inside_root(root: Path, relative: str, label: str) -> Path:
    path = (root / relative).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise RuntimeError(f"{label} escaped baseline root") from exc
    return path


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
