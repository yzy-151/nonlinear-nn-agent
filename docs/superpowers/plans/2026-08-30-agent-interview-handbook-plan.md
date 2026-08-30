# NNAgent Agent 开发岗位面试手册实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 交付一份 35–45 页、约 40 道问答、事实可追溯且适合 Agent Harness/Runtime 岗位的中文面试 PDF。

**Architecture:** 以 Markdown 为内容真源，以 JSON 证据索引约束量化陈述，以确定性脚本生成带打印样式的 HTML，再复用项目 Chromium 渲染器生成 PDF。内容验收和视觉验收分开：unittest 检查章节、题量和证据引用，PDF 文本抽取与逐页图片检查负责排版质量。

**Tech Stack:** Python 3.11、Markdown、HTML/CSS、Chromium headless PDF、PyMuPDF、pdfplumber、Pillow、unittest。

---

## 文件结构

- `docs/interview/nnagent-agent-engineering-interview-handbook.md`：手册内容真源。
- `docs/interview/evidence-index.json`：量化结果、事实边界和代码定位台账。
- `docs/interview/nnagent-agent-engineering-interview-handbook.html`：可打印 HTML。
- `docs/interview/NNAgent-Agent开发岗位面试手册.pdf`：最终 PDF。
- `docs/interview/assets/agent-deterministic-boundary.png`：Agent 自由度与确定性边界图。
- `docs/interview/assets/agent-troubleshooting-tree.png`：故障定位树。
- `scripts/render_interview_handbook.py`：HTML、附加图和 PDF 生成器。
- `tests/test_interview_handbook.py`：内容结构、证据与产物测试。
- `pyproject.toml`：增加仅用于手册构建和 QA 的 optional dependency。

### Task 1: 建立证据台账与内容契约

**Files:**
- Create: `docs/interview/evidence-index.json`
- Create: `tests/test_interview_handbook.py`

- [ ] **Step 1: 编写失败测试，约束证据索引结构**

```python
import json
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
```

- [ ] **Step 2: 运行测试并确认因索引缺失而失败**

Run: `python -m unittest tests.test_interview_handbook.InterviewHandbookTest.test_evidence_index_points_to_existing_sources -v`

Expected: `FileNotFoundError` 指向 `docs/interview/evidence-index.json`。

- [ ] **Step 3: 从当前仓库建立证据索引**

索引至少覆盖：Domain contract/registry/builder、双轨候选、PlanGate、Coding candidate package、Execution gates、Reflection facts、typed memory、knowledge allowlist、checkpoint/HITL、sandbox/cancel、EvidenceBundle/report fidelity、agent behavior benchmark、search ablation 和 runtime reliability。实验 claim 必须包含 `protocol`、`sample_size`、`provider`、`metric` 和 `value`；scripted claim 明确 `no_llm_reasoning_claim=true`。

- [ ] **Step 4: 运行证据测试**

Run: `python -m unittest tests.test_interview_handbook.InterviewHandbookTest.test_evidence_index_points_to_existing_sources -v`

Expected: `OK`。

- [ ] **Step 5: 提交证据台账**

```powershell
git add docs/interview/evidence-index.json tests/test_interview_handbook.py
git commit -m "docs: index interview handbook evidence"
```

### Task 2: 撰写项目叙事、简历 Bullet 与事实边界

**Files:**
- Create: `docs/interview/nnagent-agent-engineering-interview-handbook.md`
- Modify: `tests/test_interview_handbook.py`

- [ ] **Step 1: 增加内容结构失败测试**

```python
    def test_handbook_has_required_interview_sections(self):
        text = (ROOT / "docs/interview/nnagent-agent-engineering-interview-handbook.md").read_text(encoding="utf-8")
        required = (
            "项目名片", "30 秒介绍", "1 分钟介绍", "3 分钟介绍",
            "中文简历 Bullet", "英文简历 Bullet", "事实边界",
            "Bad Case", "STAR", "成就事项", "面试题库",
        )
        for heading in required:
            self.assertIn(heading, text)
        self.assertNotIn("我主要负责前端", text)
        self.assertNotIn("我主要负责 UI", text)
```

