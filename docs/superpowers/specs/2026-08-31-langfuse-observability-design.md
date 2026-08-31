# Langfuse 全链路观测设计

## 目标

在不改变 NNAgent 现有 JSONL Trace、LangGraph checkpoint 和实验产物语义的前提下，将 DomainBuilder、Multi-Agent 角色、LLM generation、执行结果和报告产物发送到 Langfuse，支持按一次用户运行回放、过滤和定位问题。

## 设计选择

采用 Langfuse Python SDK v4 的原生 observation/context propagation。现有本地 Trace 继续作为可复现与审计事实源；Langfuse 是可选的分析后端。缺少依赖、缺少凭据或导出失败时，业务流程继续执行，并由本地日志保留事实。

## Trace 结构

- `domain-decomposition`：根 Agent observation；子节点为 static analysis、package persistence、baseline verification。
- `multi-agent-nonlinear-modeling`：根 Agent observation；按运行 ID 设置 session，附带 domain、rounds、experiments、目标指标和预算。
- 角色 observation：`idea_plan`、`coding`、`execution`、`writing`，输入输出为经过脱敏和限长的结构化 handoff。
- LLM generation：记录 role、model、prompt、response、prompt/completion token、重试错误和耗时。
- Timeline event：记录 PlanGate、final evaluation、terminal、failure facts、artifact refs 和每轮指标。

## 安全与故障边界

- `api_key`、`authorization`、`token`、`secret`、`password` 键递归替换为 `[REDACTED]`。
- 超长代码和 prompt 按配置限长，并记录原始长度与截断标记。
- Langfuse 异常不得改变 DomainBuilder 或 Multi-Agent 返回值。
- 短生命周期任务结束前显式 `flush()`。

## 验收

1. 单元测试覆盖禁用降级、层级 observation、敏感字段脱敏和 worker 包装。
2. 后端健康检查通过。
3. 完成一个 Domain 分解 Trace。
4. 完成一个真实 DeepSeek `3 round × 4 experiments` Multi-Agent Trace。
5. Langfuse 中可见角色、generation、token/耗时、实验指标、失败事实与报告路径。
6. 产出真实截图、红框标注图与只诊断不修复的问题说明。
