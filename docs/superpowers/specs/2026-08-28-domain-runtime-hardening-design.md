# 面向领域的运行时加固设计

## 目标

将 NNAgent 从“可信本地环境中的实验 Harness”建设为具备以下能力的领域驱动运行时：

- 让新领域可以通过低门槛的 Domain Builder 接入；
- 让执行隔离具备可执行、可审计的边界；
- 让 LangGraph 状态和 HITL 决策可以持久化、恢复；
- 让每个运行任务拥有自己的进程，并支持精确取消；
- 让 CI 和 benchmark 结果可复现、可比较、可追溯。

本设计面向的是本地或单机部署的可靠运行时。它不承诺分布式高可用，也不把本地测试结果外推为生产 SLA。

## 范围与交付顺序

工作拆分为四个可以独立测试的增量：

1. DomainContract、DomainRegistry、Domain Builder 与领域驱动的 Multi-Agent Runtime。
2. Execution Sandbox 与由 session 管理的进程生命周期。
3. 可持久化的 LangGraph checkpoint 与 HITL 决策。
4. GitHub Actions、锁定的运行环境与可复现 benchmark 证据。

第一阶段继续支持 nonlinear modeling 作为开放代码领域，synthetic regression 作为第二个契约测试领域。PIM cancellation 和 register configuration 在具备 generated-plugin scaffold 以前，可以只声明 `controlled-search-only` 能力。

## 领域接入与低门槛流程

普通用户只需要提供：

- 一个 baseline project 或一条可以运行的命令；
- 主指标名称、优化方向以及可选的目标值；
- 如果希望开放模型生成，再提供可选的 model entrypoint。

Domain Builder 负责检查 baseline 的运行结果，生成一个待确认的领域包草稿。用户只确认推断出的路径、指标和权限，不需要手工编写一组 adapter、contract 和测试文件。确认后，生成文件只能写入专用的 generated-domain 目录，不能修改原始 baseline。

每个已注册领域都必须暴露 `DomainContract`，其中包括：

- 身份和展示信息；
- 目标指标及比较语义；
- 必需的 artifact 和 observation；
- 时间、参数量等执行预算；
- 能力等级；
- 可信 evaluator 的边界。

未知的 domain ID 必须 fail closed，返回结构化错误，绝不能静默回退到 nonlinear modeling。

## CodingAgent 的自由度等级

通过能力等级控制开放程度，而不是让每个领域重新定义一套 Agent：

- `controlled`：只能修改声明过的配置字段；
- `model_plugin`：可以实现候选模型，但 dataset split、训练、指标计算和可视化仍由 trusted scaffold 控制；
- `research_sandbox`：允许更大范围的代码变更，但只能通过 Docker backend 执行。

baseline 是可执行示例和 fallback，不是安全边界，也不是评价契约。最终指标必须由领域提供的可信 evaluator 重新计算。

## Multi-Agent 数据流

`MultiAgentRunSpec` 携带以下信息：

- `domain_id`；
- 实验目标；
- token、时间和实验次数预算；
- 选定的自由度等级；
- 可选的目标指标覆盖值。

`MultiAgentRuntime` 接收已解析的 `DomainPlugin`，并从领域契约推导：

- Planner prompt 和知识库 namespace；
- 历史 priors；
- 候选模型约束和可写扩展点；
- 指标比较逻辑；
- 必需 artifact；
- 报告中的指标名称和标签。

PlanAgent 获得领域契约和能力声明。CodingAgent 只获得当前自由度等级允许的扩展点。ExecutionAgent 使用可信 runner 和 evaluator。WritingAgent 接收标准化的 observations 和 artifacts，因此不再把 `NMSE` 或 `PSD` 写死在通用流程中。

## Domain-driven Multi-Agent 的边界

不是每个领域都必须支持开放式 CodingAgent。领域需要声明能力，例如：

```yaml
capabilities:
  supports_generated_plugins: true
  supports_registered_search: true
  scaffold_kind: model_plugin
```

当用户选择了领域不支持的能力时，系统返回明确的 unsupported-capability 错误，并说明可用模式，而不是执行一个隐式降级的流程。

## Execution Sandbox

执行层通过 backend port 抽象出两种实现：

- `LocalProcessBackend`：保留当前行为，供 trusted offline tests 使用，并明确报告它不是安全沙箱；
- `DockerExecutionBackend`：使用 Docker 执行候选代码，关闭网络、使用只读 root filesystem、非 root 用户、删除 Linux capabilities，并设置 process/PID、memory、CPU 和 wall-clock 限制；每次运行只挂载自己的可写 output 目录。

每次结果都必须记录实际使用的 backend 和生效的 policy。`research_sandbox` 模式要求 Docker 可用，不能静默降级到 local backend。

## 进程所有权与强制取消

`ProcessRegistry` 以 run/session ID 为键，记录拥有的 process handle 或 container ID。等待执行前完成注册，在 `finally` 中清理。

取消流程必须：

1. 记录取消意图；
2. 只终止该 run 所拥有的进程树或 container；
3. 等待 grace period；
4. 超时后执行 hard kill；
5. 写入带所有权证据的取消完成事件。

禁止通过扫描主机进程的方式终止任务，避免影响其他运行。

## 持久化状态与 HITL

LangGraph 编译过程接收注入的 checkpointer。local profile 使用 SQLite，production profile 可以提供 Postgres。每次调用使用由 run ID 稳定生成的 thread ID。

Approval request 和 decision 写入 control plane，并拥有以下状态：

- `pending`；
- `approved`；
- `rejected`；
- `expired`；
- `consumed`。

应用重启后仍能列出 pending review，并从 checkpoint 恢复图执行。审批 payload 必须有大小限制并完成 secret filtering。

## CI 与可复现性

CI 分离以下检查：

- 快速 offline tests；
- sandbox policy tests；
- deterministic benchmark smoke tests；
- 可手工触发的 real-LLM evaluation。

依赖从锁定的 constraints file 安装。benchmark manifest 至少记录：

- commit SHA；
- Python 和平台版本；
- environment fingerprint；
- domain contract version；
- seed；
- 预算；
- 成功、失败和结果数量；
- latency；
- cost。

## 验收标准

- 注册未知领域时返回结构化错误，不发生隐式 fallback。
- 同一个 Multi-Agent 图契约可以运行 nonlinear modeling 和 synthetic regression，通用流程中不存在按指标名称编写的条件分支。
- 最小 onboarding 请求能够生成一个可审查的领域包草稿，且不修改原始 baseline。
- `research_sandbox` 在 Docker backend 不可用时拒绝执行。
- Sandbox policy 能验证 network、CPU、memory、PID、filesystem 和 timeout 限制。
- 取消任务时只终止该任务拥有的 process 或 container，并清理 owner registry 记录。
- pending approval 在应用重启后仍然存在，并能恢复对应 checkpoint 的运行。
- CI 能创建干净环境，执行 offline tests 和 deterministic benchmark smoke tests，并提供一条文档化命令。
- 报告明确写出 execution backend、contract version、metric provenance 和 reproducibility manifest。

## 非目标

- 第一阶段不支持任意训练框架的自动适配。
- 不把 AST 检查当作安全边界。
- 不强迫所有已有领域支持开放式代码生成。
- 不依据 local SQLite 测试宣称分布式高可用或生产 SLA。
