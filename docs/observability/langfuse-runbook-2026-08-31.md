# Langfuse 全链路观测与问题定位手册

## 1. 目的与边界

本文记录 NNAgent 在 2026-08-31 完成的 Langfuse 接入、两轮埋点验收、真实 API 运行与问题定位证据。Langfuse 是远程分析面；本地 JSONL trace、LangGraph checkpoint、metrics 和 artifact 仍是可复现与审计的事实源。

遥测发送：Agent 输入/输出、LLM prompt/输出、候选配置与代码、指标、错误、耗时、token/cost 和 artifact 路径。遥测不发送原始训练数据，且会递归脱敏 secret、credential token、password、authorization 类字段。已知数值型用量字段（例如 `prompt_tokens`）使用显式安全白名单，避免把统计量误当凭据；同名字符串仍不会进入白名单。密钥只放在 Git 忽略的 `.env.local`。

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
| 门禁 | guardrail observation | PlanGate、参数预检、artifact validation、HITL decision |
| 执行阶段 | evaluator/span | 评测指标、失败阶段、每轮 token/cost 汇总 |
| UI 时间线 | timeline span | 角色完成、回滚和终态事件 |
| 运行质量 | trace score | run completed、contract valid、candidate success rate、best metric、target hit |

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

验证事实：主指标 `nmse_db=-40.3`，产物为 `outputs/metrics.json` 与 `outputs/report.md`。Langfuse 中三个 root observation 分别对应 preview、confirm 和 verify，它们使用同一 Domain session 聚合，并共享由 baseline 路径、命令、指标、方向、目标和入口生成的稳定 `operation_id`。安全摘要见 [`evidence/2026-08-31/domain-decomposition.json`](evidence/2026-08-31/domain-decomposition.json)。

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

### 5.3 埋点修复后的最终 3×4 验收

- Session：`langfuse-gap-v2-acceptance-3x4`
- Trace ID：`366c7d838f09e91aa8a719396291e696`
- 配置：DeepSeek API、`nonlinear-modeling`、3 rounds × 4 experiments、Auto approval、50 epochs、4000 parameters、target `-41 dB`
- 终态：`completed`；12 个候选中 11 个完成、1 个失败
- 最优 NMSE：`-40.70903176072566 dB`；未达到 `-41 dB`
- Observation：104 个，其中 17 Agent、10 Generation、26 Guardrail、23 Tool、14 Span、14 Evaluator
- 结构化子观测：3 个 PlanGate guardrail、12 个 candidate、35 个 execution stage、3 个 round summary
- 用量：47,489 prompt + 15,142 completion = 62,631 tokens；记录成本 `$0.02947823`
- Scores：`run_completed=true`、`candidate_success_rate=0.9167`、`best_metric=-40.7090`、`contract_valid=false`、`target_hit=false`
- 报告：`reports/langfuse-gap-v2-acceptance-3x4/task-report/task-report-langfuse-gap-v2-acceptance-3x4.pdf`

原始 SSE 见 [`multiagent-events-acceptance.sse`](evidence/2026-08-31-v2/multiagent-events-acceptance.sse)，Langfuse 脱敏汇总见 [`langfuse-acceptance-summary.json`](evidence/2026-08-31-v2/langfuse-acceptance-summary.json)。HTTP 成功不等于目标成功：本轮业务终态完成，但 `contract_valid` 和 `target_hit` 均为 false，正是新增 Score 需要表达的区别。

## 6. 截图解读

### 6.1 Session 输入、输出与评分

![最终 Session 验收](../assets/observability/v2/annotated/01-session-overview.png)

同一页同时核对输入契约、报告路径、Token/cost 汇总和五项 Score。先确认 `rounds=3`、`experiments_per_round=4`、参数上限与目标，再看输出 `status`，最后看 `contract_valid` 和 `target_hit`，避免把“流程跑完”误报成“实验达标”。

### 6.2 Trace 树与根证据

