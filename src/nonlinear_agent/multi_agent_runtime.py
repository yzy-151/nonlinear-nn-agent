"""Composition root for the real multi-agent experiment workers."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import hashlib
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable

from nonlinear_agent.coding_agent import CodingTaskSpec
from nonlinear_agent.domains.registry import build_default_domain_registry
from nonlinear_agent.domains.runtime_context import DomainRuntimeContext
from nonlinear_agent.execution_agent import ExecutionAgent
from nonlinear_agent.model_plugins.contracts import (
    ArchitectureEdge,
    ArchitectureNode,
    ModelDescriptor,
)
from nonlinear_agent.planner_validation import (
    estimate_parameter_count,
    validate_planned_overrides,
)
from nonlinear_agent.supervisor_graph import MultiAgentWorkers
from nonlinear_agent.writing_agent import EvidenceBundle


ExecutionAgentFactory = Callable[[Path], Any]
ReportWriter = Callable[..., dict[str, Any]]
CodingAgentFactory = Callable[[], Any]


class MultiAgentRuntime:
    """Adapt existing role components to the supervisor's narrow worker ports."""

    def __init__(
        self,
        repo_root: Path | str,
        model_router: Any,
        coding_agent: Any,
        writing_agent: Any,
        coding_agent_factory: CodingAgentFactory | None = None,
        execution_agent_factory: ExecutionAgentFactory | None = None,
        report_writer: ReportWriter | None = None,
        nmse_threshold_db: float = -35.0,
        planner_context_builder: Any | None = None,
        planner_context_enabled: bool = False,
        planner_namespace: tuple[str, str, str] = (
            "nonlinear-modeling",
            "default",
            "mixed",
        ),
        planner_context_top_k: int = 3,
        memory_backend: Any | None = None,
        registered_anchor: dict[str, Any] | None = None,
        registered_model_catalog: dict[str, dict[str, Any]] | None = None,
        candidate_parameter_count_max: int = 4000,
        candidate_epochs_max: int = 50,
        candidate_timeout_seconds: float = 300.0,
        coding_max_repairs: int = 2,
        planner_max_repairs: int = 1,
        screening_epochs_max: int = 300,
        high_fidelity_rounds: tuple[int, ...] = (),
        max_high_fidelity_candidates_per_round: int = 1,
        min_generated_candidates_per_round: int = 0,
        generated_candidate_epochs_max: int | None = None,
        historical_priors: list[dict[str, Any]] | None = None,
        domain_context: DomainRuntimeContext | None = None,
    ):
        self._root = Path(repo_root).resolve()
        if domain_context is None:
            registry = build_default_domain_registry()
            plugin = registry.resolve("nonlinear-modeling")
            domain_context = DomainRuntimeContext(
                plugin=plugin,
                contract=registry.contract(plugin.name),
                freedom_level="model_plugin",
                dataset_hash=plugin.dataset_fingerprint(),
            )
        self._domain_context = domain_context
        self._domain = domain_context.plugin
        self._contract = domain_context.contract
        self._objective = domain_context.contract.objective
        self._freedom_level = domain_context.freedom_level
        self._router = model_router
        self._coding = coding_agent
        self._coding_factory = coding_agent_factory
        self._writing = writing_agent
        self._execution_factory = execution_agent_factory or (
            lambda workspace: ExecutionAgent(self._domain.build_tool_registry(workspace))
        )
        self._report_writer = report_writer or _default_report_writer
        self._threshold = float(nmse_threshold_db)
        self._context_builder = planner_context_builder
        self._context_enabled = bool(planner_context_enabled)
        self._namespace = tuple(planner_namespace)
        self._context_top_k = max(1, min(int(planner_context_top_k), 10))
        self._memory_backend = memory_backend
        self._registered_anchor = dict(registered_anchor or {})
        self._registered_model_catalog = dict(registered_model_catalog or {})
        self._candidate_parameter_count_max = max(1, int(candidate_parameter_count_max))
        self._candidate_epochs_max = max(1, int(candidate_epochs_max))
        self._candidate_timeout_seconds = max(1.0, float(candidate_timeout_seconds))
        self._coding_max_repairs = max(0, min(int(coding_max_repairs), 5))
        self._planner_max_repairs = max(0, min(int(planner_max_repairs), 5))
        self._screening_epochs_max = max(1, int(screening_epochs_max))
        self._high_fidelity_rounds = tuple(
            sorted({max(1, int(value)) for value in high_fidelity_rounds})
        )
        self._max_high_fidelity_candidates_per_round = max(
            0, int(max_high_fidelity_candidates_per_round)
        )
        self._min_generated_candidates_per_round = max(
            0, int(min_generated_candidates_per_round)
        )
        self._generated_candidate_epochs_max = max(
            1,
            int(
                self._candidate_epochs_max
                if generated_candidate_epochs_max is None
                else generated_candidate_epochs_max
            ),
        )
        self._historical_priors = [dict(item) for item in (historical_priors or [])]

    def workers(self) -> MultiAgentWorkers:
        return MultiAgentWorkers(
            idea_plan=self._idea_plan,
            coding=self._coding_worker,
            execution=self._execution_worker,
            writing=self._writing_worker,
        )

    def _idea_plan(self, request: dict[str, Any]) -> dict[str, Any]:
        context_payload = self._build_planner_context(request)
        use_registered_anchor = bool(self._registered_anchor) and int(
            request.get("round_index", 1)
        ) == 1
        experiment_count = max(1, int(request.get("experiments_per_round", 1)))
        candidate_ids = [
            f"candidate-{index}" for index in range(1, experiment_count + 1)
        ]
        implementation_source = (
            "domain_config" if self._freedom_level == "controlled" else "generated_plugin or registered_model"
        )
        target_operator = "<=" if self._objective.direction == "minimize" else ">="
        stop_condition = (
            f"{self._objective.metric} {target_operator} {self._objective.target}"
            if self._objective.target is not None
            else f"optimize {self._objective.metric} ({self._objective.direction})"
        )
        candidate_contract = {
            "experiment_id": "unique ID within this round",
            "implementation_source": implementation_source,
            "model_type": (
                "new candidate plugin name"
                if self._freedom_level != "controlled"
                else self._contract.domain_id
            ),
            "config": {"candidate-specific field": "value"},
            "params_estimate": 1,
            "budget": {
                "parameter_count_max": self._candidate_parameter_count_max,
                "epochs_max": self._candidate_epochs_max,
                "timeout_seconds": self._candidate_timeout_seconds,
            },
            "stop_condition": stop_condition,
            "rationale": "why this experiment is informative",
            "citation": "knowledge or memory evidence ID",
            "exploration_role": "explore or exploit",
            "based_on_fact_refs": ["verified prior fact ID, empty only in round 1"],
            "expected_information_gain": 0.0,
        }
        contract = {
            "plan_id": "letters-digits-hyphens",
            "hypotheses": [
                {
                    "hypothesis": "testable claim",
                    "rationale": "physical or algorithmic basis",
                    "citation": "knowledge or memory evidence ID",
                }
            ],
            "decision_rationale": "why this round follows from available facts",
            "candidate_experiments": [
                {**candidate_contract, "experiment_id": candidate_id}
                for candidate_id in candidate_ids
            ],
            "experiment_dag": {
                "nodes": candidate_ids,
                "edges": [],
            },
            "expected_information_gain": 0.0,
            "risk": "bounded implementation or training risk",
            "fallback": ["one concrete fallback"],
            "required_code_changes": [
                "models/candidates/<candidate>/plugin.py",
                "models/candidates/<candidate>/manifest.json",
            ],
        }
        domain_guidance = {
            "domain_id": self._contract.domain_id,
            "display_name": self._contract.display_name,
            "freedom_level": self._freedom_level,
            "objective": asdict(self._objective),
            "design_space": self._domain.design_space(),
            "planner_instructions": self._domain.planner_instructions(),
            "allowed_tools": self._domain.planner_allowed_tools(),
            "required_artifacts": [asdict(item) for item in self._contract.required_artifacts],
        }
        prompt = (
            f"You are the Idea/Plan Agent for {self._contract.display_name}. "
            "Return one JSON object only, without Markdown. Design exactly "
            f"{experiment_count} distinct compact candidate"
            f"{'s' if experiment_count != 1 else ''} for this round; each must be implementable "
            + (
                "as a validated domain_config. "
                if self._freedom_level == "controlled"
                else "as a ModelPlugin or an exact registered model. "
            )
            + "Every "
            "hypothesis and candidate needs a citation. Respect parameter, "
            "epoch and timeout budgets. In rounds after the first, explain the prior "
            "error or result and cite available_fact_refs in based_on_fact_refs before "
            "proposing the new plan. Use round_records only as verified observations; "
            "never request raw history, source secrets, or credentials.\nRequired contract:\n"
            + json.dumps(contract, ensure_ascii=False, sort_keys=True)
            + "\nRun request:\n"
            + json.dumps(request, ensure_ascii=False, sort_keys=True)
            + "\nResolved domain contract and design guidance:\n"
            + json.dumps(domain_guidance, ensure_ascii=False, sort_keys=True)
            + "\nRetrieved context evidence (cite only these IDs):\n"
            + json.dumps(context_payload["evidence"], ensure_ascii=False, sort_keys=True)
            + (
                "\nUse implementation_source=domain_config only. Do not request source "
                "code changes; select values inside the declared design space."
                if self._freedom_level == "controlled"
                else (
                    "\nRegistered model tools available to the Planner. Select "
                    "implementation_source=registered_model only for an exact catalog key; "
                    "otherwise use generated_plugin:\n"
                    + json.dumps(
                        self._registered_model_catalog,
                        ensure_ascii=False,
                        sort_keys=True,
                    )
                )
            )
            + "\nSupervisor multi-fidelity policy:\n"
            + json.dumps(
                {
                    "screening_epochs_max": self._screening_epochs_max,
                    "high_fidelity_rounds": list(self._high_fidelity_rounds),
                    "max_high_fidelity_candidates_per_round": (
                        self._max_high_fidelity_candidates_per_round
                    ),
                    "min_generated_candidates_per_round": (
                        self._min_generated_candidates_per_round
                    ),
                    "generated_candidate_epochs_max": (
                        self._generated_candidate_epochs_max
                    ),
                    "rule": (
                        "Candidates above screening_epochs_max are allowed only in "
                        "high_fidelity_rounds and only up to the per-round limit."
                    ),
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        if use_registered_anchor:
            prompt_anchor = {
                **self._registered_anchor,
                "implementation_source": "registered_model",
            }
            prompt += (
                "\nSupervisor policy: include this exact verified anchor as the first "
                "candidate with implementation_source=registered_model; use generated_plugin "
                "for the remaining candidates. Do not weaken or rewrite its config:\n"
                + json.dumps(prompt_anchor, ensure_ascii=False, sort_keys=True)
            )
        validation_error = ""
        for attempt in range(self._planner_max_repairs + 1):
            request_prompt = prompt
            if validation_error:
                request_prompt += (
                    "\nPrevious response failed validation: "
                    + validation_error
                    + "\nRepair every reported violation. Return exactly one complete "
                    "JSON object and no prose."
                )
            raw = str(self._router.complete("idea_plan", request_prompt)).strip()
            try:
                plan = _parse_json_object(raw, "idea_plan response")
                if not isinstance(plan, dict):
                    raise ValueError("idea_plan response must be an object")
                plan = self._apply_run_policy(
                    plan, round_index=int(request.get("round_index", 1))
                )
                plan = _canonicalize_plan_evidence_refs(plan, context_payload)
                break
            except ValueError as exc:
                validation_error = str(exc)
                if attempt >= self._planner_max_repairs:
                    raise
        if use_registered_anchor:
            plan = self._inject_registered_anchor(plan)
        plan["_planner_context"] = context_payload
        return plan

    def _apply_run_policy(
        self, plan: dict[str, Any], round_index: int = 1
    ) -> dict[str, Any]:
        """Apply supervisor-owned ceilings and validate registered tool selection."""
        candidates = list(plan.get("candidate_experiments") or [])
        normalized: list[Any] = []
        errors: list[str] = []
        for index, raw in enumerate(candidates):
            if not isinstance(raw, dict):
                normalized.append(raw)
                continue
            try:
                normalized.append(self._normalize_candidate_policy(raw))
            except (TypeError, ValueError) as exc:
                experiment_id = str(raw.get("experiment_id") or f"candidate-{index + 1}")
                errors.append(
                    f"candidate_experiments[{index}] {experiment_id}: {exc}"
                )
                normalized.append(dict(raw))
        if self._freedom_level != "controlled" and self._high_fidelity_rounds:
            high_fidelity_indexes = []
            for index, candidate in enumerate(normalized):
                if not isinstance(candidate, dict):
                    continue
                epochs = _candidate_config(candidate).get("epochs")
                if isinstance(epochs, int) and epochs > self._screening_epochs_max:
                    high_fidelity_indexes.append(index)
            if round_index not in self._high_fidelity_rounds:
                for index in high_fidelity_indexes:
                    errors.append(
                        f"candidate_experiments[{index}] exceeds screening epoch limit "
                        f"{self._screening_epochs_max} in round {round_index}"
                    )
            elif (
                len(high_fidelity_indexes)
                > self._max_high_fidelity_candidates_per_round
            ):
                errors.append(
                    "high-fidelity candidate limit exceeded: "
                    f"{len(high_fidelity_indexes)} > "
                    f"{self._max_high_fidelity_candidates_per_round} in round {round_index}"
                )
        generated_count = sum(
            1
            for candidate in normalized
            if isinstance(candidate, dict)
            and candidate.get("implementation_source") == "generated_plugin"
        )
        if (
            self._freedom_level != "controlled"
            and generated_count < self._min_generated_candidates_per_round
        ):
            errors.append(
                "generated_plugin candidate minimum not met: "
                f"{generated_count} < {self._min_generated_candidates_per_round}"
            )
        if errors:
            raise ValueError("; ".join(errors))
        return {**plan, "candidate_experiments": normalized}

    def _normalize_candidate_policy(self, raw: dict[str, Any]) -> dict[str, Any]:
        candidate = dict(raw)
        default_source = (
            "domain_config" if self._freedom_level == "controlled" else "generated_plugin"
        )
        source = str(candidate.get("implementation_source") or default_source)
        candidate["implementation_source"] = source
        if self._freedom_level == "controlled":
            if source != "domain_config":
                raise ValueError(
                    f"domain {self._contract.domain_id} only accepts domain_config candidates"
                )
        elif source == "domain_config":
            raise ValueError(
                f"domain_config is not valid for freedom level {self._freedom_level}"
            )
        if source == "registered_model":
            model_type = str(candidate.get("model_type") or "")
            if model_type not in self._registered_model_catalog:
                raise ValueError(
                    f"registered model {model_type!r} is not in the registered model catalog"
                )
        elif source not in {"generated_plugin", "domain_config"}:
            raise ValueError(f"unsupported implementation_source: {source}")
        raw_budget = dict(candidate.get("budget") or {})
        epoch_ceiling = (
            self._generated_candidate_epochs_max
            if source == "generated_plugin"
            else self._candidate_epochs_max
        )
        candidate["budget"] = {
            **raw_budget,
            "parameter_count_max": min(
                max(1, int(raw_budget.get("parameter_count_max", self._candidate_parameter_count_max))),
                self._candidate_parameter_count_max,
            ),
            "epochs_max": min(
                max(1, int(raw_budget.get("epochs_max", self._candidate_epochs_max))),
                epoch_ceiling,
            ),
            "timeout_seconds": min(
                max(1.0, float(raw_budget.get("timeout_seconds", self._candidate_timeout_seconds))),
                self._candidate_timeout_seconds,
            ),
        }
        if source == "domain_config":
            config = _candidate_config(candidate)
            errors = self._domain.validate_candidate(
                config, int(candidate["budget"]["parameter_count_max"])
            )
            if errors:
                raise ValueError("; ".join(errors))
            candidate["config"] = config
            candidate["model_type"] = str(
                candidate.get("model_type") or self._contract.domain_id
            )
        elif source == "registered_model":
            config = _candidate_config(candidate)
            config["model_type"] = str(candidate.get("model_type") or "")
            parameter_limit = int(candidate["budget"]["parameter_count_max"])
            projected, repairs = _project_registered_config_to_budget(
                config, parameter_limit
            )
            validated = validate_planned_overrides(projected, parameter_limit)
            epochs_limit = int(candidate["budget"]["epochs_max"])
            if int(validated.get("epochs", 0)) > epochs_limit:
                raise ValueError(
                    f"registered model epochs {validated['epochs']} exceeds "
                    f"run epoch budget {epochs_limit}"
                )
            candidate["config"] = validated
            candidate["params_estimate"] = int(
                estimate_parameter_count(validated) or 0
            )
            if repairs:
                candidate["runtime_policy_repairs"] = repairs
        else:
            epochs = _candidate_config(candidate).get("epochs")
            if isinstance(epochs, int) and epochs > int(candidate["budget"]["epochs_max"]):
                raise ValueError(
                    f"generated model epochs {epochs} exceeds run epoch budget "
                    f"{candidate['budget']['epochs_max']}"
                )
        return candidate


    def _inject_registered_anchor(self, plan: dict[str, Any]) -> dict[str, Any]:
        candidates = list(plan.get("candidate_experiments") or [])
        if not candidates or not isinstance(candidates[0], dict):
            raise ValueError("registered anchor requires at least one planned candidate")
        anchor = dict(self._registered_anchor)
        config = dict(anchor.get("config") or {})
        model_type = str(anchor.get("model_type") or config.get("model_type") or "")
        config["model_type"] = model_type
        parameter_count_max = int(anchor.get("parameter_count_max", 20000))
        validated = validate_planned_overrides(config, parameter_count_max)
        parameter_count = estimate_parameter_count(validated)
        original = dict(candidates[0])
        candidates[0] = {
            **original,
            "implementation_source": "registered_model",
            "model_type": model_type,
            "config": validated,
            "params_estimate": int(parameter_count or 0),
            "budget": {
                "parameter_count_max": parameter_count_max,
                "epochs_max": int(
                    anchor.get("epochs_max", validated.get("epochs", 0))
                ),
                "timeout_seconds": float(anchor.get("timeout_seconds", 1800.0)),
            },
            "stop_condition": f"nmse_db <= {self._threshold}",
            "rationale": (
                "Exploit a trace-verified registered implementation as an auditable "
                "performance anchor; compare open generated candidates against it."
            ),
            "exploration_role": "exploit",
        }
        return {**plan, "candidate_experiments": candidates}

    def _build_planner_context(self, request: dict[str, Any]) -> dict[str, Any]:
        prior_evidence = [
            {
                "evidence_id": f"prior:{item['id']}",
                "kind": "prior",
                "citation": f"historical-prior:{item['id']}",
                "metric_name": item.get("metric_name", self._objective.metric),
                "metric_value": item.get(
                    "metric_value", item.get("known_nmse_db")
                ),
                "known_nmse_db": item.get("known_nmse_db"),
                "parameter_count": item.get("parameter_count"),
                "config": dict(item.get("config") or {}),
                "source_path": str(item.get("source") or ""),
            }
            for item in self._historical_priors[:8]
            if item.get("id")
        ]
        if not self._context_enabled or self._context_builder is None:
            return {
                "enabled": bool(prior_evidence),
                "allowed_citation_ids": [item["evidence_id"] for item in prior_evidence],
                "evidence": prior_evidence,
            }
        round_records = list(request.get("round_records") or [])
        query_parts = [
            str(request.get("goal", "")),
            f"round {request.get('round_index', 1)}",
        ]
        for record in round_records[-2:]:
            query_parts.append(json.dumps(record, ensure_ascii=False, sort_keys=True))
        context = self._context_builder.build(
            query="\n".join(query_parts),
            namespace=self._namespace,
            top_k=self._context_top_k,
        )
        evidence: list[dict[str, Any]] = list(prior_evidence)
        for scored in context.knowledge:
            chunk = scored.chunk
            source = Path(chunk.source_path)
            try:
                source_path = source.resolve().relative_to(self._root).as_posix()
            except ValueError:
                source_path = source.name
            evidence.append(
                {
                    "evidence_id": f"knowledge:{chunk.chunk_id}",
                    "kind": "knowledge",
                    "citation": chunk.citation,
                    "source_path": source_path,
                    "content_hash": chunk.content_hash,
                    "version": chunk.version,
                    "score": float(scored.score),
                    "text": chunk.text,
                }
            )
        for item in context.memory:
            evidence.append(
                {
                    "evidence_id": f"memory:{item.memory_id}",
                    "kind": "memory",
                    "memory_kind": item.kind.value,
                    "fact": item.fact,
                    "evidence_refs": list(item.evidence_refs),
                    "run_id": item.run_id,
                    "config_hash": item.config_hash,
                    "confidence": float(item.confidence),
                    "metrics": dict(item.metrics),
                }
            )
        return {
            "enabled": bool(evidence),
            "requested": True,
            "namespace": list(self._namespace),
            "allowed_citation_ids": [item["evidence_id"] for item in evidence],
            "evidence": evidence,
        }

    def _coding_worker(self, request: dict[str, Any]) -> dict[str, Any]:
        candidate = _requested_candidate(request)
        budget = dict(candidate.get("budget") or {})
        task_id = _child_run_id(request)
        if self._freedom_level == "controlled":
            config = _candidate_config(candidate)
            parameter_limit = int(
                budget.get("parameter_count_max", self._candidate_parameter_count_max)
            )
            errors = self._domain.validate_candidate(config, parameter_limit)
            if errors:
                raise ValueError("domain candidate validation failed: " + "; ".join(errors))
            return {
                "passed": True,
                "status": "completed",
                "task_id": task_id,
                "candidate_name": _candidate_plugin_name(
                    candidate.get("model_type", self._contract.domain_id)
                ),
                "implementation_source": "domain_config",
                "domain_id": self._contract.domain_id,
                "worktree": str(self._root),
                "manifest_path": "",
                "applied_files": (),
                "attempt_count": 0,
                "failure_facts": (),
                "config": config,
                "validation": {
                    "implementation_source": "domain_config",
                    "domain_id": self._contract.domain_id,
                    "config": config,
                },
                "metrics": {},
                "artifacts": (),
                "trace_path": "",
            }
        if candidate.get("implementation_source") == "registered_model":
            config = _candidate_config(candidate)
            config["model_type"] = str(candidate.get("model_type") or config.get("model_type"))
            parameter_limit = int(budget.get("parameter_count_max", 4000))
            validated = validate_planned_overrides(config, parameter_limit)
            epochs_max = int(budget.get("epochs_max", validated.get("epochs", 0)))
            if int(validated.get("epochs", 0)) > epochs_max:
                raise ValueError(
                    f"registered anchor epochs {validated['epochs']} exceeds budget {epochs_max}"
                )
            return {
                "passed": True,
                "status": "completed",
                "task_id": task_id,
                "candidate_name": _candidate_plugin_name(candidate.get("model_type", "candidate")),
                "implementation_source": "registered_model",
                "worktree": str(self._root),
                "manifest_path": "",
                "applied_files": (),
                "attempt_count": 0,
                "failure_facts": (),
                "validation": {
                    "implementation_source": "registered_model",
                    "model_type": validated["model_type"],
                    "config": validated,
                    "estimated_parameter_count": int(
                        estimate_parameter_count(validated) or 0
                    ),
                },
                "metrics": {},
                "artifacts": (),
                "trace_path": "",
            }
        prior_facts = list(request.get("prior_facts") or [])
        decision_rationale = str(request["plan"].get("decision_rationale", ""))
        candidate_rationale = str(candidate.get("rationale", ""))
        fact_text = json.dumps(prior_facts, ensure_ascii=False, sort_keys=True)
        objective_parts = [str(request["goal"]), candidate_rationale, decision_rationale]
        if prior_facts:
            objective_parts.append("Verified prior facts: " + fact_text)
        task = CodingTaskSpec(
            task_id=task_id,
            objective="\n".join(item for item in objective_parts if item),
            candidate_name=_candidate_plugin_name(
                candidate.get("model_type", "candidate")
            ),
            config=_candidate_config(candidate),
            parameter_count_max=int(budget.get("parameter_count_max", 4000)),
            smoke_timeout_seconds=float(budget.get("timeout_seconds", 120.0)),
            constraints=tuple(
                value
                for value in (
                    str(candidate.get("stop_condition", "")),
                    str(request["plan"].get("risk", "")),
                    "Repair or exploit these verified prior facts: " + fact_text
                    if prior_facts
                    else "",
                )
                if value
            ),
            scaffold_required=True,
        )
        coding_agent = (
            self._coding_factory()
            if self._coding_factory is not None and request.get("candidate") is not None
            else self._coding
        )
        result = asdict(
            coding_agent.generate_candidate(
                task, max_repairs=self._coding_max_repairs
            )
        )
        trace_path = result.get("trace_path")
        if trace_path:
            published = self._publish_file(
                Path(result.get("worktree") or self._root),
                str(trace_path),
                task_id,
            )
            if published:
                result["trace_path"] = published
        return result

    def _execution_worker(self, request: dict[str, Any]) -> dict[str, Any]:
        candidate = _requested_candidate(request)
        code = dict(request.get("code_result") or {})
        workspace = Path(code.get("worktree") or self._root).resolve()
        if self._freedom_level == "controlled":
            return self._execute_controlled_candidate(request, candidate, workspace)
        if (
            candidate.get("implementation_source") == "registered_model"
            or code.get("implementation_source") == "registered_model"
        ):
            return self._execute_registered_candidate(request, candidate, workspace)
        manifest = code.get("manifest_path") or candidate.get("manifest_path")
        if not manifest:
            raise ValueError("execution requires a gated candidate manifest")
        budget = dict(candidate.get("budget") or {})
        child_run_id = _child_run_id(request)
        arguments = {
            "manifest_path": str(manifest),
            "run_id": child_run_id,
            "config": _candidate_config(candidate),
            "output_dir": f"reports/{child_run_id}/execution",
            "parameter_count_max": int(budget.get("parameter_count_max", 4000)),
            "timeout_seconds": float(budget.get("timeout_seconds", 300.0)),
        }
        agent = self._execution_factory(workspace)
        result = asyncio.run(agent.execute("run_candidate_model", arguments))
        payload = asdict(result)
        payload["artifacts"] = tuple(
            published or artifact
            for artifact in payload.get("artifacts", ())
            for published in [
                self._publish_file(
                    workspace, str(artifact), child_run_id
                )
            ]
        )
        self._write_execution_memory(request, payload)
        return payload

    def _execute_controlled_candidate(
        self,
        request: dict[str, Any],
        candidate: dict[str, Any],
        workspace: Path,
    ) -> dict[str, Any]:
        """Run a controlled candidate through only its domain-owned tool chain."""
        budget = dict(candidate.get("budget") or {})
        child_run_id = _child_run_id(request)
        config = dict(
            dict(request.get("code_result") or {}).get("config")
            or _candidate_config(candidate)
        )
        parameter_limit = int(
            budget.get("parameter_count_max", self._candidate_parameter_count_max)
        )
        errors = self._domain.validate_candidate(config, parameter_limit)
        if errors:
            raise ValueError("domain candidate validation failed: " + "; ".join(errors))

        timeout_seconds = float(
            budget.get("timeout_seconds", self._candidate_timeout_seconds)
        )
        constraints = {
            **dict(self._domain.default_constraints()),
            **budget,
            "objective_metric": self._objective.metric,
            "objective_direction": self._objective.direction,
            "objective_target": self._objective.target,
        }
        spec = self._domain.build_harness_spec(
            child_run_id,
            self._domain.default_base_config(),
            config,
            constraints,
            timeout_seconds,
        )
        steps = self._domain.build_harness_steps(spec, workspace)
        agent = self._execution_factory(workspace)
        metrics: dict[str, Any] = {}
        artifacts: list[str] = []
        outputs: list[dict[str, Any]] = []
        for step in steps:
            result = asyncio.run(agent.execute(step.name, dict(step.args)))
            outputs.append(dict(result.output))
            metrics.update(dict(result.metrics))
            for key in self._domain.display_metric_names():
                value = result.output.get(key)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    metrics[key] = value
            artifacts.extend(str(item) for item in result.artifacts)
            if result.status != "completed":
                payload = asdict(result)
                payload["domain_id"] = self._contract.domain_id
                payload["implementation_source"] = "domain_config"
                payload["outputs"] = outputs
                self._write_execution_memory(request, payload)
                return payload

        primary_value = metrics.get(self._objective.metric)
        if primary_value is None:
            raise ValueError(
                f"domain execution did not produce primary metric {self._objective.metric}"
            )
        metrics_specs = [
            item
            for item in self._contract.required_artifacts
            if item.kind == "json" and item.name == "metrics"
        ]
        for artifact_spec in metrics_specs:
            metrics_path = (
                workspace
                / "reports"
                / child_run_id
                / "execution"
                / artifact_spec.path
            ).resolve()
            try:
                metrics_path.relative_to(workspace)
            except ValueError as exc:  # pragma: no cover - contract validates relative paths
                raise ValueError("domain metrics artifact escaped workspace") from exc
            metrics_path.parent.mkdir(parents=True, exist_ok=True)
            metrics_path.write_text(
                json.dumps(
                    {
                        "domain_id": self._contract.domain_id,
                        "objective": asdict(self._objective),
                        "metrics": metrics,
                    },
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
            artifacts.append(metrics_path.relative_to(workspace).as_posix())
        missing_artifacts = [
            item.name
            for item in self._contract.required_artifacts
            if item.required
            and not any(
                str(path).replace("\\", "/").endswith(item.path.replace("\\", "/"))
                for path in artifacts
            )
        ]
        if missing_artifacts:
            raise ValueError(
                "domain execution missing required artifacts: "
                + ", ".join(missing_artifacts)
            )
        artifacts = list(dict.fromkeys(artifacts))
        payload = {
            "status": "completed",
            "classification": "ok",
            "tool_name": steps[-1].name if steps else "domain_workflow",
            "domain_id": self._contract.domain_id,
            "implementation_source": "domain_config",
            "metrics": metrics,
            "output": {
                "domain_id": self._contract.domain_id,
                "objective": {
                    "metric": self._objective.metric,
                    "direction": self._objective.direction,
                    "target": self._objective.target,
                    "value": primary_value,
                    "target_hit": self._objective.target_hit(float(primary_value)),
                },
                "steps": outputs,
            },
            "artifacts": artifacts,
            "error": "",
        }
        self._write_execution_memory(request, payload)
        return payload

    def _execute_registered_candidate(
        self,
        request: dict[str, Any],
        candidate: dict[str, Any],
        workspace: Path,
    ) -> dict[str, Any]:
        budget = dict(candidate.get("budget") or {})
        child_run_id = _child_run_id(request)
        output_dir = f"reports/{child_run_id}/execution"
        overrides = _candidate_config(candidate)
        overrides["model_type"] = str(
            candidate.get("model_type") or overrides.get("model_type")
        )
        overrides["output_dir"] = output_dir
        overrides = validate_planned_overrides(
            overrides,
            int(budget.get("parameter_count_max", 4000)),
        )
        agent = self._execution_factory(workspace)
        generated = asyncio.run(
            agent.execute(
                "generate_config",
                {
                    "base_config_path": (
                        "configs/baselines/mlp64-complexmp-direct-adam-400-lr2e3.yaml"
                    ),
                    "experiment_id": child_run_id,
                    "overrides": overrides,
                },
            )
        )
        if generated.status != "completed":
            payload = asdict(generated)
            self._write_execution_memory(request, payload)
            return payload
        config_path = str(generated.output.get("config_path") or "")
        if not config_path:
            raise ValueError("generate_config did not return config_path")
        trained = asyncio.run(
            agent.execute(
                "run_training",
                {
                    "config_path": config_path,
                    "timeout_seconds": float(budget.get("timeout_seconds", 1800.0)),
                },
            )
        )
        payload = asdict(trained)
        published = []
        for artifact in tuple(generated.artifacts) + tuple(trained.artifacts):
            value = self._publish_file(workspace, str(artifact), child_run_id)
            if value:
                published.append(value)
        payload["artifacts"] = tuple(published)
        payload.setdefault("output", {})["generated_config_path"] = config_path
        payload["output"]["implementation_source"] = "registered_model"
        payload["output"]["descriptor"] = _registered_model_descriptor(
            overrides
        ).to_dict()
        self._write_execution_memory(request, payload)
        return payload

    def _write_execution_memory(
        self,
        request: dict[str, Any],
        result: dict[str, Any],
    ) -> None:
        if self._memory_backend is None:
            return
        from nonlinear_agent.memory.ports import MemoryItem, MemoryKind

        candidate = _requested_candidate(request)
        experiment_id = str(request.get("experiment_id") or "candidate")
        run_id = str(request.get("run_id") or "run")
        status = str(result.get("status") or "failed")
        model_type = str(candidate.get("model_type") or "unknown")
        metrics = {
            str(key): float(value)
            for key, value in dict(result.get("metrics") or {}).items()
            if isinstance(value, (int, float))
        }
        failures = [str(item) for item in result.get("failure_facts", [])]
        fact = f"{model_type} {experiment_id} finished with status={status}"
        primary_value = metrics.get(self._objective.metric)
        if primary_value is not None:
            fact += (
                f" and verified {self._objective.metric}={primary_value:.6f}"
            )
        if failures:
            fact += "; failure facts: " + "; ".join(failures[:3])
        config_text = json.dumps(
            _candidate_config(candidate), ensure_ascii=False, sort_keys=True
        )
        config_hash = hashlib.sha256(config_text.encode("utf-8")).hexdigest()
        memory_id = hashlib.sha256(
            f"{run_id}:{experiment_id}:{config_hash}:{status}".encode("utf-8")
        ).hexdigest()[:24]
        self._memory_backend.write(
            MemoryItem(
                memory_id=memory_id,
                kind=MemoryKind.EPISODIC,
                namespace=self._namespace,
                fact=fact,
                evidence_refs=tuple(str(item) for item in result.get("artifacts", [])),
                run_id=run_id,
                action_id=experiment_id,
                config_hash=config_hash,
                dataset_hash=self._namespace[1],
                metrics=metrics,
                created_by_role="execution",
                created_at=time.time(),
                confidence=1.0 if status == "completed" else 0.8,
            )
        )

    def _writing_worker(self, request: dict[str, Any]) -> dict[str, Any]:
        source = self._report_source(request)
        if source.get("objective"):
            bundle = EvidenceBundle.from_domain_source(source)
            narrative = self._writing.write(bundle)
            source["cost_usd"] = self._router.total_cost()
            from nonlinear_agent.reporting.domain_report import write_domain_report

            return write_domain_report(
                workspace=self._root,
                task_source=source,
                output_dir=f"reports/{_identifier(request['run_id'])}/task-report",
                narrative=narrative.to_dict(),
            )
        bundle = EvidenceBundle.from_task_source(source)
        narrative = self._writing.write(bundle)
        source["cost_usd"] = self._router.total_cost()
        return self._report_writer(
            workspace=self._root,
            task_source=source,
            output_dir=f"reports/{_identifier(request['run_id'])}/task-report",
            narrative=narrative.to_dict(),
        )

    def _publish_file(
        self,
        source_workspace: Path,
        value: str,
        run_id: str,
    ) -> str | None:
        source_root = source_workspace.resolve()
        source = Path(value)
        source = source.resolve() if source.is_absolute() else (source_root / source).resolve()
        try:
            source.relative_to(source_root)
        except ValueError as exc:
            raise ValueError("worker artifact must remain inside its workspace") from exc
        if not source.is_file():
            return None
        destination = self._root / "reports" / run_id / "evidence" / source.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if source != destination.resolve():
            shutil.copy2(source, destination)
        return destination.relative_to(self._root).as_posix()

    def _report_source(self, request: dict[str, Any]) -> dict[str, Any]:
        if (
            self._freedom_level == "controlled"
            or self._contract.domain_id != "nonlinear-modeling"
        ):
            return self._generic_report_source(request)
        if request.get("exploration_outcomes"):
            return self._batch_report_source(request)
        plan = request["plan"]
        candidate = _first_candidate(plan)
        execution = request["execution_result"]
        output = dict(execution.get("output") or {})
        metrics = dict(execution.get("metrics") or {})
        artifacts = [str(item) for item in execution.get("artifacts", [])]
        psd_path = next(
            (item for item in artifacts if Path(item).name.lower() == "psd.png"),
            None,
        )
        nmse = metrics.get("nmse_db")
        run_id = _identifier(request["run_id"])
        citations = [
            str(item["citation"])
            for item in list(plan.get("hypotheses", []))
            + list(plan.get("candidate_experiments", []))
            if isinstance(item, dict) and item.get("citation")
        ]
        code = dict(request.get("code_result") or {})
        descriptor = output.get("descriptor") or dict(
            code.get("validation") or {}
        ).get("descriptor")
        return {
            "task_id": run_id,
            "goal": request.get("goal", ""),
            "constraints": {
                "parameter_count_max": int(
                    dict(candidate.get("budget") or {}).get("parameter_count_max", 4000)
                ),
                "nmse_threshold_db": self._threshold,
            },
            "citations": citations,
            "plan": plan,
            "code_changes": [
                {"file": path, "change": "CodingAgent generated candidate plugin"}
                for path in code.get("applied_files", [])
            ],
            "executions": [
                {
                    "run_id": run_id,
                    "model_type": str(candidate.get("model_type", "unknown")),
                    "nmse_db": nmse,
                    "parameter_count": metrics.get("parameter_count"),
                    "baseline_nmse_db": candidate.get("baseline_nmse_db"),
                    "psd_path": psd_path,
                    "target_hit": nmse is not None and float(nmse) <= self._threshold,
                    "model_descriptor": descriptor,
                    "config": _candidate_config(candidate),
                }
            ],
            "failure_cases": list(request.get("failures", [])),
            "cost_usd": self._router.total_cost(),
            "trace_refs": [code["trace_path"]] if code.get("trace_path") else [],
            "reproduce_command": f"python agent.py multi-agent --run-id {run_id}",
            "limits": "Only the nonlinear-modeling domain and supplied evidence are covered.",
        }

    def _generic_report_source(self, request: dict[str, Any]) -> dict[str, Any]:
        plan = dict(request.get("plan") or {})
        run_id = _identifier(request["run_id"])
        round_records = list(request.get("round_records") or [])
        experiment_rounds = {
            str(experiment_id): int(record.get("round_index", index))
            for index, record in enumerate(round_records, start=1)
            for experiment_id in record.get("experiment_ids", [])
        }
        raw_outcomes = list(request.get("exploration_outcomes") or [])
        if not raw_outcomes:
            raw_outcomes = [
                {
                    "experiment_id": run_id,
                    "candidate": _first_candidate(plan),
                    "execution_result": dict(request.get("execution_result") or {}),
                    "code_result": dict(request.get("code_result") or {}),
                    "status": dict(request.get("execution_result") or {}).get(
                        "status", "unknown"
                    ),
                }
            ]
        def report_record(
            outcome: dict[str, Any], *, evaluation_kind: str = "search"
        ) -> dict[str, Any]:
            candidate = dict(outcome.get("candidate") or {})
            execution = dict(outcome.get("execution_result") or outcome)
            metrics = dict(execution.get("metrics") or {})
            value = metrics.get(self._objective.metric)
            source_id = str(
                outcome.get("experiment_id")
                or outcome.get("source_experiment_id")
                or run_id
            )
            experiment_id = (
                f"{source_id}-final" if evaluation_kind == "final" else source_id
            )
            return {
                "run_id": experiment_id,
                "source_experiment_id": (
                    source_id if evaluation_kind == "final" else ""
                ),
                "evaluation_kind": evaluation_kind,
                "round_index": experiment_rounds.get(
                    source_id, outcome.get("round_index")
                ),
                "status": str(
                    execution.get("status") or outcome.get("status") or "unknown"
                ),
                "implementation_source": str(
                    candidate.get("implementation_source") or "domain_config"
                ),
                "model_type": str(
                    candidate.get("model_type") or self._contract.domain_id
                ),
                "config": _candidate_config(candidate),
                "metrics": metrics,
                "primary_metric_name": self._objective.metric,
                "primary_metric_value": value,
                "target_hit": (
                    value is not None and self._objective.target_hit(float(value))
                ),
                "cost_usd": execution.get("cost_usd"),
                "artifacts": [
                    str(item) for item in execution.get("artifacts", [])
                ],
            }

        executions: list[dict[str, Any]] = []
        failures: list[dict[str, Any]] = []
        for index, outcome in enumerate(raw_outcomes, start=1):
            execution = dict(outcome.get("execution_result") or {})
            experiment_id = str(
                outcome.get("experiment_id") or f"candidate-{index}"
            )
            executions.append(report_record(dict(outcome)))
            if executions[-1]["status"] != "completed":
                failures.append(
                    {
                        "id": experiment_id,
                        "status": executions[-1]["status"],
                        "error": str(execution.get("error") or "experiment failed"),
                    }
                )
        final_source = dict(request.get("final_evaluation") or {})
        final_evaluation = (
            report_record(final_source, evaluation_kind="final")
            if final_source
            else None
        )
        return {
            "task_id": run_id,
            "domain_id": self._contract.domain_id,
            "domain_name": self._contract.display_name,
            "domain_contract_version": self._contract.version,
            "freedom_level": self._freedom_level,
            "goal": str(request.get("goal") or ""),
            "objective": asdict(self._objective),
            "constraints": {
                "objective_metric": self._objective.metric,
                "objective_direction": self._objective.direction,
                "objective_target": self._objective.target,
                "required_artifacts": [
                    asdict(item) for item in self._contract.required_artifacts
                ],
            },
            "plan": plan,
            "round_records": round_records,
            "executions": executions,
            "final_evaluation": final_evaluation,
            "baseline": dict(request.get("baseline") or {}),
            "failure_cases": failures,
            "cost_usd": self._router.total_cost(),
            "reproduce_command": (
                f"python agent.py multi-agent --run-id {run_id} "
                f"--domain {self._contract.domain_id}"
            ),
            "limits": (
                f"Evidence is limited to domain {self._contract.domain_id} and "
                "the recorded execution artifacts."
            ),
        }

    def _batch_report_source(self, request: dict[str, Any]) -> dict[str, Any]:
        plan = request["plan"]
        outcomes = list(request.get("exploration_outcomes", []))
        executions = [_outcome_report_record(item, self._threshold) for item in outcomes]
        final = _final_report_record(
            dict(request.get("final_evaluation") or {}), self._threshold
        )
        citations = sorted(
            {
                str(item["citation"])
                for item in list(plan.get("hypotheses", []))
                + list(plan.get("candidate_experiments", []))
                if isinstance(item, dict) and item.get("citation")
            }
        )
        code_changes = []
        trace_refs = []
        failures = []
        for outcome in outcomes:
            code = dict(outcome.get("code_result") or {})
            code_changes.extend(
                {"file": str(path), "change": "CodingAgent generated candidate plugin"}
                for path in code.get("applied_files", [])
            )
            if code.get("trace_path"):
                trace_refs.append(str(code["trace_path"]))
            if outcome.get("status") != "completed":
                failures.append(
                    {
                        "id": str(outcome.get("experiment_id", "unknown")),
                        "status": str(outcome.get("status", "failed")),
                        "error": "; ".join(
                            str(item) for item in outcome.get("failure_facts", [])
                        ) or "experiment failed",
                    }
                )
        parameter_limits = [
            int(dict(item.get("candidate") or {}).get("budget", {}).get("parameter_count_max", 4000))
            for item in outcomes
            if isinstance(item, dict)
        ]
        run_id = _identifier(request["run_id"])
        round_count = max(1, len(request.get("round_records", [])))
        experiments_per_round = max(
            1, (len(executions) + round_count - 1) // round_count
        )
        final_flag = " --final-evaluation" if final else ""
        return {
            "task_id": run_id,
            "goal": request.get("goal", ""),
            "constraints": {
                "parameter_count_max": max(parameter_limits or [4000]),
                "nmse_threshold_db": self._threshold,
                "rounds": len(request.get("round_records", [])),
                "experiments": len(executions),
                "final_evaluations": 1 if final else 0,
            },
            "citations": citations,
            "plan": plan,
            "round_records": _sanitized_round_records(
                list(request.get("round_records", []))
            ),
            "code_changes": code_changes,
            "executions": executions,
            "final_evaluation": final,
            "failure_cases": failures,
            "cost_usd": self._router.total_cost(),
            "trace_refs": sorted(set(trace_refs)),
            "reproduce_command": (
                f"python agent.py multi-agent --run-id {run_id} "
                f"--rounds {round_count} --experiments-per-round "
                f"{experiments_per_round}{final_flag}"
            ),
            "limits": (
                "Only the nonlinear-modeling domain and supplied verified evidence "
                "are covered; search and final-evaluation scores are reported separately."
            ),
        }


def _project_registered_config_to_budget(
    config: dict[str, Any], parameter_limit: int
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Project trusted model capacity into budget without changing its family."""
    projected = dict(config)
    vocabulary_repairs: list[dict[str, Any]] = []
    aliases = {
        "feature_mode": {
            "real_imag": "complex_mp",
            "complex": "complex_mp",
            "memory_polynomial": "complex_mp",
            "iq_abs": "legacy_abs",
        },
        "target_mode": {"output": "direct", "error": "residual"},
        "optimizer": {"adam_w": "adamw"},
    }
    for field, mapping in aliases.items():
        original = projected.get(field)
        canonical = mapping.get(str(original).lower()) if original is not None else None
        if canonical and canonical != original:
            projected[field] = canonical
            vocabulary_repairs.append(
                {
                    "kind": "vocabulary_canonicalization",
                    "field": field,
                    "original": original,
                    "projected": canonical,
                }
            )
    projected = validate_planned_overrides(projected, None)
    parameter_count = estimate_parameter_count(projected)
    if parameter_count is None or parameter_count <= parameter_limit:
        return projected, vocabulary_repairs

    model_type = str(projected.get("model_type", ""))
    field_order = {
        "tiny_mlp": ("hidden_units", "memory_depth", "mp_order_count"),
        "spline_mlp": (
            "hidden_units",
            "spline_knots",
            "memory_depth",
            "mp_order_count",
        ),
        "complex_cnn": (
            "num_layers",
            "memory_depth",
            "mp_order_count",
            "kernel_size",
        ),
        "linear": ("memory_depth", "mp_order_count"),
        "complex_lstsq": ("memory_depth", "mp_order_count"),
    }.get(model_type, ())
    minimums = {"spline_knots": 2, "kernel_size": 1}
    repairs: list[dict[str, Any]] = list(vocabulary_repairs)

    for field in field_order:
        original = int(projected.get(field, 1))
        minimum = minimums.get(field, 1)
        if original <= minimum:
            continue
        before = int(estimate_parameter_count(projected) or 0)
        minimum_trial = {**projected, field: minimum}
        if int(estimate_parameter_count(minimum_trial) or 0) <= parameter_limit:
            low, high, best = minimum, original, minimum
            while low <= high:
                middle = (low + high) // 2
                trial = {**projected, field: middle}
                if int(estimate_parameter_count(trial) or 0) <= parameter_limit:
                    best = middle
                    low = middle + 1
                else:
                    high = middle - 1
            projected[field] = best
        else:
            projected[field] = minimum
        after = int(estimate_parameter_count(projected) or 0)
        if projected[field] != original:
            repairs.append(
                {
                    "kind": "parameter_budget_projection",
                    "field": field,
                    "original": original,
                    "projected": int(projected[field]),
                    "estimated_parameters_before": before,
                    "estimated_parameters_after": after,
                    "parameter_count_max": int(parameter_limit),
                }
            )
        if after <= parameter_limit:
            return projected, repairs

    raise ValueError(
        f"Estimated parameter count {estimate_parameter_count(projected)} exceeds "
        f"parameter budget {parameter_limit} after deterministic projection."
    )


def _first_candidate(plan: dict[str, Any]) -> dict[str, Any]:
    candidates = plan.get("candidate_experiments") or []
    if not candidates or not isinstance(candidates[0], dict):
        raise ValueError("plan must contain one candidate experiment")
    return dict(candidates[0])


def _requested_candidate(request: dict[str, Any]) -> dict[str, Any]:
    candidate = request.get("candidate")
    return dict(candidate) if isinstance(candidate, dict) else _first_candidate(request["plan"])


def _canonicalize_plan_evidence_refs(
    plan: dict[str, Any], context: dict[str, Any]
) -> dict[str, Any]:
    """Normalize known LLM aliases without admitting unverified references."""
    allowed = {str(item) for item in context.get("allowed_citation_ids", [])}

    def canonical(value: Any) -> Any:
        text = str(value).strip()
        aliases = (
            ("historical-prior:", "prior:"),
            ("historical_prior:", "prior:"),
        )
        for source, target in aliases:
            if text.startswith(source):
                candidate = target + text[len(source):]
                return candidate if candidate in allowed else text
        return text

    normalized = dict(plan)
    hypotheses = []
    for raw in plan.get("hypotheses", []):
        if not isinstance(raw, dict):
            hypotheses.append(raw)
            continue
        item = dict(raw)
        if "citation" in item:
            item["citation"] = canonical(item["citation"])
        hypotheses.append(item)
    normalized["hypotheses"] = hypotheses

    candidates = []
    for raw in plan.get("candidate_experiments", []):
        if not isinstance(raw, dict):
            candidates.append(raw)
            continue
        item = dict(raw)
        if "citation" in item:
            item["citation"] = canonical(item["citation"])
        if isinstance(item.get("based_on_fact_refs"), list):
            item["based_on_fact_refs"] = [
                canonical(ref) for ref in item["based_on_fact_refs"]
            ]
        candidates.append(item)
    normalized["candidate_experiments"] = candidates
    return normalized


def _child_run_id(request: dict[str, Any]) -> str:
    experiment_id = str(request.get("experiment_id") or "candidate")
    if request.get("evaluation_kind") == "final" and not experiment_id.endswith("-final"):
        experiment_id = f"{experiment_id}-final"
    return _identifier(f"{request['run_id']}-{experiment_id}")


def _candidate_config(candidate: dict[str, Any]) -> dict[str, Any]:
    if isinstance(candidate.get("config"), dict):
        return dict(candidate["config"])
    excluded = {
        "model_type",
        "params_estimate",
        "budget",
        "stop_condition",
        "rationale",
        "citation",
        "config_hash",
        "manifest_path",
        "baseline_nmse_db",
    }
    return {key: value for key, value in candidate.items() if key not in excluded}


def _outcome_report_record(
    outcome: dict[str, Any], threshold: float
) -> dict[str, Any]:
    candidate = dict(outcome.get("candidate") or {})
    code = dict(outcome.get("code_result") or {})
    execution = dict(outcome.get("execution_result") or {})
    metrics = dict(outcome.get("metrics") or execution.get("metrics") or {})
    artifacts = [str(item) for item in outcome.get("artifacts", execution.get("artifacts", []))]
    nmse = metrics.get("nmse_db")
    model_type = str(
        outcome.get("candidate_name") or candidate.get("model_type") or "unnamed_candidate"
    )
    descriptor, architecture_status = _report_descriptor(
        execution, code, model_type
    )
    return {
        "run_id": str(outcome.get("experiment_id", "unknown")),
        "model_type": model_type,
        "nmse_db": nmse,
        "parameter_count": metrics.get("parameter_count"),
        "baseline_nmse_db": candidate.get("baseline_nmse_db"),
        "psd_path": next((item for item in artifacts if Path(item).name.lower() == "psd.png"), None),
        "target_hit": nmse is not None and float(nmse) <= threshold,
        "model_descriptor": descriptor,
        "architecture_status": architecture_status,
        "config": _candidate_config(candidate),
        "evaluation_kind": "search",
    }


def _final_report_record(
    final: dict[str, Any], threshold: float
) -> dict[str, Any]:
    if not final:
        return {}
    candidate = dict(final.get("candidate") or {})
    code = dict(final.get("code_result") or {})
    metrics = dict(final.get("metrics") or {})
    artifacts = [str(item) for item in final.get("artifacts", [])]
    nmse = metrics.get("nmse_db")
    model_type = str(candidate.get("model_type") or "unnamed_candidate")
    descriptor, architecture_status = _report_descriptor(final, code, model_type)
    source_id = str(final.get("source_experiment_id", "unknown"))
    return {
        "run_id": f"{source_id}-final",
        "source_experiment_id": source_id,
        "evaluation_kind": "final",
        "status": str(final.get("status", "failed")),
        "model_type": model_type,
        "nmse_db": nmse,
        "parameter_count": metrics.get("parameter_count"),
        "baseline_nmse_db": candidate.get("baseline_nmse_db"),
        "psd_path": next((item for item in artifacts if Path(item).name.lower() == "psd.png"), None),
        "target_hit": nmse is not None and float(nmse) <= threshold,
        "model_descriptor": descriptor,
        "architecture_status": architecture_status,
        "config": _candidate_config(candidate),
    }


def _report_descriptor(
    execution: dict[str, Any], code: dict[str, Any], model_type: str
) -> tuple[dict[str, Any], str]:
    descriptor = dict(execution.get("output") or {}).get("descriptor") or dict(
        code.get("validation") or {}
    ).get("descriptor")
    if isinstance(descriptor, dict) and descriptor.get("nodes"):
        return dict(descriptor), "verified"
    explicit_name = model_type or "unnamed_candidate"
    return (
        ModelDescriptor(
            name=f"unverified:{explicit_name}",
            version="not-executable",
            training_mode="custom",
            config_schema={"type": "object", "properties": {}},
            nodes=(
                ArchitectureNode(
                    "unverified",
                    f"{explicit_name} did not pass the code/execution gate",
                    "no_executable_architecture",
                    {"planned_model_type": explicit_name},
                ),
            ),
            edges=(),
        ).to_dict(),
        "unverified",
    )


def _sanitized_round_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sanitized = []
    for record in records:
        outcomes = []
        for outcome in record.get("outcomes", []):
            outcomes.append(
                {
                    "experiment_id": str(outcome.get("experiment_id", "")),
                    "candidate_name": str(outcome.get("candidate_name", "")),
                    "status": str(outcome.get("status", "")),
                    "metrics": dict(outcome.get("metrics") or {}),
                    "failure_facts": list(outcome.get("failure_facts", [])),
                    "evidence_refs": [f"metric:{outcome.get('experiment_id', 'unknown')}"],
                }
            )
        sanitized.append(
            {
                key: value
                for key, value in record.items()
                if key != "outcomes"
            }
            | {"outcomes": outcomes}
        )
    return sanitized


def _identifier(value: Any) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", str(value)).strip("-_")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"run-{cleaned or 'unknown'}"
    return cleaned[:64]


def _candidate_plugin_name(value: Any) -> str:
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(value))
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_").lower()
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"candidate_{cleaned or 'unknown'}"
    return cleaned[:64]


def _registered_model_descriptor(config: dict[str, Any]) -> ModelDescriptor:
    model_type = str(config.get("model_type", "registered_model"))
    hidden_units = int(config.get("hidden_units", 0))
    activation = str(config.get("activation", "linear")).lower()
    activation_label = {
        "relu": "ReLU",
        "silu": "SiLU",
        "gelu": "GELU",
        "tanh": "Tanh",
    }.get(activation, activation.title())
    memory_depth = int(config.get("memory_depth", 0))
    mp_order_count = int(config.get("mp_order_count", 1))
    return ModelDescriptor(
        name=model_type,
        version="registered-v1",
        training_mode="gradient",
        config_schema={"type": "object", "properties": {}},
        nodes=(
            ArchitectureNode(
                "features",
                "Complex MP features",
                "causal_complex_memory_polynomial",
                {
                    "memory_depth": memory_depth,
                    "mp_order_count": mp_order_count,
                },
            ),
            ArchitectureNode(
                "hidden",
                f"Dense {hidden_units} + {activation_label}",
                "dense_activation",
                {"hidden_units": hidden_units, "activation": activation},
            ),
            ArchitectureNode(
                "output",
                "Complex output",
                "dense_real_imaginary",
                {"outputs": 2},
            ),
        ),
        edges=(
            ArchitectureEdge("features", "hidden", "feature vector"),
            ArchitectureEdge("hidden", "output", "I/Q prediction"),
        ),
    )


def _parse_json_object(value: str, label: str) -> dict[str, Any]:
    start = value.find("{")
    if start < 0:
        raise ValueError(f"{label} must contain one JSON object")
    try:
        payload, _ = json.JSONDecoder().raw_decode(value[start:])
    except json.JSONDecodeError as exc:
        raise ValueError(f"{label} is invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"{label} must be one JSON object")
    return payload


def _default_report_writer(*args: Any, **kwargs: Any) -> dict[str, Any]:
    """Load plotting dependencies only when a report is actually rendered."""
    from nonlinear_agent.reporting.tool import write_task_report_tool

    return write_task_report_tool(*args, **kwargs)
