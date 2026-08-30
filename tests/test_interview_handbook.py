import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class InterviewHandbookTest(unittest.TestCase):
    def test_evidence_index_points_to_existing_sources(self):
        path = ROOT / "docs/interview/evidence-index.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(payload["claims"]), 12)
        for claim in payload["claims"]:
            self.assertIn(claim["kind"], {"implemented", "experiment", "future"})
            self.assertTrue(claim["statement"])
            for source in claim["sources"]:
                self.assertTrue((ROOT / source["path"]).exists(), source)

    def test_handbook_has_required_interview_sections(self):
        text = (ROOT / "docs/interview/nnagent-agent-engineering-interview-handbook.md").read_text(encoding="utf-8")
        required = ("项目名片", "30 秒介绍", "1 分钟介绍", "3 分钟介绍", "中文简历 Bullet", "英文简历 Bullet", "事实边界", "Bad Case", "STAR", "成就事项", "面试题库")
        for heading in required:
            self.assertIn(heading, text)
        self.assertNotIn("我主要负责前端", text)
        self.assertNotIn("我主要负责 UI", text)

    def test_handbook_covers_engineering_bad_cases_and_star(self):
        text = (ROOT / "docs/interview/nnagent-agent-engineering-interview-handbook.md").read_text(encoding="utf-8")
        for marker in ("Planner 上下文缺失", "CodingAgent 代码不确定性", "Reflection 策略污染", "Priors 缺失", "进程所有权", "短期 History", "评测口径混淆", "动态 Domain 报告", "Baseline 接入成本"):
            self.assertIn(marker, text)
        self.assertGreaterEqual(text.count("#### STAR"), 4)

    def test_question_bank_has_38_to_45_grounded_answers(self):
        text = (ROOT / "docs/interview/nnagent-agent-engineering-interview-handbook.md").read_text(encoding="utf-8")
        questions = re.findall(r"^### Q\d{2}：", text, flags=re.MULTILINE)
        self.assertGreaterEqual(len(questions), 38)
        self.assertLessEqual(len(questions), 45)
        self.assertEqual(text.count("**推荐回答：**"), len(questions))
        self.assertEqual(text.count("**代码/证据落点：**"), len(questions))
        self.assertGreaterEqual(text.count("**定位步骤：**"), 8)

    def test_handbook_exports_exist_and_are_nontrivial(self):
        root = ROOT / "docs/interview"
        for relative, minimum in (("nnagent-agent-engineering-interview-handbook.html", 80_000), ("NNAgent-Agent开发岗位面试手册.pdf", 500_000), ("assets/agent-deterministic-boundary.png", 20_000), ("assets/agent-troubleshooting-tree.png", 20_000)):
            path = root / relative
            self.assertTrue(path.is_file(), path)
            self.assertGreater(path.stat().st_size, minimum, path)


if __name__ == "__main__":
    unittest.main()
