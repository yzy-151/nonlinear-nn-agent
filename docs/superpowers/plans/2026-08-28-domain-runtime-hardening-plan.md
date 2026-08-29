# 面向领域的运行时加固实施计划

> 本计划用于按任务逐步实现 NNAgent 的运行时加固。每项任务都采用 checkbox 记录进度；代码标识、文件路径和命令保持英文，说明文字使用中文。

**目标：**交付一个由 DomainContract 驱动的 Multi-Agent Runtime，提供低门槛领域接入、可执行的 Docker 隔离、持久化 HITL/checkpoint、任务级进程取消，以及可复现的 CI benchmark 证据。

**总体架构：**以类型化的 `DomainContract` 和 fail-closed 的 `DomainRegistry` 统一管理指标、artifact、能力和 prompt 语义；以 backend port 隔离 local 与 Docker 执行；将 `ProcessRegistry`、approval store 和 checkpointer 注入 server 与 graph builder。

**技术栈：**Python 3.9+、LangGraph、FastAPI、SQLite、Docker CLI、unittest、GitHub Actions。

## 任务 1：DomainContract 与 DomainRegistry

**涉及文件：**

- 新建：`src/nonlinear_agent/domains/contracts.py`
- 新建：`src/nonlinear_agent/domains/registry.py`
- 修改：`src/nonlinear_agent/domains/base.py`
- 修改：`src/nonlinear_agent/domains/__init__.py`
- 测试：`tests/test_domain_registry.py`

**执行步骤：**

- [x] 先编写失败测试，覆盖 canonical ID、alias、重复注册、能力校验和未知领域错误。
- [x] 实现不可变的 objective、artifact、observation、capability 和 domain contract 类型。
- [x] 实现没有隐式 fallback 的 `DomainRegistry.resolve()`。
- [x] 注册四个内置领域，并执行 registry 测试。
- [x] 提交 DomainContract 增量。

**验收重点：**未知领域必须 fail closed；重复 ID、非法 alias 和不一致能力声明必须得到稳定的结构化错误。

## 任务 2：最小化 Domain Builder 接入

**涉及文件：**

- 新建：`src/nonlinear_agent/domains/builder.py`
- 修改：`src/nonlinear_agent/server.py`
- 测试：`tests/test_domain_builder.py`

**执行步骤：**

- [x] 编写测试：用户仅提供 baseline command 和 objective 时，能够生成 draft contract。
- [x] 实现对声明的 config、output file 和可选 model entrypoint 的保守检查，不修改 baseline。
- [x] 暴露 preview 和 confirm endpoint；确认操作只能写入专用 generated-domain 目录。
- [x] 拒绝缺少 metric direction 的请求，以及不安全的 command 或越界路径。
- [x] 执行测试并提交 onboarding 增量。

**验收重点：**用户最少提供 baseline、运行命令和主指标信息即可得到可审查草稿；系统不得覆盖或改写原始工程。

## 任务 3：领域驱动的 Multi-Agent

**涉及文件：**

- 修改：`src/nonlinear_agent/multi_agent_runtime.py`
- 修改：`src/nonlinear_agent/supervisor_graph.py`
- 修改：`src/nonlinear_agent/server.py`
- 修改：`src/nonlinear_agent/reporting/tool.py`
- 测试：`tests/test_multi_agent_domains.py`

**执行步骤：**

- [x] 编写契约测试：用 nonlinear 和 synthetic 两个领域调用相同的图结构。
- [x] 将 NMSE、PSD 等硬编码替换为 resolved contract 中的 objective 和 artifact metadata。
- [x] 从领域契约推导 planner namespace、priors、可写能力、指标比较和报告标签。
- [x] 对 controlled-only 领域的开放 Coding 请求返回结构化 unsupported-capability 错误。
- [x] 执行 Multi-Agent 和已有领域测试，并提交改动。

**验收重点：**通用 Multi-Agent 流程不能依赖某个指标名称或领域路径；不同领域的知识库、priors 和报告字段必须隔离。

## 任务 4：Execution backend 与 Docker policy

**涉及文件：**

- 新建：`src/nonlinear_agent/execution_backends.py`
- 新建：`docker/sandbox/Dockerfile`
- 修改：`src/nonlinear_agent/model_plugins/execution.py`
- 修改：`src/nonlinear_agent/server.py`
- 测试：`tests/test_execution_backends.py`
- 测试：`tests/test_docker_sandbox.py`

**执行步骤：**

- [x] 编写 backend 契约测试，覆盖 command、environment、mount、timeout 和 result capture。
- [x] 实现 `LocalProcessBackend`，并在结果中标记它只适合 trusted execution。
- [x] 实现 Docker CLI 参数：关闭网络、只读 root、非 root 用户、删除 capabilities、CPU/memory/PID 限制、独立可写 run output。
- [x] `research_sandbox` 必须要求 Docker，禁止静默降级。
- [x] 增加 Docker 可用时运行的 integration tests；Docker 不可用时必须明确 skip 原因，并提交改动。

**验收重点：**每次执行都能报告 backend 和实际 policy；候选代码不能通过默认 local 路径绕过 `research_sandbox` 的 Docker 要求。