- [ ] **Step 2: 运行测试并确认内容源缺失**

Run: `python -m unittest tests.test_interview_handbook.InterviewHandbookTest.test_handbook_has_required_interview_sections -v`

Expected: `FileNotFoundError`。

- [ ] **Step 3: 写入项目叙事章节**

内容包括项目名片、核心矛盾、技术栈、个人职责、30 秒/1 分钟/3 分钟介绍、6 条中文 bullet、4 条英文 bullet，以及“能说/谨慎说/不能说”的事实边界。每个量化 bullet 使用 `[证据: claim_id]`，不使用未进入证据索引的数字。

- [ ] **Step 4: 运行章节测试**

Run: `python -m unittest tests.test_interview_handbook.InterviewHandbookTest.test_handbook_has_required_interview_sections -v`

Expected: `OK`。

- [ ] **Step 5: 提交项目叙事**

```powershell
git add docs/interview/nnagent-agent-engineering-interview-handbook.md tests/test_interview_handbook.py
git commit -m "docs: write nnagent interview narrative"
```

### Task 3: 撰写 Bad Case、技术决策与 STAR 故事

**Files:**
- Modify: `docs/interview/nnagent-agent-engineering-interview-handbook.md`
- Modify: `tests/test_interview_handbook.py`

- [ ] **Step 1: 增加案例覆盖失败测试**

```python
    def test_handbook_covers_engineering_bad_cases_and_star(self):
        text = (ROOT / "docs/interview/nnagent-agent-engineering-interview-handbook.md").read_text(encoding="utf-8")
        for marker in (
            "Planner 上下文缺失", "CodingAgent 代码不确定性", "Reflection 策略污染",
            "Priors 缺失", "进程所有权", "短期 History", "评测口径混淆",
            "动态 Domain 报告", "Baseline 接入成本",
        ):
            self.assertIn(marker, text)
        self.assertGreaterEqual(text.count("#### STAR"), 4)
```

- [ ] **Step 2: 运行测试确认案例尚不完整**

Run: `python -m unittest tests.test_interview_handbook.InterviewHandbookTest.test_handbook_covers_engineering_bad_cases_and_star -v`

Expected: `FAIL` 并列出首个缺失 marker。

- [ ] **Step 3: 写入九类 Bad Case 和四个 STAR**

每个 Bad Case 使用“现象 → 根因 → 定位 → 改进 → 结果 → 残余风险”；STAR 使用 Situation、Task、Action、Result，并额外给出“面试追问时的代码落点”。重点把 CodingAgent 与 ExecutionAgent 的职责收敛讲成主故事，不把 LLM 生成代码成功归因于固定 train/eval 逻辑。

- [ ] **Step 4: 运行案例测试并提交**

Run: `python -m unittest tests.test_interview_handbook.InterviewHandbookTest.test_handbook_covers_engineering_bad_cases_and_star -v`

Expected: `OK`。

```powershell
git add docs/interview/nnagent-agent-engineering-interview-handbook.md tests/test_interview_handbook.py
git commit -m "docs: add agent engineering case studies"
```

### Task 4: 撰写 40 道面试题与故障定位框架

**Files:**
- Modify: `docs/interview/nnagent-agent-engineering-interview-handbook.md`
- Modify: `tests/test_interview_handbook.py`

- [ ] **Step 1: 增加题量和回答结构失败测试**

```python
import re

    def test_question_bank_has_38_to_45_grounded_answers(self):
        text = (ROOT / "docs/interview/nnagent-agent-engineering-interview-handbook.md").read_text(encoding="utf-8")
        questions = re.findall(r"^### Q\d{2}：", text, flags=re.MULTILINE)
        self.assertGreaterEqual(len(questions), 38)
        self.assertLessEqual(len(questions), 45)
        self.assertEqual(text.count("**推荐回答：**"), len(questions))
        self.assertEqual(text.count("**代码/证据落点：**"), len(questions))
        self.assertGreaterEqual(text.count("**定位步骤：**"), 8)
```

