from __future__ import annotations

import unittest
import tempfile
from pathlib import Path


def _source(direction: str = "minimize") -> dict:
    values = (0.42, 0.18, 0.27) if direction == "minimize" else (0.61, 0.83, 0.72)
    target = 0.2 if direction == "minimize" else 0.8
    return {
        "task_id": "dynamic-report-001",
        "domain_id": "generated-regression",
        "domain_name": "Generated Regression",
        "goal": "optimize the generated baseline",
        "objective": {
            "metric": "quality_score" if direction == "maximize" else "val_mse",
            "direction": direction,
            "target": target,
            "unit": "",
        },
        "executions": [
            {
                "run_id": "r1-c1",
                "status": "completed",
                "round_index": 1,
                "config": {"width": 8},
                "metrics": {
                    ("quality_score" if direction == "maximize" else "val_mse"): values[0]
                },
                "primary_metric_name": (
                    "quality_score" if direction == "maximize" else "val_mse"
                ),
                "primary_metric_value": values[0],
                "target_hit": False,
                "cost_usd": 0.01,
                "artifacts": ["reports/r1-c1/metrics.json"],
            },
            {
                "run_id": "r2-c1",
                "status": "completed",
                "round_index": 2,
                "config": {"width": 16},
                "metrics": {
                    ("quality_score" if direction == "maximize" else "val_mse"): values[1]
                },
                "primary_metric_name": (
                    "quality_score" if direction == "maximize" else "val_mse"
                ),
                "primary_metric_value": values[1],
                "target_hit": True,
                "cost_usd": 0.02,
                "artifacts": ["reports/r2-c1/metrics.json"],
            },
            {
                "run_id": "r2-failed",
                "status": "failed",
                "round_index": 2,
                "config": {"width": 32},
                "metrics": {
                    ("quality_score" if direction == "maximize" else "val_mse"): values[2]
                },
                "primary_metric_value": values[2],
                "target_hit": False,
                "cost_usd": 0.03,
                "artifacts": [],
            },
        ],
        "final_evaluation": {
            "run_id": "r2-c1-final",
            "status": "completed",
            "round_index": 2,
            "config": {"width": 16},
            "metrics": {
                ("quality_score" if direction == "maximize" else "val_mse"): (
                    0.84 if direction == "maximize" else 0.19
                )
            },
            "primary_metric_name": (
                "quality_score" if direction == "maximize" else "val_mse"
            ),
            "primary_metric_value": 0.84 if direction == "maximize" else 0.19,
            "target_hit": True,
            "cost_usd": 0.01,
            "artifacts": ["reports/r2-c1-final/metrics.json"],
        },
        "baseline": {
            "run_id": "baseline",
            "primary_metric_value": 0.5 if direction == "minimize" else 0.5,
        },
        "round_records": [{"round_index": 1}, {"round_index": 2}],
        "failure_cases": [{"id": "r2-failed", "error": "runtime failed"}],
        "cost_usd": 0.07,
    }


