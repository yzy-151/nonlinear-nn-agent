# Domain Builder UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在现有 Operations Console 中交付可运行的 baseline-to-Domain 可视化流程，并以三张可编辑图和精简 README 解释 v4.9 架构。

**Architecture:** 复用 `build_domain_draft/persist_domain_draft/verify_domain_baseline`，只新增明确的 verify HTTP 边界和原生前端视图。图源以 draw.io XML 为唯一可编辑源，自动导出 SVG/PNG；CI 在 Linux 安装报告测试所需浏览器与中文字体。

**Tech Stack:** FastAPI、原生 HTML/CSS/JavaScript、Python AST、draw.io XML、Playwright/Chromium、unittest、GitHub Actions。

---

### Task 1: Domain Builder API

**Files:** `tests/test_multi_agent_server.py`、`src/nonlinear_agent/server.py`

- [x] 编写 `/domains/drafts/verify` 的失败测试，要求返回 backend、security boundary、metric 和 artifacts。
- [x] 运行定向测试确认 endpoint 缺失导致失败。
- [x] 实现 workspace 内路径约束、draft 重建与显式验证 endpoint。
- [x] 运行 Domain Builder 与 server 定向测试。

### Task 2: Domain Builder Web Workspace

**Files:** `tests/test_web_ui.py`、`src/nonlinear_agent/web/index.html`、`src/nonlinear_agent/web/styles.css`、`src/nonlinear_agent/web/app.js`

- [x] 编写失败测试，要求第五运行模式、五节点流程、输入控件和 preview/confirm/verify 操作存在。
- [x] 增加 Domain Builder 起点、参数面板、节点图、结构化结果区和 Inspector 映射。
- [x] 实现 preview、confirm、verify 请求与 graph snapshot 状态推进。
- [x] 运行 Web UI/JavaScript 定向测试。

### Task 3: Editable Architecture Diagrams

**Files:** `docs/assets/architecture/nonlinear-agent-executive.*`、`nonlinear-agent-system.*`、`nonlinear-agent-async-sequence.*`、`scripts/render_architecture_diagrams.py`

- [x] 编写图源检查，要求三张 draw.io 图包含 v4.9 关键节点且页面尺寸合法。
- [x] 更新概览与详细图，新增异步时序图。
- [x] 从 draw.io XML 生成稳定 SVG，并渲染 PNG 做视觉检查。
- [x] 检查文字边界、浅色主题、最小字号和连线方向。

### Task 4: README And CI

**Files:** `README.md`、`.github/workflows/offline-ci.yml`、现有 v4.9 学习文档和计划

- [x] 精简 README 首屏、能力、架构和 Domain onboarding，替换过时截图及重复版本叙述。
- [x] 在 Linux CI 安装 Chromium 与 CJK 字体，配置报告渲染器使用可用浏览器。
- [x] 运行示例、API/UI 定向测试、完整回归、浏览器验收和图像检查。
- [x] 更新验收数字，提交 `version/v4.9.1-domain-builder-ui`，推送并快进 main。

### Task 5: Generated Domain Runtime Adapter

**Files:** `src/nonlinear_agent/domains/generated.py`、`src/nonlinear_agent/domains/registry.py`、`tests/test_domain_registry.py`

- [x] 从已确认 `domain.json` 和 schema 恢复 `DomainContract`、设计空间与 baseline 命令。
- [x] 通过域自有 `run_baseline` 工具执行结构化候选并返回动态主指标和 artifacts。
- [x] 扫描 `generated-domains` 最新 revision，未知域继续 fail closed。

### Task 6: Guided One-click Onboarding

**Files:** `src/nonlinear_agent/server.py`、`src/nonlinear_agent/web/index.html`、`src/nonlinear_agent/web/app.js`、`src/nonlinear_agent/web/styles.css`

- [x] 增加字段级中文校验与 API 错误映射。
- [x] 将三个按钮收敛为“一键分解”和“确认、验证并启用”。
- [x] 确认后刷新 Domain catalog，并提供跳转 Multi-Agent 的明确入口。

### Task 7: Domain-driven Multi-Agent UI

**Files:** `src/nonlinear_agent/server.py`、`src/nonlinear_agent/web/index.html`、`src/nonlinear_agent/web/app.js`、`tests/test_web_ui.py`

- [x] Multi-Agent 动态选择内置域和生成域。
- [x] 根据契约显示 metric、unit、direction、target、freedom level 和 tunable fields。
- [x] 结果表按当前 objective 排序和判定 target hit，不再写死 NMSE。

### Task 8: Human E2E And Delivery

**Files:** `README.md`、`docs/guides/domain-builder-multi-agent.md`

- [x] 恢复 README 动态 GIF，并保留新版 Domain Builder 截图。
- [x] 使用浏览器和真实 DeepSeek API 完成一轮新域 Multi-Agent。
- [x] 记录实际点击路径、结果、错误排查与产物入口，发布 version 分支并同步 main。

### Task 9: Architecture Diagram Redesign

**Files:** `scripts/render_architecture_diagrams.py`、`docs/assets/architecture/*`、`tests/test_web_ui.py`、`README.md`

- [x] 以浅色价值流重画系统定位图，只保留 Baseline 输入、Domain 接入、Agent 实验闭环和证据交付四个阶段。
- [x] 以分层组件图重画端到端架构，明确 `DomainContract`、`GeneratedBaselineDomain`、双轨候选、确定性执行与报告边界。
- [x] 将异步流程改为六泳道时序图，用分支区域表达失败重规划、持久 HITL 与唯一终态。
- [x] 在 README 说明 Baseline 最小输入契约、自动分解边界、人工确认点以及注册后运行路径，版本保持 `v4.10.0`。
- [x] 运行生成脚本、XML/SVG 校验、相关测试与图像人工检查，确认无文字溢出和冗余交叉箭头。
