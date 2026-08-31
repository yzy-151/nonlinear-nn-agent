# Langfuse Observability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为 DomainBuilder 和 Multi-Agent 增加可降级的 Langfuse 全链路追踪，并用真实任务生成可分析证据。

**Architecture:** 新建独立 observability adapter，使用 Langfuse v4 context manager 建立根 observation、角色 observation 和 generation；业务模块只依赖项目适配器。现有 JSONL Trace 保持不变。

**Tech Stack:** Python 3.11、Langfuse Python SDK v4、FastAPI、LangGraph、unittest、Firefox。

---

### Task 1: 适配器契约与脱敏

**Files:**
- Create: `tests/test_langfuse_observability.py`
- Create: `src/nonlinear_agent/observability.py`
- Modify: `pyproject.toml`
- Modify: `requirements.txt`

- [x] 写禁用降级、递归脱敏、层级 observation 与 worker 包装的失败测试。
- [x] 运行 `python -m unittest tests.test_langfuse_observability -v`，确认因模块缺失失败。
- [x] 实现惰性 SDK 初始化、NoOp observation、payload 限长和 `flush()`。
- [x] 重新运行测试，确认通过。

### Task 2: LLM generation

**Files:**
- Modify: `src/nonlinear_agent/llm.py`
- Modify: `tests/test_llm_client.py`

- [x] 写测试，要求一次 `complete()` 产生 generation，记录 model、输入输出和 token delta。
- [x] 确认测试先失败。
- [x] 在重试边界外包裹 generation，异常时记录 error，不在 Trace 中写 API key。
- [x] 运行 LLM 与 observability 测试。

### Task 3: DomainBuilder 与 Multi-Agent 根 Trace

**Files:**
- Modify: `src/nonlinear_agent/server.py`
- Modify: `tests/test_domain_builder.py`
- Modify: `tests/test_multi_agent_server.py`

- [x] 写 endpoint/stream 测试，约束根 Trace 名、session、domain 和 timeline event。
- [x] 在 Domain 草稿、确认、验证路径建立层级 observation。
- [x] 在 `stream_multi_agent_events` 的 producer 线程建立根 Agent observation，并把 timeline 作为 event 发出。
- [x] 在 graph assembly 时包装四个 worker，使 LLM generation 自动成为对应角色子节点。

### Task 4: 真实运行与 Langfuse 取证

**Files:**
- Create: `docs/observability/langfuse-runbook-2026-08-31.md`
- Create: `docs/assets/observability/langfuse-*.png`

- [x] 安装项目依赖并启动 FastAPI 后端。
- [x] 对示例 baseline 执行 draft、confirm、verify。
- [x] 通过 SSE 执行 DeepSeek `3×4` 非线性建模任务并保存原始事件。
- [x] 刷新 Langfuse，查询真实 observation tree，记录 trace IDs。
- [x] Firefox 打开 Langfuse；采集全屏截图并制作红框、编号和中文说明。
- [x] 从证据中选择若干典型问题，按现象→证据→定位链路→影响→下一步验证编写说明，不在本任务修复。

### Task 5: 验证与版本化

- [x] 运行新增测试与相关 server/LLM/domain 测试（63 tests）。
- [x] 校验截图、文档路径、Trace IDs、敏感信息扫描和 Git diff。
- [x] 提交 `version/v4.11.0-langfuse-observability` 并合并至 `main`。