![最终 Trace 总览](../assets/observability/v2/annotated/02-trace-overview.png)

左侧调用树用于判断问题发生在哪个角色和哪个模型调用，顶部显示端到端耗时与 Token，右侧保留版本、commit、配置哈希、目标、预算、终态和报告路径。`service.name=nnagent` 已替代旧的 `unknown_service`。

### 6.3 PlanGate 与 Execution 分层

![PlanGate Guardrail](../assets/observability/v2/annotated/03-plan-gate-guardrail.png)

![失败候选](../assets/observability/v2/annotated/04-execution-candidate.png)

![执行阶段](../assets/observability/v2/annotated/05-execution-stage.png)

PlanGate 使用原生 Guardrail 类型；Execution 先按 candidate 分组，再展开 preflight、evaluation、artifact validation 或 failure。这样可以从失败候选直接看到“预算超限、代码错误、JSON 格式错误”等事实，不需要在一个聚合字符串里猜根因。

### 6.4 Trace Scores

![Trace Scores](../assets/observability/v2/annotated/06-scores-and-summary.png)

五项 Score 把运行是否完成、候选成功率、最佳指标、契约是否合法、目标是否命中分开表达，可用于筛选失败、低质量和违反约束的运行。本轮 `run_completed=true` 但 `contract_valid=false`、`target_hit=false`，语义符合实际。

### 6.5 历史截图（修复前）

以下图片保留作为问题发现过程的历史证据，不代表 v4.12.0 的当前埋点结构。

#### 6.5.1 Trace 总览

![Trace 总览](../assets/observability/langfuse-trace-overview-annotated-2026-08-31.png)

读图顺序：先看根节点的 Session/延迟/Token，再沿左侧调用树下钻，最后对比根输入契约和根输出终态。根输出的 `invalid_plan` 不是网络错误，而是 PlanGate 对未知事实引用的业务拒绝。

#### 6.5.2 CodingAgent 失败证据

![CodingAgent 失败证据](../assets/observability/langfuse-coding-agent-annotated-2026-08-31.png)

这张图说明 CodingAgent 并非只产出一次代码：父 Agent 节点内有多个 generation，且输出明确记录 `attempt_count=4`和每次预检失败。用它可以区分“LLM 没有返回代码”、“代码不符合 plugin 契约”与“代码可运行但预算不合规”。

#### 6.5.3 Observation 索引与 Execution 详情

![Observation 索引](../assets/observability/langfuse-observation-index-annotated-2026-08-31.png)

![ExecutionAgent 详情](../assets/observability/langfuse-execution-annotated-2026-08-31.png)

Observation 索引可按 Name/Type/Environment 过滤 Agent、Generation、Tool 和 Span。ExecutionAgent 详情展示 round、experiment ID、候选、历史最优、metrics 与 artifacts，因此可以从“某轮性能差”一直定位到具体候选和证据文件。

## 7. 具体操作与问题定位

### 7.1 操作过程

1. 在 `.env.local` 启用 Langfuse 与 DeepSeek，启动 `examples/nonlinear_fit/serve_harness.py --host 127.0.0.1 --port 52345`。
2. 向 `/multi-agent/langfuse-gap-v2-final-3x4/events` 提交与上次一致的 [`multiagent-request.json`](evidence/2026-08-31/multiagent-request.json)，将完整 SSE 保存为 [`multiagent-events-final.sse`](evidence/2026-08-31-v2/multiagent-events-final.sse)。
3. 先从 SSE 验证 3 个 round、12 个 experiment、每种 role 事件和唯一 terminal，防止只凭 HTTP 200 下结论。
4. 再按 session 查询 Langfuse trace，用 [`export_langfuse_acceptance.py`](../../scripts/observability/export_langfuse_acceptance.py) 分页统计 observation、ERROR 和 scores；脚本不导出 prompt、模型输出或凭据。
5. 使用 [`capture_langfuse_acceptance.js`](../../scripts/observability/capture_langfuse_acceptance.js) 从只读 Firefox Cookie SQLite 加载登录态，只在 Playwright context 内存中 `addCookies()`；不打印、不复制、不写出 Cookie 值。
6. 使用 [`annotate_screenshots.py`](../../scripts/observability/annotate_screenshots.py) 生成中文红框图，并逐张检查文字、全屏范围和证据指向。

