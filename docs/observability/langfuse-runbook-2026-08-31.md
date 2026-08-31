# Langfuse 全链路观测与问题定位手册

## 1. 目的与边界

本文记录 NNAgent 在 2026-08-31 完成的 Langfuse 接入、真实 API 运行与问题定位证据。Langfuse 是远程分析面；本地 JSONL trace、LangGraph checkpoint、metrics 和 artifact 仍是可复现与审计的事实源。

遥测发送：Agent 输入/输出、LLM prompt/输出、候选配置与代码、指标、错误、耗时、token/cost 和 artifact 路径。遥测不发送原始训练数据，且会递归脱敏 secret、token、password、authorization 类字段。密钥只放在 Git 忽略的 `.env.local`。

SDK 用法遵循 Langfuse Python SDK v4 的 observation context propagation、generation、session 和 `flush()` 语义：

- [SDK overview](https://langfuse.com/docs/observability/sdk/overview)
- [Instrumentation](https://langfuse.com/docs/observability/sdk/instrumentation)
- [Sessions](https://langfuse.com/docs/observability/features/sessions)
- [Token and cost tracking](https://langfuse.com/docs/observability/features/token-and-cost-tracking)

## 2. 接入架构

`src/nonlinear_agent/observability.py` 是唯一 Langfuse 适配层，业务模块不直接依赖 SDK。

| 层级 | Langfuse 对象 | 内容 |
| --- | --- | --- |
| 用户任务 | root observation | domain、goal、rounds、budget、terminal status/error |
| Agent 角色 | agent observation | Idea/Plan、Coding、Execution、Writing 的结构化输入输出 |
| LLM 调用 | generation | model、messages、response、token usage、attempt count |
| 确定性执行 | tool observation | 候选、指标、失败事实、artifact |
| UI 时间线 | timeline span | 角色完成、回滚和终态事件 |

适配层以 `NNAGENT_LANGFUSE_ENABLED=1` 显式启用；缺少依赖、缺少凭据或导出失败时降级为 NoOp，不修改 Domain Builder 或 Multi-Agent 的返回值。

## 3. 启动与复现

`.env.local` 只需写变量名，本文不记录实际值：

```dotenv
DEEPSEEK_API_KEY=<local-only>
NNAGENT_LANGFUSE_ENABLED=1
LANGFUSE_SECRET_KEY=<local-only>
LANGFUSE_PUBLIC_KEY=<project-public-key>
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

启动后端：

```powershell
& 'D:\SOFTWARE\spyder\envs\storm\python.exe' agent.py serve --host 127.0.0.1 --port 52345
```

健康检查通过后，在 Firefox 中打开 Langfuse 的 NNAgent 项目。一次用户运行使用稳定 `session_id`，便于在 Sessions 页聚合回放。

## 4. Domain 分解真实任务

输入 Baseline：`examples/domain_onboarding/compact-nonlinear-baseline`。

1. `POST /domains/drafts`：静态分析入口、参数、指标和产物契约，状态 `review_required`。
2. `POST /domains/drafts/confirm`：生成内容寻址的 Domain 包 `generated-domains/compact-nonlinear-baseline/040f5acd52c6`。
3. `POST /domains/drafts/verify`：执行用户明确信任的 baseline，状态 `completed`。

验证事实：主指标 `nmse_db=-40.3`，产物为 `outputs/metrics.json` 与 `outputs/report.md`。Langfuse 中三个 root observation 分别对应 preview、confirm 和 verify，它们使用同一 Domain session 聚合。安全摘要见 [`evidence/2026-08-31/domain-decomposition.json`](evidence/2026-08-31/domain-decomposition.json)。

## 5. 真实 Multi-Agent 运行

### 5.1 完整成功链路

- Session：`langfuse-multiagent-3x4-20260831`
- Domain：`nonlinear-modeling`
- 设置：3 rounds × 4 experiments，DeepSeek API，Auto approval，target `-41 dB`
- 终态：`completed`
- Trace ID：`9e873ff6701259bdc4c0a9e5aee0ba69`
- 观测数：50，包含 17 Agent、6 Generation、14 Span、13 Tool
- 最优搜索候选：`tiny_mlp`，`NMSE=-40.7090 dB`，但参数量 `7922` 超过请求上限 `4000`
- 报告：`reports/langfuse-multiagent-3x4-20260831/task-report/`

这条 trace 验证了从 Plan 到 Writing/PDF 的端到端观测，也暴露了“终评候选与请求参数上限不一致”的契约问题。证据见 [`multiagent-summary.json`](evidence/2026-08-31/multiagent-summary.json)。

### 5.2 强制 CodingAgent 生成候选的诊断链路

- Session：`langfuse-multiagent-generated-3x4-20260831`
- 设置：3 rounds × 4 experiments，每轮至少一个生成模型，最多 50 epochs，最多 4000 parameters
- Trace ID：`2a78e1177429abfc75f3e438b5697dc4`
- 总耗时：6m45s
- Token：82,413 prompt + 27,038 completion = 109,451
- 终态：`invalid_plan`

第 1 轮 CodingAgent：4 个候选中 2 个通过、2 个失败，共 8 次修复尝试。最优可执行候选为 `complex_lstsq`，`NMSE=-37.4875 dB`，`3980` 参数。一个生成 MLP 在预检中被发现估算参数量约 `127k`，远超预算。

第 2 轮 CodingAgent：4 个候选中 3 个通过、1 个失败，共 6 次修复尝试。最优仍是 `complex_lstsq`，`NMSE=-37.4249 dB`，未超过第 1 轮。

第 3 轮 PlanGate 连续三次拒绝 Planner 输出，最终错误为候选引用了不在 allowlist 中的 `knowledge:verified-priors_md-*` 事实 ID。这证明“生成自由度”和“证据引用完整性”是两个独立的失败面。安全摘要见 [`multiagent-generated-summary.json`](evidence/2026-08-31/multiagent-generated-summary.json)。

## 6. 截图解读

### 6.1 Trace 总览

![Trace 总览](../assets/observability/langfuse-trace-overview-annotated-2026-08-31.png)

读图顺序：先看根节点的 Session/延迟/Token，再沿左侧调用树下钻，最后对比根输入契约和根输出终态。根输出的 `invalid_plan` 不是网络错误，而是 PlanGate 对未知事实引用的业务拒绝。

### 6.2 CodingAgent 失败证据

![CodingAgent 失败证据](../assets/observability/langfuse-coding-agent-annotated-2026-08-31.png)

这张图说明 CodingAgent 并非只产出一次代码：父 Agent 节点内有多个 generation，且输出明确记录 `attempt_count=4`和每次预检失败。用它可以区分“LLM 没有返回代码”、“代码不符合 plugin 契约”与“代码可运行但预算不合规”。

### 6.3 Observation 索引与 Execution 详情

![Observation 索引](../assets/observability/langfuse-observation-index-annotated-2026-08-31.png)

![ExecutionAgent 详情](../assets/observability/langfuse-execution-annotated-2026-08-31.png)

Observation 索引可按 Name/Type/Environment 过滤 Agent、Generation、Tool 和 Span。ExecutionAgent 详情展示 round、experiment ID、候选、历史最优、metrics 与 artifacts，因此可以从“某轮性能差”一直定位到具体候选和证据文件。

## 7. 典型问题诊断（只定位，本次不修复）

### P1：终评候选违反参数契约

- **现象**：完整成功链路最终选中 `7922` 参数候选，请求上限是 `4000`。
- **证据**：根输入保留目标，Execution/Final evaluation 保留 metrics。
- **推理**：该候选是注册 anchor，说明候选搜索门禁与最终选择门禁的契约口径不一致。
- **影响**：报告可以“达到较好 NMSE”，但不能声称“在 4000 参数内达到”。
- **下一步验证**：比对 PlanGate、CandidateRegistry 和 final-selection 的合法性判定集合。

### P1：Planner 引用了未注入的知识事实

- **现象**：第 3 轮三次 PlanGate 失败，终态 `invalid_plan`。
- **证据**：错误列出四个 `knowledge:verified-priors_md-*` 引用，均不在 allowlist。
- **推理**：Planner 知道某些知识片段的语义，但其输出中的 citation ID 没有与当轮可用事实对齐。
- **影响**：确定性 Gate 正确地阻止了无法审计的计划，但重试未能恢复。
- **下一步验证**：对比每次 Planner 输入的 `available_fact_refs` 与输出 citation。

### P2：CodingAgent 参数估算连续超预算

- **现象**：生成 MLP 四次修复后仍被预检拒绝，估算参数量约 127k，预算 4k。
- **证据**：CodingAgent 输出中的 `failure_facts` 保留每次参数估算。
- **推理**：LLM 修复了代码形式，但没有正确建模输入特征维度与 hidden width 对参数量的乘法影响。
- **影响**：修复 token 与延迟被消耗，但候选从未进入训练。
- **下一步验证**：查看各 generation 的 candidate shape 和预检计算式，确认错误是理解偏差而非计数器偏差。

### P2：搜索在第 2 轮后停滞

- **现象**：第 2 轮最优仍为 `complex_lstsq -37.4249 dB`，生成 MLP/Spline 没有超过 anchor。
- **证据**：每轮 Execution 的候选列表、NMSE 和模型类型。
- **推理**：多轮产生了新名称和新配置，但有效假设没有给出足够大的性能增益。
- **影响**：调用量增加，最优证据不增长。
- **下一步验证**：比对 round 1/2 的 hypothesis、expected information gain 与实际 delta。

### P3：Timeline 事件类型被 SDK 降级

- **现象**：后端日志多次出现 `Unknown observation type: event, falling back to span`。
- **证据**：Langfuse 索引中 timeline 项的类型是 Span。
- **推理**：当前 SDK v4 不接受适配层传入的 `event` observation type，因而自动回退。
- **影响**：数据未丢失，但类型语义和过滤体验不精确。
- **下一步验证**：核对 SDK 支持的 observation type 集合与 timeline 设计映射。

### P3：首轮 Timeline 的 `round_index` 缺失

- **现象**：首轮事件为 `null`，后续轮次为 2/3。
- **证据**：SSE 原始事件与 Langfuse timeline span metadata。
- **推理**：初始 state 与跨轮 state 的序列化口径不一致。
- **影响**：按轮次聚合耗时、cost 和错误时会遗漏首轮。
- **下一步验证**：追踪首次 graph invoke 与第二次 checkpoint resume 的 event builder。

## 8. 面试表达

> 我为 Domain Builder 和 LangGraph Multi-Agent 接入了可降级的 Langfuse 观测层。一次运行用稳定 Session 聚合，Plan、Coding、Execution、Writing 和 LLM generation 保留父子关系，并统一记录 token、cost、失败事实和 artifact。为了不让观测系统成为新的单点故障，导出异常只降级而不改变业务返回，本地 trace 仍作为审计事实源。我用一次 Domain 分解和两次真实 3×4 Multi-Agent 任务验证链路，定位出参数契约错位、知识 citation 失效、CodingAgent 参数估算偏差和 timeline 类型降级等具体问题。