- [ ] **Step 2: 运行测试确认题库数量不足**

Run: `python -m unittest tests.test_interview_handbook.InterviewHandbookTest.test_question_bank_has_38_to_45_grounded_answers -v`

Expected: `FAIL`，题量小于 38。

- [ ] **Step 3: 写入 40 道题**

按设计说明的七类题目分配为 6/7/6/5/7/5/4，共 40 题。每题包含面试意图、推荐回答、代码/证据落点、常见追问和易错点；至少八题带分层定位步骤，至少六题明确回答“为什么用 X、不用 Y”。

- [ ] **Step 4: 运行题库测试并提交**

Run: `python -m unittest tests.test_interview_handbook.InterviewHandbookTest.test_question_bank_has_38_to_45_grounded_answers -v`

Expected: `OK`。

```powershell
git add docs/interview/nnagent-agent-engineering-interview-handbook.md tests/test_interview_handbook.py
git commit -m "docs: add agent engineering interview qna"
```

### Task 5: 生成技术图、HTML 与 PDF

**Files:**
- Create: `scripts/render_interview_handbook.py`
- Create: `docs/interview/assets/agent-deterministic-boundary.png`
- Create: `docs/interview/assets/agent-troubleshooting-tree.png`
- Create: `docs/interview/nnagent-agent-engineering-interview-handbook.html`
- Create: `docs/interview/NNAgent-Agent开发岗位面试手册.pdf`
- Modify: `pyproject.toml`
- Modify: `tests/test_interview_handbook.py`

- [ ] **Step 1: 增加生成产物失败测试**

```python
    def test_handbook_exports_exist_and_are_nontrivial(self):
        root = ROOT / "docs/interview"
        for relative, minimum in (
            ("nnagent-agent-engineering-interview-handbook.html", 100_000),
            ("NNAgent-Agent开发岗位面试手册.pdf", 500_000),
            ("assets/agent-deterministic-boundary.png", 20_000),
            ("assets/agent-troubleshooting-tree.png", 20_000),
        ):
            path = root / relative
            self.assertTrue(path.is_file(), path)
            self.assertGreater(path.stat().st_size, minimum, path)
```

- [ ] **Step 2: 运行测试确认生成器和产物缺失**

Run: `python -m unittest tests.test_interview_handbook.InterviewHandbookTest.test_handbook_exports_exist_and_are_nontrivial -v`

Expected: `FAIL`。

- [ ] **Step 3: 增加手册构建依赖**

在 `pyproject.toml` 增加：

```toml
handbook = ["markdown>=3,<4", "pymupdf>=1.23,<2", "pdfplumber>=0.11,<1"]
```

- [ ] **Step 4: 实现确定性生成器**

`render_interview_handbook.py` 必须：读取 Markdown；使用 `markdown` 的 tables/fenced_code/toc 扩展；生成两张 2400px 宽的浅色技术图；把三张架构图、至少两张 benchmark 图和新增图复制为绝对 file URL；注入 A4 `@page`、页眉页脚、表格跨页、代码换行和图片分页规则；调用 `nonlinear_agent.reporting.html_pdf.html_to_pdf`。

主入口固定为：

```python
def main() -> None:
    source = ROOT / "docs/interview/nnagent-agent-engineering-interview-handbook.md"
    html_path = source.with_suffix(".html")
    pdf_path = source.parent / "NNAgent-Agent开发岗位面试手册.pdf"
    render_diagrams(source.parent / "assets")
    html_path.write_text(build_html(source), encoding="utf-8")
    html_to_pdf(html_path.resolve(), pdf_path.resolve(), timeout_seconds=180)
```

- [ ] **Step 5: 生成 HTML/PDF 并运行产物测试**

Run: `$env:PYTHONPATH=(Resolve-Path '.\src').Path; python scripts/render_interview_handbook.py`

Expected: 输出 HTML、PDF 和两张新增 PNG，退出码 0。

