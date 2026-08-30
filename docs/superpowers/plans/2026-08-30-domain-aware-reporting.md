# Domain-aware Reporting Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让内置域和用户生成域共享一套可审计的 WritingAgent 报告链路，正确展示动态指标、最优候选、最终评测、通用图表和领域产物。

**Architecture:** 执行层先生成与领域无关的结构化证据，确定性 `DomainReportAnalyzer` 根据 `ObjectiveSpec` 完成排序、达标判断、基线差值和聚合统计；通用图表层只消费分析结果。WritingAgent 只解释已计算事实并引用证据，统一渲染器负责 HTML/PDF，Domain 自有图片作为可选 artifact view 插入。

**Tech Stack:** Python 3.11、dataclasses、Matplotlib、现有 ModelRouter/WritingAgent、HTML/PDF renderer、unittest。

**Execution status (2026-08-30):** 已完成全部七项任务；定向 27 项、兼容回归 62 项和完整 613 项测试均通过（1 项按环境跳过）。真实历史生成域结果已重绘为 10 页 HTML/PDF，搜索最优、最终评测和三张通用图均完成视觉检查。

---

### Task 1: 定义动态报告证据和分析语义

**Files:**
- Create: `src/nonlinear_agent/reporting/domain_analysis.py`
- Create: `tests/test_domain_reporting.py`

- [ ] **Step 1: 写失败测试**：覆盖 `minimize`、`maximize`、失败记录过滤、并列最优、目标判断、搜索最优与最终评测分离。
- [ ] **Step 2: 运行测试确认因模块不存在而失败**：`python -m unittest tests.test_domain_reporting -v`。
- [ ] **Step 3: 最小实现**：定义 `DomainRunEvidence`、`DomainReportAnalysis` 和 `analyze_domain_report()`，所有排序只调用 `ObjectiveSpec.is_better()`。
- [ ] **Step 4: 运行测试确认通过**。

### Task 2: 修复通用报告数据源

**Files:**
- Modify: `src/nonlinear_agent/multi_agent_runtime.py`
- Modify: `tests/test_multi_agent_runtime.py`

- [ ] **Step 1: 写失败测试**：生成域报告源必须保留动态指标、全部 metrics、round index、artifact、成本和 `final_evaluation`。
- [ ] **Step 2: 运行目标测试并确认当前会丢失最终评测**。
- [ ] **Step 3: 修改 `_generic_report_source()`**：搜索结果与最终评测使用同一记录投影，不再写死 NMSE 字段。
- [ ] **Step 4: 运行目标测试和 Multi-Agent 回归测试**。

### Task 3: 生成与领域无关的科研图表

**Files:**
- Create: `src/nonlinear_agent/reporting/domain_figures.py`
- Modify: `tests/test_domain_reporting.py`

- [ ] **Step 1: 写失败测试**：至少生成候选对比、best-so-far、round-best 三张 PNG，支持 minimize/maximize、目标线和最终评测标记。
- [ ] **Step 2: 运行测试确认失败**。
- [ ] **Step 3: 实现 Matplotlib 图表**：只使用已验证数值，自动带上指标名、单位、方向、目标和最优值。
- [ ] **Step 4: 运行测试并检查 PNG 非空和像素尺寸**。

### Task 4: 统一 WritingAgent 证据输入

**Files:**
- Modify: `src/nonlinear_agent/writing_agent.py`
- Modify: `tests/test_writing_agent.py`

- [ ] **Step 1: 写失败测试**：动态指标证据包含 objective、搜索最优、最终评测、轮次统计、失败和成本；不能依赖 `nmse_db`。
- [ ] **Step 2: 运行测试确认现有 `TaskReportBuilder` 无法解析动态指标**。
- [ ] **Step 3: 增加 Domain evidence 构建路径**：数值和最优结论来自分析器，LLM 仅生成带 `evidence_refs` 的解释。
- [ ] **Step 4: 运行 WritingAgent 全部测试**。

### Task 5: 重构通用 HTML/PDF 报告

**Files:**
- Modify: `src/nonlinear_agent/reporting/domain_report.py`
- Modify: `tests/test_domain_reporting.py`

- [ ] **Step 1: 写失败测试**：HTML/PDF 必须包含最优候选、目标差距、最终评测、最优标记、三张图、轮次分析、失败统计、成本和复现命令。
- [ ] **Step 2: 运行测试确认旧模板只输出表格**。
- [ ] **Step 3: 实现统一报告**：渲染确定性分析、WritingAgent narrative 和领域 artifact previews；PDF 失败时保留 HTML/JSON/PNG 并返回明确 warning。
- [ ] **Step 4: 运行报告测试并抽取 PDF 文本验证关键字段**。

### Task 6: 所有 Domain 接入同一写作链路

**Files:**
- Modify: `src/nonlinear_agent/multi_agent_runtime.py`
- Modify: `tests/test_multi_agent_domains.py`
- Modify: `tests/test_multi_agent_server.py`

- [ ] **Step 1: 写失败测试**：`controlled` 生成域也必须调用 WritingAgent，离线测试可注入确定性 narrative。
- [ ] **Step 2: 运行测试确认当前 `_writing_worker()` 直接绕过 WritingAgent**。
- [ ] **Step 3: 删除模式分流**：根据 source schema 选择 evidence builder，但统一经过 WritingAgent 和 domain report renderer。
- [ ] **Step 4: 运行 Multi-Agent 与服务端测试**。

### Task 7: 双域端到端验收与文档维护

**Files:**
- Modify: `docs/guides/domain-builder-multi-agent.md`
- Modify: `README.md`

- [ ] **Step 1: 运行生成域离线端到端案例**：确认最优候选、最终评测和通用图表进入报告。
- [ ] **Step 2: 运行 nonlinear-modeling 报告回归**：确认 PSD 与模型架构图不丢失。
- [ ] **Step 3: 运行完整测试套件**：`python -m unittest discover -s tests -p 'test_*.py' -q`。
- [ ] **Step 4: 更新操作文档和 README 报告能力说明**。
- [ ] **Step 5: 检查 `git diff`，仅提交本任务文件；保留用户既有未提交文档改动。**

## 验收标准

- minimize/maximize 均正确选优，失败实验不参与最优排序。
- 报告同时展示搜索最优与独立最终评测，不再丢失 final evaluation。
- 没有领域图片的新 Domain 仍生成至少三张通用图。
- 有 PSD 等领域产物的 Domain 能追加预览，不影响通用主干。
- WritingAgent 的数字来自结构化证据并通过 fidelity 检查。
- HTML/PDF 明确展示指标、方向、单位、目标、最优配置、目标差距、成本、失败和复现方式。
- 原有通信域报告测试与生成域 Multi-Agent 测试全部通过。