### 7.2 已修复的埋点缺口

| 问题 | 如何定位 | 根因 | 修复 | 发现后怎么做 | 推荐方案 |
| --- | --- | --- | --- | --- | --- |
| Timeline 类型降级 | 后端出现 `Unknown observation type: event`，Langfuse 实际显示 Span | SDK v4 不支持 `event` observation type | `span_event()` 固定使用 Span，并写 `event_kind=timeline` | 先查 SDK 支持类型，再核对索引类型和服务日志 | 用项目 adapter 隔离 SDK 版本差异，不让业务层直接拼 observation type |
| 首轮 `round_index` 缺失 | 对比 SSE 第 1 轮和后续轮 metadata | 初始 LangGraph state 没有轮次默认值 | 初始 state 和每个 timeline event 均归一化为整数 1 | 检查 graph 首次 invoke 与 checkpoint resume 两条入口 | 在 stream 边界做 schema normalization，并用测试覆盖首轮 |
| PlanGate/Execution 粒度不足 | 旧 trace 只能看到聚合 role，不能下钻具体候选/阶段 | SSE 事件直接映射成单个 timeline span | 增加 PlanGate guardrail、candidate tool、preflight/evaluation/artifact/failure 子观测 | 从 ERROR candidate 下钻失败 stage，再关联 round 与 LLM generation | 业务门禁用 Guardrail，候选用 Tool，指标用 Evaluator，失败阶段用 ERROR Span |
| 业务失败仍显示成功 | `invalid_plan` trace 没有 ERROR，无法筛选 | 只在 Python exception 时标错，未解释业务终态 | 非 completed terminal 更新根 level；增加五项 Trace Score | 同时核对 root level、terminal 和 scores | 把传输成功、流程完成、契约有效、目标命中拆成独立维度 |
| Token/cost 无运行级汇总 | 旧 trace 只能逐 generation 估算 | 没有 round/root aggregator | 增加每轮和根级 prompt/completion/total/cost 汇总 | 先核对各 generation，再核对 round 之和等于 root | 聚合在 SSE/graph 边界完成，原始 generation usage 仍保留 |
| Token 统计被误脱敏 | 首次修复后 trace 中 cost 正常但 `prompt_tokens=[REDACTED]` | 脱敏器把所有含 `token` 的键都当凭据 | 仅对白名单中的数值型 usage/token budget 保留，其余 token 字段继续脱敏 | 遇到字段消失先检查 sanitize 后 payload，再看 exporter | “默认脱敏 + 数值统计显式白名单”，不要把密钥规则整体放宽 |
| Domain 三步难关联 | preview/confirm/verify 是三个 HTTP root | 跨 HTTP 请求不能共享同一 OTel trace | 同一 session，并加入稳定 `operation_id` 和 action | 按 operation ID 聚合，再按 action 排序 | 保留真实 HTTP 边界，不伪造跨请求父子 span |
| HITL/checkpoint/cancel 不可见 | 旧 trace 没有控制面节点 | 只观测业务 worker | 加入 `hitl.decision` guardrail、`checkpoint.resume` 和 `run.cancel.requested` span | 控制面异常先查独立 control trace，再关联 session | 控制面使用同一 session 的独立 trace，避免跨线程上下文伪关联 |

修复验收：专项测试 15 项通过；最终 trace 中 Timeline 全部为 Span、首轮为 `round_index=1`、服务名为 `nnagent`，Token 数值正常，5 个 Score 可见，后端未再出现 observation type 警告。

### 7.3 仍需处理的业务问题

### P1：终评候选违反参数契约