Run: `python -m unittest tests.test_interview_handbook.InterviewHandbookTest.test_handbook_exports_exist_and_are_nontrivial -v`

Expected: `OK`。

- [ ] **Step 6: 提交生成器和产物**

```powershell
git add pyproject.toml scripts/render_interview_handbook.py docs/interview tests/test_interview_handbook.py
git commit -m "docs: render agent interview handbook"
```

### Task 6: PDF 机械验收与视觉修订

**Files:**
- Modify: `scripts/render_interview_handbook.py`
- Modify: `docs/interview/nnagent-agent-engineering-interview-handbook.md`
- Modify: `docs/interview/nnagent-agent-engineering-interview-handbook.html`
- Modify: `docs/interview/NNAgent-Agent开发岗位面试手册.pdf`
- Create: `C:\Users\yzy\Desktop\codex\nonlinear-nn-agent\interview-handbook-qa-2026-08-30\`（临时 QA，不提交）

- [ ] **Step 1: 抽取 PDF 文本并检查页数与关键词**

Run:

```powershell
python -c "import fitz; p=fitz.open(r'docs/interview/NNAgent-Agent开发岗位面试手册.pdf'); text='\n'.join(x.get_text() for x in p); assert 30 <= len(p) <= 50, len(p); assert 'Q40：' in text; assert 'CodingAgent' in text; assert 'DomainContract' in text; print(len(p), len(text))"
```

Expected: 页数 30–50，关键文本存在。

- [ ] **Step 2: 渲染所有页面为 PNG 并生成 contact sheet**

使用 PyMuPDF 以 120 dpi 写入固定临时目录；生成每页缩略图和 4 列 contact sheet。逐页检查封面、目录、所有表格页、三张架构图页、两张新增技术图、题库起始页和最后一页。

- [ ] **Step 3: 修复裁切、孤行、过小文字与空白页**

通过 CSS 的 `break-inside`、`break-before`、表头重复、图片 `max-height` 和问答块分页规则修订；不得通过把正文缩小到 9 pt 以下解决溢出。

- [ ] **Step 4: 重新生成并重复机械验收**

Run: `$env:PYTHONPATH=(Resolve-Path '.\src').Path; python scripts/render_interview_handbook.py`

Run: `python -m unittest tests.test_interview_handbook -v`

Expected: 全部 `OK`。

- [ ] **Step 5: 提交视觉修订**

```powershell
git add scripts/render_interview_handbook.py docs/interview tests/test_interview_handbook.py
git commit -m "docs: polish interview handbook pdf"
```

### Task 7: 最终事实审计与交付

**Files:**
- Modify: `docs/interview/evidence-index.json`
- Modify: `docs/interview/nnagent-agent-engineering-interview-handbook.md`
- Modify: `docs/interview/nnagent-agent-engineering-interview-handbook.html`
- Modify: `docs/interview/NNAgent-Agent开发岗位面试手册.pdf`

- [ ] **Step 1: 核对每个实验数字的 claim id 与原始来源**

检查所有百分比、延迟、NMSE、case 数、pass@k、页数和模型/provider 描述；任何没有 claim id 的实验数字应删除、降级为定性描述或补充原始来源。

- [ ] **Step 2: 运行完整手册测试与相关项目测试**

Run: `python -m unittest tests.test_interview_handbook tests.test_agent_benchmark_cases tests.test_domain_registry tests.test_execution_backend tests.test_hitl_store -v`

Expected: 全部 `OK`。

- [ ] **Step 3: 验证 Git 只包含本任务文件**

Run: `git status --short`

Expected: 既有五个未提交文件保持未暂存；手册任务文件无未提交差异。

- [ ] **Step 4: 提交并推送版本分支与 main**

```powershell
git switch -c version/v4.10.0-agent-interview-handbook
git push -u origin version/v4.10.0-agent-interview-handbook
git switch main
git merge --ff-only version/v4.10.0-agent-interview-handbook
git push origin main
```

Expected: `main` 与版本分支指向同一最终提交，项目版本仍为 `v4.10.0`。