## 任务 5：进程所有权与强制取消

**涉及文件：**

- 新建：`src/nonlinear_agent/process_registry.py`
- 修改：`src/nonlinear_agent/execution_backends.py`
- 修改：`src/nonlinear_agent/server.py`
- 测试：`tests/test_process_registry.py`

**执行步骤：**

- [x] 编写测试，证明取消一个 run 时只影响该 run 注册的 process。
- [x] 实现线程安全的 owner registration、lookup、terminate、escalation 和 finally cleanup。
- [x] 将 session cancellation 连接到 local process tree 或 Docker container termination。
- [x] 发出带 ownership evidence 的 cancellation intent 和 completion event。
- [x] 执行 cancellation/server 测试并提交改动。

**验收重点：**取消不能依赖扫描主机进程；grace period 后必须能升级到 hard kill；任务结束、失败和取消都不能遗留 owner 记录。

## 任务 6：持久化 approval 与 LangGraph checkpoint

**涉及文件：**

- 修改：`src/nonlinear_agent/control_plane.py`
- 修改：`src/nonlinear_agent/approval.py`
- 修改：`src/nonlinear_agent/supervisor_graph.py`
- 修改：`src/nonlinear_agent/server.py`
- 测试：`tests/test_persistent_approval.py`
- 测试：`tests/test_graph_checkpoint.py`

**执行步骤：**

- [x] 编写应用重启测试，验证 pending approval 和 graph state 不丢失。
- [x] 在 SQLite control plane 中增加 approval 表和原子状态转换。
- [x] 让 `ApprovalController` 使用持久化 store，同时保留 in-memory test port。
- [x] 通过注入 checkpointer 编译 graph，并使用稳定的 thread ID 调用。
- [x] 验证 approved 或 rejected checkpoint 可以恢复，且不会重复已完成的 execution；提交改动。

**验收重点：**重启之后能找回待审核任务；审批状态只能按合法顺序变化；恢复执行不会重复训练、写报告或消费同一个 approval。

## 任务 7：GitHub Actions 与可复现 benchmark manifest

**涉及文件：**

- 新建：`.github/workflows/offline-ci.yml`
- 新建：`.github/workflows/real-llm-eval.yml`
- 新建：`constraints/ci.txt`
- 新建：`src/nonlinear_agent/reproducibility.py`
- 修改：`agent.py`
- 测试：`tests/test_reproducibility_manifest.py`

**执行步骤：**

- [x] 编写测试，验证 manifest 字段稳定且不会泄露 secret。
- [x] 记录 commit、Python/platform 版本、contract version、seed、budget、outcome、latency 和 cost。
- [x] 增加 Python matrix offline tests 和 deterministic benchmark smoke job。
- [x] 增加可选 Docker sandbox job，以及使用 repository secrets 的手工 real-LLM workflow。
- [x] 检查 workflow syntax，运行本地 benchmark，并提交改动。

**验收重点：**干净环境可以复现离线 benchmark；真实 API 测试默认不自动产生费用；manifest 足以说明代码版本、环境、领域契约和实验预算。

## 任务 8：文档与最终验证

**涉及文件：**

- 修改：`README.md`
- 修改：现有主入口 `README.md`（仓库无独立 newcomer-guide，避免重复建文档）
- 修改：`docs/learning/experiment-agent-harness-v1.6.2.md`

**执行步骤：**

- [x] 记录三个领域自由度等级和最小 onboarding 流程。
- [x] 明确 trusted local execution 与 Docker sandbox 的保证边界。
- [x] 说明 checkpoint/HITL 恢复方式和准确的 CI 命令。
- [x] 执行完整 offline suite、JavaScript syntax checks、deterministic benchmark，以及环境可用时的 Docker policy tests。
- [x] 记录准确的通过、跳过和失败数量，并提交最终文档。

**最终验收重点：**文档中的命令、文件路径、能力边界和测试结果必须与仓库实际状态一致；不能把未执行的 Docker 或 real-LLM 检查写成已通过。

## v4.9.0 实施记录

- 最终完整离线回归为 `594 tests, OK, skipped=1`：593 项通过，唯一跳过项是本机无 Docker 时的真实容器 integration。
- JavaScript `app.js` 与 `event_view_model.js` 通过 `node --check`。
- 50-case fake-provider benchmark 完成：target hit `0.38`、Planner success `0.7802`、causal correction success `0.75`、runtime failure `0.0659`、API cost `0`。
- workflow YAML 本地解析通过；真实 API workflow 未触发。
- 本机 Docker 不可用，integration test 明确 skip；GitHub Docker job 在镜像构建后以 opt-in 环境变量执行真实容器测试。
- Baseline onboarding 增加 AST 静态拆解与显式验证案例：从 `argparse`、路径别名和写出点生成五类结构文件；案例实际得到 `nmse_db=-41.6 dB`，并验证 `metrics.json/report.md` 均存在。
- 静态 preview/confirm 仍不执行 baseline；只有显式 `verify_domain_baseline()` 使用 `trusted_local`，结果明确标记 `security_boundary=false`。
