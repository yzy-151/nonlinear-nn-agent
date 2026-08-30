from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from nonlinear_agent.domains.registry import build_default_domain_registry
from nonlinear_agent.domains.runtime_context import DomainRuntimeContext
from nonlinear_agent.multi_agent_runtime import MultiAgentRuntime


class _Router:
    def __init__(self):
        self.prompts = []

    def complete(self, role: str, prompt: str) -> str:
        self.prompts.append((role, prompt))
        return (
            '{"plan_id":"synthetic-1","hypotheses":[],"decision_rationale":"test",'
            '"candidate_experiments":[{"experiment_id":"candidate-1",'
            '"implementation_source":"domain_config","config":{"degree":5,'
            '"reg_strength":0.001},"budget":{}}],"experiment_dag":'
            '{"nodes":["candidate-1"],"edges":[]},"expected_information_gain":0,'
            '"risk":"low","fallback":[],"required_code_changes":[]}'
        )

    def total_cost(self) -> float:
        return 0.0


class _ForbiddenCodingAgent:
    def generate_candidate(self, *args, **kwargs):
        raise AssertionError("controlled domain must not call CodingAgent")


class _Writing:
    pass


class _Narrative:
    def to_dict(self):
        return {
            "schema_version": 1,
            "task_id": "synthetic-writing",
            "sections": {
                "executive_summary": {
                    "text": "动态指标证据已进入 WritingAgent。",
                    "evidence_refs": ["aggregate:performance"],
                }
            },
        }


class _RecordingWriting:
    def __init__(self):
        self.bundles = []

    def write(self, bundle):
        self.bundles.append(bundle)
        return _Narrative()


