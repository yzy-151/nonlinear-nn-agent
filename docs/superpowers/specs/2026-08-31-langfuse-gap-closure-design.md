# Langfuse 埋点缺口收敛设计

## 目标

在不改变 NNAgent 决策与执行语义的前提下，修复首轮轮次缺失、Timeline 类型降级、PlanGate 无独立观测、Execution 粒度不足、业务失败状态不准、成本聚合不完整、运行元数据不足和 Langfuse Score 缺失等问题。

## 观测模型

- 根 Agent：一次用户任务，记录 run/session/domain/git/domain revision/config hash/backend/approval 和终态。
- Agent：Idea/Plan、Coding、Execution、Writing 角色边界。
- Guardrail：PlanGate 契约验证，记录 allowlist、citation、budget 与结构化错误。
- Tool：Execution 的每个候选以及 preflight/train/eval/artifact 阶段。当前运行时只暴露聚合结果时，按候选状态生成事实阶段，不伪造未知耗时。
- Span：Timeline/checkpoint/HITL/cancel 状态事件，使用 `span` 并在 metadata 中标记 `event_kind`，不再传入 SDK 不支持的 `event` 类型。
- Generation：每次 LLM 调用的 prompt/output/token/cost/retry。
- Score：`target_hit`、`contract_valid`、`runtime_failure`、`best_metric`、`candidate_success_rate`。

## 数据流

`stream_multi_agent_events` 从 LangGraph update 获取 node/delta/timeline，先归一化 `round_index`，再通过专用遥测函数写入 Guardrail、Execution candidate/stage、Timeline 和 Score。根节点按轮次聚合 token/cost，并在终态将非成功业务状态标记为 `ERROR`。

Domain preview/confirm/verify 继续使用同一 Session，并增加稳定 `operation_id`、action 和 domain revision，以便跨三个请求过滤。不强行把独立 HTTP 请求伪造成同一 OpenTelemetry trace。

## 数据安全

- Cookie 只由 Playwright 从已授权 Firefox 配置的 SQLite 副本读取，仅通过 `context.addCookies()` 进入浏览器内存。
- 脚本不打印、序列化或写出 Cookie 值。
- API/Langfuse 密钥继续位于 Git 忽略的 `.env.local`。
- 原始数据集不上传。

## 验收标准

1. 后端不再输出 `Unknown observation type: event`。
2. 所有 Multi-Agent 角色事件均有整数 `round_index >= 1`。
3. Langfuse 中可见 `guardrail.plan_gate`、`execution.candidate.*`、`execution.stage.*` 和终态 Score。
4. `invalid_plan/error/cancelled` 根节点标记 `ERROR`，`completed` 不标记错误。
5. 根节点记录每轮与总 token/cost，并包含 service/version/git/config/domain metadata。
6. HITL/checkpoint/cancel 有稳定 Timeline span 与单元测试。
7. 真实 DeepSeek API 完成同配置 `3×4` 实验，Langfuse 数据可查。
8. 指定 Playwright 方法生成无头 Chrome 截图，并用指定标注风格生成中文红框图。
9. 问题定位手册保留仍有效内容，将已修复问题更新为修复前/根因/方案/验收，新发现问题按操作过程/定位/影响/处置/建议编写。
