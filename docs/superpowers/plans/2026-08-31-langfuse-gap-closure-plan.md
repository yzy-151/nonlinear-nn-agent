# Langfuse Gap Closure Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 修复 Langfuse 埋点缺口，用真实 API `3×4` 实验重新验收，并更新问题定位手册和截图。

**Architecture:** 在项目自有 observability adapter 中扩展 span/guardrail/score API，在 SSE stream 边界将 LangGraph update 转换为稳定的观测语义。不修改 Agent 决策逻辑，不放宽契约。

**Tech Stack:** Python 3.11、Langfuse SDK v4、LangGraph、FastAPI、unittest、Playwright Chromium、Pillow。

---

### Task 1: 遥测契约测试

**Files:**
- Modify: `tests/test_langfuse_observability.py`
- Modify: `tests/test_multi_agent_server.py`

- [x] 添加失败测试：Timeline 使用 span/event_kind，不传 `event` type。
- [x] 添加失败测试：首轮事件自动补 `round_index=1`。
- [x] 添加失败测试：PlanGate 产生 guardrail，Execution 产生 candidate/stage tools。
- [x] 添加失败测试：失败终态设置 ERROR 并写入 scores。
- [x] 运行新测试，确认因缺少行为而失败。

### Task 2: Adapter 与 Stream 实现

**Files:**
- Modify: `src/nonlinear_agent/observability.py`
- Modify: `src/nonlinear_agent/server.py`

- [x] 新增 `span_event`、`score_trace`、错误终态和服务元数据 API。
- [x] 归一化轮次并记录每轮 token/cost 聚合。
- [x] 把 PlanGate 写成 guardrail observation，并保留引用/预算/错误证据。
- [x] 将 Execution 候选及可验证阶段写成 tool observation。
- [x] 为终态写入 Langfuse scores，将非成功终态标记 ERROR。
- [x] 运行测试至全部通过。

### Task 3: Domain/HITL/checkpoint/cancel 元数据

**Files:**
- Modify: `src/nonlinear_agent/server.py`
- Modify: `tests/test_langfuse_observability.py`

- [x] Domain 三阶段增加 operation ID/action/revision 元数据。
- [x] checkpoint resume、HITL 与 cancel 事件写入 span event。
- [x] 添加脱敏与状态测试并运行相关 server 测试。

### Task 4: 真实 API 重验

**Files:**
- Create: `docs/observability/evidence/2026-08-31-v2/`

- [x] 启动配置项目 `.env.local` 的 FastAPI 后端。
- [x] 执行与上次一致的 DeepSeek API、nonlinear-modeling、3 rounds × 4 experiments、Auto 运行。
- [x] 保存脱敏 SSE 与安全摘要，查询 Langfuse 验证 observation/score/metadata。
- [x] 确认无 `Unknown observation type` 警告。

### Task 5: Playwright 截图与标注

**Files:**
- Create: `scripts/observability/capture_langfuse_acceptance.js`
- Create: `scripts/observability/annotate_screenshots.py`
- Create: `docs/assets/observability/v2/`

- [x] 复用 Storm 截图脚本的 Firefox Cookie SQLite 只读、内存 `addCookies()` 和无头 Chrome 方式。
- [x] 截取 Session、Trace root、PlanGate、Execution candidate/stage、Scores 页。
- [x] 复用指定 Pillow 标注风格生成中文红框证据图。
- [x] 确认脚本不打印、写出或序列化 Cookie 值。

### Task 6: 手册、验证与版本

**Files:**
- Modify: `docs/observability/langfuse-runbook-2026-08-31.md`
- Modify: `README.md`

- [x] 保留不过时的架构、安全和历史实验内容。
- [x] 将埋点问题更新为修复前/根因/方案/验收，新问题写明操作、定位、处置与建议。
- [x] 运行相关测试、文档链接、敏感信息与 `git diff --check`。
- [x] 提交 `version/v4.12.0-langfuse-gap-closure`，合并并推送 `main`。
