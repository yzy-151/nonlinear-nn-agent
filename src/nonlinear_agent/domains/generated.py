"""Runtime adapter for a reviewed Domain Builder package."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

from nonlinear_agent.domains.contracts import ArtifactSpec, DomainCapabilities, DomainContract, ObjectiveSpec, ObservationSpec
from nonlinear_agent.tools import ToolCall, ToolRegistry, ToolSpec


class GeneratedBaselineDomain:
    """Expose a confirmed baseline package through the normal DomainPlugin port."""

    def __init__(self, package_root: Path | str, workspace: Path | str) -> None:
        self.package_root = Path(package_root).resolve()
        self.workspace = Path(workspace).resolve()
        self._payload = _read_json(self.package_root / "domain.json")
        if self._payload.get("status") != "confirmed":
            raise ValueError("generated domain package is not confirmed")
        self._schema = _read_json(self.package_root / "config_schema.json")
        self._contract = _contract_from_dict(dict(self._payload["contract"]))
        self.name = self._contract.domain_id
        baseline = dict(self._payload.get("baseline") or {})
        self._baseline_root = Path(str(baseline.get("root") or "")).resolve()
        try:
            self._baseline_root.relative_to(self.workspace)
        except ValueError as exc:
            raise ValueError("generated baseline root is outside workspace") from exc
        self._command = str(baseline.get("command") or "").strip()
        if not self._command:
            raise ValueError("generated domain baseline command is blank")

    def domain_contract(self) -> DomainContract:
        return self._contract

    def planner_instructions(self) -> str:
        return (
            f"Optimize {self._contract.objective.metric} using only the reviewed "
            "generated-domain config fields and declared values. Use "
            "implementation_source=domain_config."
        )

    def design_space(self) -> dict[str, list[object]]:
        result: dict[str, list[object]] = {}
        for name, spec in dict(self._schema.get("properties") or {}).items():
            values = list(spec.get("enum") or [])
            if not values and spec.get("type") in {"integer", "number", "boolean"}:
                value = spec.get("x-baseline-value", spec.get("default"))
                if value is not None:
                    values = [value]
            if values:
                result[str(name)] = values
        return result

    def validate_candidate(self, overrides: dict[str, object], parameter_count_max: int = 4000) -> list[str]:
        del parameter_count_max
        design = self.design_space()
        errors: list[str] = []
        unknown = sorted(set(overrides) - set(design))
        if unknown:
            errors.append("unknown generated-domain fields: " + ", ".join(unknown))
        for name, value in overrides.items():
            if name in design and value not in design[name]:
                errors.append(f"{name} must be one of {design[name]}")
        return errors

    def build_tool_registry(self, workspace: Path, default_timeout_seconds: float = 300.0) -> ToolRegistry:
        registry = ToolRegistry(default_timeout_seconds=default_timeout_seconds)
        registry.register(
            "run_baseline",
            lambda config, run_id: self._run_baseline(
                config,
                run_id,
                workspace,
                timeout_seconds=default_timeout_seconds,
            ),
            ToolSpec(
                name="run_baseline",
                description="Run the reviewed baseline command for this generated domain.",
                input_schema=self._schema,
                category="experiment",
                error_policy="return_error",
            ),
        )
        return registry

    def primary_metric(self) -> str:
        return self._contract.objective.metric

    def is_better(self, candidate: dict, incumbent: dict) -> bool:
        metric = self.primary_metric()
        return self._contract.objective.is_better(float(candidate[metric]), float(incumbent[metric]))

    def default_base_config(self) -> str:
        return self.package_root.relative_to(self.workspace).as_posix() + "/domain.json"

    def default_constraints(self) -> dict[str, Any]:
        return {"metric": self.primary_metric(), "direction": self._contract.objective.direction, "target": self._contract.objective.target}

    def dataset_fingerprint(self) -> str:
        manifests = dict(self._payload.get("analysis") or {}).get("source_files") or []
        raw = json.dumps(manifests, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def historical_priors(self) -> list[Any]:
        return []

    def build_harness_spec(self, session_id: str, base_config: str, overrides: dict, constraints: dict, timeout_seconds: float):
        from nonlinear_agent.server import HarnessRunSpec

        del base_config, constraints
        return HarnessRunSpec(
            session_id=session_id,
            base_config=self.default_base_config(),
            output_dir=f"reports/{session_id}/execution",
            epochs=0,
            nmse_threshold_db=float(self._contract.objective.target or 0.0),
            timeout_seconds=timeout_seconds,
            overrides=dict(overrides),
        )

    def build_harness_steps(self, spec, workspace):
        del workspace
        return [ToolCall(name="run_baseline", args={"config": dict(spec.overrides), "run_id": spec.session_id}, timeout_seconds=spec.timeout_seconds)]

    def display_metric_names(self) -> set[str]:
        return {item.name for item in self._contract.observations} | {self.primary_metric()}

    def display_metric_unit(self) -> str:
        return self._contract.objective.unit

    def display_metric_lower_is_better(self) -> bool:
        return self._contract.objective.direction == "minimize"

    def artifact_preview_patterns(self) -> list[str]:
        return [item.path for item in self._contract.required_artifacts]

    def allowed_override_fields(self) -> set[str]:
        return set(self.design_space())

    def planner_allowed_tools(self) -> list[str]:
        return ["run_baseline"]

    def _run_baseline(
        self,
        config: dict[str, Any],
        run_id: str,
        workspace: Path | str,
        timeout_seconds: float,
    ) -> dict[str, Any]:
        errors = self.validate_candidate(config)
        if errors:
            raise ValueError("; ".join(errors))
        command = _command_with_config(self._command, self._schema, config)
        completed = subprocess.run(
            command,
            cwd=self._baseline_root,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(f"baseline exited {completed.returncode}: {completed.stderr.strip()}")
        analysis = dict(self._payload.get("analysis") or {})
        metric_path = self._baseline_root / str(analysis.get("metric_artifact") or "")
        metrics_payload = _read_json(metric_path)
        metrics = metrics_payload.get("metrics", metrics_payload)
        metric = self.primary_metric()
        if not isinstance(metrics.get(metric), (int, float)):
            raise RuntimeError(f"metric artifact does not contain numeric {metric}")
        workspace_root = Path(workspace).resolve()
        output_root = workspace_root / "reports" / run_id / "execution"
        artifacts: list[str] = []
        for artifact in self._contract.required_artifacts:
            source = (self._baseline_root / artifact.path).resolve()
            if not source.is_file():
                if artifact.required:
                    raise RuntimeError(f"baseline missing required artifact {artifact.path}")
                continue
            destination = (output_root / artifact.path).resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            artifacts.append(destination.relative_to(workspace_root).as_posix())
        return {"metrics": {str(key): value for key, value in metrics.items()}, "artifacts": artifacts, "domain_id": self.name, "command": command, "stdout": completed.stdout, "stderr": completed.stderr}


def _command_with_config(command: str, schema: dict[str, Any], config: dict[str, Any]) -> list[str]:
    import shlex

    tokens = shlex.split(command, posix=False)
    if tokens and Path(tokens[0].strip('"')).name.lower() in {"python", "python.exe"}:
        tokens[0] = sys.executable
    properties = dict(schema.get("properties") or {})
    for name, value in config.items():
        option = str(dict(properties.get(name) or {}).get("x-cli-option") or "")
        if not option:
            continue
        if option in tokens:
            index = tokens.index(option)
            if index + 1 < len(tokens):
                tokens[index + 1] = str(value)
        else:
            tokens.extend([option, str(value)])
    return [item.strip('"') for item in tokens]


def _contract_from_dict(data: dict[str, Any]) -> DomainContract:
    objective = dict(data.get("objective") or {})
    return DomainContract(
        domain_id=str(data["domain_id"]),
        display_name=str(data["display_name"]),
        version=str(data.get("version") or "1"),
        objective=ObjectiveSpec(metric=str(objective["metric"]), direction=str(objective["direction"]), target=objective.get("target"), unit=str(objective.get("unit") or "")),
        capabilities=DomainCapabilities(**dict(data.get("capabilities") or {})),
        required_artifacts=tuple(ArtifactSpec(**item) for item in data.get("required_artifacts") or []),
        observations=tuple(ObservationSpec(**item) for item in data.get("observations") or []),
    )


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read generated domain file: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"generated domain file must contain an object: {path}")
    return value