class TestDomainDrivenMultiAgent(unittest.TestCase):
    def _runtime(self, root: Path) -> MultiAgentRuntime:
        registry = build_default_domain_registry()
        plugin = registry.resolve("synthetic")
        context = DomainRuntimeContext(
            plugin=plugin,
            contract=registry.contract(plugin.name),
            freedom_level="controlled",
            dataset_hash=plugin.dataset_fingerprint(),
        )
        return MultiAgentRuntime(
            repo_root=root,
            model_router=_Router(),
            coding_agent=_ForbiddenCodingAgent(),
            writing_agent=_Writing(),
            domain_context=context,
        )

    def test_controlled_domain_materializes_config_without_coding_llm(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = self._runtime(Path(tmp))

            result = runtime._coding_worker(
                {
                    "run_id": "synthetic-1",
                    "goal": "minimize validation error",
                    "candidate": {
                        "experiment_id": "candidate-1",
                        "implementation_source": "domain_config",
                        "config": {"degree": 5, "reg_strength": 0.001},
                    },
                    "plan": {"candidate_experiments": []},
                }
            )

        self.assertTrue(result["passed"])
        self.assertEqual(result["implementation_source"], "domain_config")
        self.assertEqual(result["config"]["degree"], 5)

    def test_controlled_domain_executes_its_own_metric_without_psd(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = self._runtime(Path(tmp))
            candidate = {
                "experiment_id": "candidate-1",
                "implementation_source": "domain_config",
                "config": {"degree": 5, "reg_strength": 0.001},
            }

            result = runtime._execution_worker(
                {
                    "run_id": "synthetic-1",
                    "experiment_id": "candidate-1",
                    "candidate": candidate,
                    "code_result": {
                        "passed": True,
                        "implementation_source": "domain_config",
                        "config": candidate["config"],
                    },
                }
            )

        self.assertEqual(result["status"], "completed")
        self.assertIn("val_mse", result["metrics"])
        self.assertNotIn("nmse_db", result["metrics"])
        self.assertTrue(any(str(path).endswith("metrics.json") for path in result["artifacts"]))
        self.assertFalse(any(str(path).endswith("psd.png") for path in result["artifacts"]))

    def test_planner_prompt_uses_resolved_domain_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = self._runtime(Path(tmp))
            runtime._idea_plan(
                {
                    "run_id": "synthetic-1",
                    "goal": "minimize validation error",
                    "round_index": 1,
                    "experiments_per_round": 1,
                }
            )

        prompt = runtime._router.prompts[0][1]
        self.assertIn("Synthetic Regression", prompt)
        self.assertIn("val_mse", prompt)
        self.assertIn("domain_config", prompt)
        self.assertNotIn("NMSE", prompt)
        self.assertNotIn("ModelPlugin", prompt)

    def test_report_source_uses_generic_objective_and_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = self._runtime(Path(tmp))
            source = runtime._report_source(
                {
                    "run_id": "synthetic-1",
                    "goal": "minimize validation error",
                    "plan": {
                        "hypotheses": [],
                        "candidate_experiments": [
                            {
                                "experiment_id": "candidate-1",
                                "implementation_source": "domain_config",
                                "config": {"degree": 5, "reg_strength": 0.001},
                            }
                        ],
                    },
                    "execution_result": {
                        "status": "completed",
                        "metrics": {"val_mse": 0.04},
                        "artifacts": [],
                        "output": {},
                    },
                    "code_result": {"applied_files": []},
                }
            )

        self.assertEqual(source["domain_id"], "synthetic-regression")
        self.assertEqual(source["objective"]["metric"], "val_mse")
        self.assertEqual(source["executions"][0]["primary_metric_value"], 0.04)
        self.assertNotIn("nmse_db", source["executions"][0])
        self.assertNotIn("psd_path", source["executions"][0])

    def test_generic_report_source_keeps_round_cost_and_final_evaluation(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = self._runtime(Path(tmp))
            source = runtime._report_source(
                {
                    "run_id": "synthetic-final",
                    "goal": "minimize validation error",
                    "plan": {"hypotheses": [], "candidate_experiments": []},
                    "round_records": [
                        {"round_index": 1, "experiment_ids": []},
                        {"round_index": 2, "experiment_ids": ["r2-c1"]},
                    ],
                    "exploration_outcomes": [
                        {
                            "experiment_id": "r2-c1",
                            "round_index": 2,
                            "candidate": {
                                "implementation_source": "domain_config",
                                "model_type": "polynomial",
                                "config": {"degree": 5, "reg_strength": 0.001},
                            },
                            "execution_result": {
                                "status": "completed",
                                "metrics": {"val_mse": 0.04, "fit_seconds": 0.2},
                                "artifacts": ["reports/r2-c1/metrics.json"],
                                "cost_usd": 0.013,
                            },
                        }
                    ],
                    "final_evaluation": {
                        "source_experiment_id": "r2-c1",
                        "evaluation_kind": "final",
                        "candidate": {
                            "implementation_source": "domain_config",
                            "model_type": "polynomial",
                            "config": {"degree": 5, "reg_strength": 0.001},
                        },
                        "status": "completed",
                        "metrics": {"val_mse": 0.045, "fit_seconds": 0.25},
                        "artifacts": ["reports/r2-c1-final/metrics.json"],
                        "cost_usd": 0.007,
                    },
                }
            )

        run = source["executions"][0]
        self.assertEqual(run["round_index"], 2)
        self.assertEqual(run["cost_usd"], 0.013)
        self.assertEqual(run["metrics"]["fit_seconds"], 0.2)
        self.assertEqual(source["final_evaluation"]["run_id"], "r2-c1-final")
        self.assertEqual(
            source["final_evaluation"]["primary_metric_value"], 0.045
        )
        self.assertEqual(
            source["final_evaluation"]["artifacts"],
            ["reports/r2-c1-final/metrics.json"],
        )

    def test_controlled_domain_writing_uses_dynamic_evidence_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = self._runtime(Path(tmp))
            writing = _RecordingWriting()
            runtime._writing = writing
            result = runtime._writing_worker(
                {
                    "run_id": "synthetic-writing",
                    "goal": "minimize validation error",
                    "plan": {"hypotheses": [], "candidate_experiments": []},
                    "round_records": [
                        {"round_index": 1, "experiment_ids": ["r1-c1"]}
                    ],
                    "exploration_outcomes": [
                        {
                            "experiment_id": "r1-c1",
                            "candidate": {
                                "implementation_source": "domain_config",
                                "config": {"degree": 5, "reg_strength": 0.001},
                            },
                            "execution_result": {
                                "status": "completed",
                                "metrics": {"val_mse": 0.04},
                                "artifacts": [],
                            },
                        }
                    ],
                }
            )

            rendered = (Path(tmp) / result["html_path"]).read_text(encoding="utf-8")

        self.assertEqual(len(writing.bundles), 1)
        aggregate = writing.bundles[0].records["aggregate:performance"]["value"]
        self.assertEqual(aggregate["metric_name"], "val_mse")
        self.assertIn("动态指标证据已进入 WritingAgent", rendered)


if __name__ == "__main__":
    unittest.main()