- **现象**：完整成功链路最终选中 `7922` 参数候选，请求上限是 `4000`。
- **证据**：根输入保留目标，Execution/Final evaluation 保留 metrics。
- **推理**：该候选是注册 anchor，说明候选搜索门禁与最终选择门禁的契约口径不一致。
- **影响**：报告可以“达到较好 NMSE”，但不能声称“在 4000 参数内达到”。
- **发现后怎么做**：先停止使用该 run 作为“4000 参数内达标”的简历证据，再比对 PlanGate、CandidateRegistry 和 final-selection 的合法性集合。
- **建议方案**：注册 anchor 也必须经过统一 candidate contract；final selection 只从 `contract_valid=true` 集合选择，若为空则明确失败而不是回退到超预算 anchor。

### P2：Planner 引用了未注入的知识事实

- **现象**：第 3 轮三次 PlanGate 失败，终态 `invalid_plan`。
- **证据**：错误列出四个 `knowledge:verified-priors_md-*` 引用，均不在 allowlist。
- **推理**：Planner 知道某些知识片段的语义，但其输出中的 citation ID 没有与当轮可用事实对齐。
- **影响**：确定性 Gate 正确地阻止了无法审计的计划，但重试未能恢复。
- **发现后怎么做**：对比每次 Planner 输入的 `available_fact_refs` 与输出 citation，判断是检索未注入、ID 映射变化还是模型自行编造。
- **建议方案**：Planner 只选择结构化事实对象中的 ID；Gate 返回未知 ID 和合法 ID 集合；重试 prompt 只纠正引用，不重新生成整轮计划。

### P3：CodingAgent 参数估算连续超预算

- **现象**：生成 MLP 四次修复后仍被预检拒绝，估算参数量约 127k，预算 4k。
- **证据**：CodingAgent 输出中的 `failure_facts` 保留每次参数估算。
- **推理**：LLM 修复了代码形式，但没有正确建模输入特征维度与 hidden width 对参数量的乘法影响。
- **影响**：修复 token 与延迟被消耗，但候选从未进入训练。
- **发现后怎么做**：查看各 generation 的 candidate shape 和预检计算式，确认错误是模型理解偏差而非计数器偏差；把同一失败分类的连续重试单独统计。
- **建议方案**：在 CodingAgent 输入中提供由执行器计算的 feature dimension 和参数预算公式；第一次超限后返回最大可行宽度等结构化约束，连续同类失败触发注册模型回退。

### P4：搜索在第 2 轮后停滞

- **现象**：第 2 轮最优仍为 `complex_lstsq -37.4249 dB`，生成 MLP/Spline 没有超过 anchor。
- **证据**：每轮 Execution 的候选列表、NMSE 和模型类型。
- **推理**：多轮产生了新名称和新配置，但有效假设没有给出足够大的性能增益。
- **影响**：调用量增加，最优证据不增长。
- **发现后怎么做**：比对各轮 hypothesis、expected information gain、配置距离和实际 metric delta，区分“候选重复”和“新候选无收益”。
- **建议方案**：把 novelty、预期信息增益和历史距离加入 PlanGate；连续两轮无提升时触发早停或切换搜索策略，而不是继续消耗相同预算。

## 8. 面试表达

> 我为 Domain Builder 和 LangGraph Multi-Agent 接入了可降级的 Langfuse 观测层。一次运行用稳定 Session 聚合，Plan、Coding、Execution、Writing 和 LLM generation 保留父子关系，并统一记录 token、cost、失败事实和 artifact。为了不让观测系统成为新的单点故障，导出异常只降级而不改变业务返回，本地 trace 仍作为审计事实源。我先用真实 3×4 任务发现 timeline 类型降级、首轮轮次缺失、业务终态未标错和 Token 误脱敏，再通过 adapter、schema normalization、guardrail/candidate/stage 分层和 trace score 修复。最终 3×4 trace 有 104 个 observation，能直接定位 1 个失败候选的超预算、代码和格式错误，同时如实显示流程完成但契约与目标未达成。
