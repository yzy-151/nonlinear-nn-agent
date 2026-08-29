from __future__ import annotations

import unittest

from nonlinear_agent.domains.contracts import ObjectiveSpec
from nonlinear_agent.supervisor_graph import _historical_best, _select_best_outcome


def _outcome(name: str, metric: str, value: float) -> dict:
    return {
        "experiment_id": name,
        "candidate_name": name,
        "candidate": {"config": {}},
        "status": "completed",
        "metrics": {metric: value},
    }


class TestSupervisorObjective(unittest.TestCase):
    def test_selects_smallest_value_for_minimize_objective(self):
        objective = ObjectiveSpec("val_mse", "minimize")
        outcomes = [_outcome("a", "val_mse", 0.3), _outcome("b", "val_mse", 0.1)]

        self.assertEqual(_select_best_outcome(outcomes, objective)["experiment_id"], "b")

    def test_selects_largest_value_for_maximize_objective(self):
        objective = ObjectiveSpec("accuracy", "maximize")
        outcomes = [_outcome("a", "accuracy", 0.8), _outcome("b", "accuracy", 0.9)]

        self.assertEqual(_select_best_outcome(outcomes, objective)["experiment_id"], "b")

    def test_ignores_completed_outcome_missing_primary_metric(self):
        objective = ObjectiveSpec("score", "maximize")
        outcomes = [_outcome("valid", "score", 2.0), _outcome("wrong", "other", 99.0)]

        self.assertEqual(_historical_best(outcomes, objective)["experiment_id"], "valid")


if __name__ == "__main__":
    unittest.main()