class DomainReportAnalysisTest(unittest.TestCase):
    def test_minimize_selects_lowest_successful_search_run_and_keeps_final(self):
        from nonlinear_agent.reporting.domain_analysis import analyze_domain_report

        result = analyze_domain_report(_source("minimize"))

        self.assertEqual(result.metric_name, "val_mse")
        self.assertEqual(result.direction, "minimize")
        self.assertEqual(result.best_search.run_id, "r2-c1")
        self.assertEqual(result.best_search.metric_value, 0.18)
        self.assertEqual(result.final_evaluation.run_id, "r2-c1-final")
        self.assertEqual(result.final_evaluation.metric_value, 0.19)
        self.assertEqual(result.successful_count, 2)
        self.assertEqual(result.failed_count, 1)
        self.assertEqual(result.target_hit_count, 1)
        self.assertAlmostEqual(result.improvement_from_baseline, 0.32)
        self.assertAlmostEqual(result.final_generalization_gap, 0.01)

    def test_maximize_selects_highest_successful_search_run(self):
        from nonlinear_agent.reporting.domain_analysis import analyze_domain_report

        result = analyze_domain_report(_source("maximize"))

        self.assertEqual(result.metric_name, "quality_score")
        self.assertEqual(result.direction, "maximize")
        self.assertEqual(result.best_search.run_id, "r2-c1")
        self.assertEqual(result.best_search.metric_value, 0.83)
        self.assertEqual(result.final_evaluation.metric_value, 0.84)
        self.assertAlmostEqual(result.improvement_from_baseline, 0.33)
        self.assertAlmostEqual(result.final_generalization_gap, 0.01)

    def test_failed_run_is_never_selected_even_when_metric_looks_better(self):
        from nonlinear_agent.reporting.domain_analysis import analyze_domain_report

        source = _source("minimize")
        source["executions"][2]["primary_metric_value"] = -999.0
        source["executions"][2]["metrics"]["val_mse"] = -999.0

        result = analyze_domain_report(source)

        self.assertEqual(result.best_search.run_id, "r2-c1")

    def test_round_best_is_direction_aware(self):
        from nonlinear_agent.reporting.domain_analysis import analyze_domain_report

        result = analyze_domain_report(_source("maximize"))

        self.assertEqual(
            [(item.round_index, item.run_id) for item in result.round_best],
            [(1, "r1-c1"), (2, "r2-c1")],
        )


class DomainReportFigureTest(unittest.TestCase):
    def test_writes_three_generic_figures_for_domain_without_images(self):
        from nonlinear_agent.reporting.domain_figures import write_domain_figures

        with tempfile.TemporaryDirectory() as tmp:
            paths = write_domain_figures(_source("minimize"), Path(tmp))

            self.assertEqual(
                set(paths), {"candidate_comparison", "best_so_far", "round_best"}
            )
            for path in paths.values():
                resolved = Path(path)
                self.assertTrue(resolved.is_file(), resolved)
                self.assertGreater(resolved.stat().st_size, 1000)

    def test_maximize_best_so_far_uses_increasing_incumbent(self):
        from nonlinear_agent.reporting.domain_figures import best_so_far_values

        values = best_so_far_values(_source("maximize"))

        self.assertEqual(values, [0.61, 0.83])


class DomainReportRenderTest(unittest.TestCase):
    def test_report_marks_best_and_final_and_embeds_generic_figures(self):
        from nonlinear_agent.reporting.domain_report import write_domain_report

        narrative = {
            "schema_version": 1,
            "task_id": "dynamic-report-001",
            "sections": {
                "executive_summary": {
                    "text": "搜索阶段已找到可验证候选。",
                    "evidence_refs": ["aggregate:performance"],
                },
                "performance_analysis": {
                    "text": "最终评测与搜索最优分别展示。",
                    "evidence_refs": ["metric:r2-c1", "final:r2-c1-final"],
                },
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            result = write_domain_report(
                tmp,
                _source("minimize"),
                output_dir="reports/dynamic-report",
                narrative=narrative,
            )
            root = Path(tmp)
            html_path = root / result["html_path"]
            rendered = html_path.read_text(encoding="utf-8")

            self.assertIn("搜索最优", rendered)
            self.assertIn("r2-c1", rendered)
            self.assertIn("0.18", rendered)
            self.assertIn("最终评测", rendered)
            self.assertIn("r2-c1-final", rendered)
            self.assertIn("val_mse", rendered)
            self.assertIn("相对基线提升", rendered)
            self.assertIn("0.32", rendered)
            self.assertIn("candidate-comparison.png", rendered)
            self.assertIn("best-so-far.png", rendered)
            self.assertIn("round-best.png", rendered)
            self.assertIn("搜索阶段已找到可验证候选", rendered)
            self.assertEqual(set(result["figures"]), {
                "candidate_comparison", "best_so_far", "round_best"
            })
            for relative in result["figures"].values():
                self.assertTrue((root / relative).is_file())


if __name__ == "__main__":
    unittest.main()
