from __future__ import annotations

import unittest


def _plan() -> dict:
    return {
        "plan_id": "checkpoint-plan",
        "hypotheses": [
            {"hypothesis": "compact model", "rationale": "prior", "citation": "kb:1"}
        ],
        "candidate_experiments": [
            {
                "model_type": "checkpoint_model",
                "params_estimate": 64,
                "budget": {"parameter_count_max": 4000, "epochs_max": 5},
                "stop_condition": "nmse<=-35",
                "rationale": "checkpoint test",
                "citation": "kb:1",
            }
        ],
        "experiment_dag": {"nodes": ["e1"], "edges": []},
        "expected_information_gain": 0.5,
        "risk": "low",
        "fallback": [],
        "required_code_changes": ["plugin.py"],
    }


class GraphCheckpointTest(unittest.TestCase):
    def test_rebuilt_graph_resumes_completed_thread_without_duplicate_side_effects(self):
        from langgraph.checkpoint.memory import MemorySaver

        from nonlinear_agent.supervisor_graph import (
            MultiAgentWorkers,
            build_multi_agent_graph,
            run_multi_agent_graph,
        )

        calls = {"plan": 0, "coding": 0, "execution": 0, "writing": 0}

        def counted(name, result):
            def worker(_request):
                calls[name] += 1
                return result

            return worker

        workers = MultiAgentWorkers(
            idea_plan=counted("plan", _plan()),
            coding=counted("coding", {"passed": True}),
            execution=counted(
                "execution", {"status": "completed", "metrics": {"nmse_db": -42.0}}
            ),
            writing=counted("writing", {"pdf_path": "reports/checkpoint.pdf"}),
        )
        checkpointer = MemorySaver()
        first_graph = build_multi_agent_graph(workers, checkpointer=checkpointer)
        first = run_multi_agent_graph(
            first_graph, "checkpoint-safe run", "stable-checkpoint-run"
        )

        rebuilt_graph = build_multi_agent_graph(workers, checkpointer=checkpointer)
        resumed = run_multi_agent_graph(
            rebuilt_graph, "checkpoint-safe run", "stable-checkpoint-run"
        )

        self.assertEqual(first["status"], "completed")
        self.assertEqual(resumed["status"], "completed")
        self.assertEqual(calls, {"plan": 1, "coding": 1, "execution": 1, "writing": 1})
        snapshot = rebuilt_graph.get_state(
            {"configurable": {"thread_id": "stable-checkpoint-run"}}
        )
        self.assertEqual(snapshot.values["run_id"], "stable-checkpoint-run")
        self.assertEqual(snapshot.next, ())

    def test_different_run_ids_use_independent_checkpoint_threads(self):
        from langgraph.checkpoint.memory import MemorySaver

        from nonlinear_agent.supervisor_graph import (
            MultiAgentWorkers,
            build_multi_agent_graph,
            run_multi_agent_graph,
        )

        executions = []
        workers = MultiAgentWorkers(
            idea_plan=lambda _request: _plan(),
            coding=lambda _request: {"passed": True},
            execution=lambda request: executions.append(request["run_id"]) or {
                "status": "completed",
                "metrics": {"nmse_db": -40.0},
            },
            writing=lambda _request: {"pdf_path": "reports/checkpoint.pdf"},
        )
        graph = build_multi_agent_graph(workers, checkpointer=MemorySaver())

        run_multi_agent_graph(graph, "first", "thread-a")
        run_multi_agent_graph(graph, "second", "thread-b")

        self.assertEqual(executions, ["thread-a", "thread-b"])


if __name__ == "__main__":
    unittest.main()
