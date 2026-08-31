# Nonlinear NN Agent Harness

> **数据与合规声明：本项目为基于非线性建模实验的自动寻优 Agent，所涉及数据为华为无线算法大赛数字预失真建模方向公开数据集，不含任何公司代码与数据！**

面向真实机器学习实验的 Domain-driven Agent Harness。系统允许 LLM 设计实验与生成模型候选，同时由确定性运行时负责契约校验、容器化执行、指标复核、失败恢复、人工审核和证据报告。

当前版本：`v4.12.0`。

![Domain 驱动的 Multi-Agent 工作台](docs/assets/ui/v4.9.2-domain-multiagent-ready.png)

原有完整操作动图继续保留，用于查看节点运行、事件流和结果面板的连续交互：

![Nonlinear NN Agent Operations Console 演示](docs/assets/ui/v4.8.0-operations-demo.gif)

## 系统定位

[![系统概览](docs/assets/architecture/nonlinear-agent-executive.svg)](docs/assets/architecture/nonlinear-agent-executive.svg)

[编辑概览图](docs/assets/architecture/nonlinear-agent-executive.drawio) · [编辑端到端工程图](docs/assets/architecture/nonlinear-agent-system.drawio) · [编辑异步时序图](docs/assets/architecture/nonlinear-agent-async-sequence.drawio)

系统把机器学习实验拆成四个边界清晰的平面：

1. **Domain onboarding**：从用户 Baseline 静态提取配置字段、工具和产物契约，经人工确认后生成内容寻址的 Domain 包。
2. **Agent orchestration**：LangGraph Supervisor 编排 Plan、Coding、Execution、Writing，并在失败后把验证事实送回下一轮规划。
3. **Runtime governance**：PlanGate、ToolRegistry、CandidateRegistry、容器沙箱、预算、超时与强制取消共同约束执行。
4. **Evidence delivery**：Evaluator 以固定口径复核指标和 artifact；WritingAgent 只能消费 EvidenceBundle；Trace、PDF、Dashboard 与 Benchmark 均可复算。

### 端到端架构

[![端到端工程架构](docs/assets/architecture/nonlinear-agent-system.svg)](docs/assets/architecture/nonlinear-agent-system.svg)

### 异步运行时序

[![异步运行时序](docs/assets/architecture/nonlinear-agent-async-sequence.svg)](docs/assets/architecture/nonlinear-agent-async-sequence.svg)

## 核心能力

| 能力 | 工程实现 | 真实性边界 |
| --- | --- | --- |
| Domain Builder | AST 静态分析 `argparse`、源码哈希和输出写入点；一键分解后人工确认目标、指标、方向、可调字段与产物 | 分解不执行代码；启用时可显式运行可信本地验证 |
| DomainRegistry | fail-closed 解析内置域与已确认的生成域，统一主指标、优化方向、capability 与 freedom level | 未注册 Domain 不回退到 nonlinear 默认实现 |
| Multi-Agent | PlanAgent → PlanGate → CodingAgent → ExecutionAgent → WritingAgent；失败分支有界回到 Plan | LLM 负责研究决策，训练/评测/产物口径由运行时约束 |
| 双轨候选 | 开放模型插件 + 注册模型锚点；受控搜索可锁定模型族和参数字段 | 固定锚点提供性能下界，不冒充 LLM 从零设计结果 |
| Knowledge / Memory | 白名单知识检索、typed episodic memory、历史最优和失败事实带 provenance 注入 | 未进入 citation allowlist 的引用由 PlanGate 拒绝 |
| Durable HITL | SQLite approval、LangGraph checkpoint、稳定 `session_id/thread_id`、恢复与唯一终态 | 审核 payload 脱敏、限长，审批状态原子转换 |
| Execution Sandbox | Docker 禁网、只读 root、非 root、cap-drop、CPU/内存/PID/tmpfs/timeout 限制 | `trusted_local` 仅用于可信代码，明确不是安全边界 |
| 可观测性 | 本地 JSONL Trace + REST/SSE + 可选 Langfuse；Agent/LLM/Guardrail/Candidate/Execution Stage 分层，运行级 token/cost 与 Trace Score | Langfuse 导出失败不改变业务语义；凭据递归脱敏，原始数据集不上传 |
| Domain-aware Report | 动态 metric/direction/unit 选优、搜索与终评分离、三类通用科研图、Domain 图片扩展与 EvidenceBundle 写作 | 程序计算最优和差值；WritingAgent 只解释带引用的事实 |
| 可复现评测 | Agent behavior、搜索策略、运行时压力三层协议；bootstrap 95% CI 与 paired delta | Scripted、真实 LLM、模型训练指标分开报告 |

## 快速开始

环境要求：Python 3.9+；Docker 仅在使用容器沙箱时必需。

```powershell
pip install -r requirements.txt

# 离线 Agent Loop，不消耗 API
python agent.py run --provider fake --max-rounds 2 --max-experiments 1

# Web Operations Console
python agent.py serve --host 127.0.0.1 --port 8000

# 完整离线测试
python scripts/run_tests.py full
```

打开 `http://127.0.0.1:8000/?view=domainbuilder` 可进入 Domain Builder。[完整前端操作指导书](docs/guides/domain-builder-multi-agent.md)覆盖从 Baseline 分解到真实 Multi-Agent 结果的点击路径。真实模型调用从 `.env.local` 或环境变量读取 `DEEPSEEK_API_KEY`；密钥不得写入命令、配置、trace 或 Git。

### Langfuse 全链路观测

Langfuse 是可选的远程分析面，本地 JSONL trace、LangGraph checkpoint 和实验 artifact 仍是可复现与审计的事实源。在本地 `.env.local` 中配置：

```dotenv
NNAGENT_LANGFUSE_ENABLED=1
LANGFUSE_SECRET_KEY=<local-secret>
LANGFUSE_PUBLIC_KEY=<project-public-key>
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

Domain Builder 用稳定 operation ID 关联静态分析、包持久化和 baseline 验证；Multi-Agent 按同一 Session 串联 Plan、Coding、Execution、Writing 及其 LLM generation。PlanGate、候选预检、评测、产物验证和失败阶段可单独下钻；根 Trace 汇总每轮 token/cost，并用五项 Score 区分流程完成、契约有效与目标命中。适配层递归脱敏凭据字段，不发送原始训练数据；上传内容包含 prompt、模型输出、候选配置/代码、实验指标、错误和 artifact 路径。

![Langfuse Trace 总览](docs/assets/observability/v2/annotated/02-trace-overview.png)

![候选与执行阶段失败定位](docs/assets/observability/v2/annotated/04-execution-candidate.png)

![Trace Scores](docs/assets/observability/v2/annotated/06-scores-and-summary.png)

[真实运行、截图解读与问题定位手册](docs/observability/langfuse-runbook-2026-08-31.md)

## Baseline 自动接入

Domain Builder 需要的核心输入是：**一个可独立复现、非交互运行，并把主指标写入 JSON 的 Baseline 工程目录**。它不要求用户先理解 `DomainPlugin`、ToolRegistry 或报告协议，也不把任意 notebook、交互式脚本或单独的模型类伪装成可运行 Domain。

最小输入由四项组成：

- **Baseline 目录**：入口脚本、配置及运行所需的本地文件；路径必须位于允许的 workspace 内。
- **可复现运行命令**：能够从该目录非交互执行，例如 `python train.py --width 8 --metrics-out outputs/metrics.json`。
- **主指标名称**：必须与指标 JSON 中的数值字段一致，例如 `nmse_db`、`accuracy` 或 `latency_ms`。
- **优化方向**：`minimize` 或 `maximize`。

推荐 Baseline 通过 `argparse` 暴露可调参数，并把指标和展示产物写入稳定的相对路径。目标值可选；`<relative.py>:<symbol>` 形式的模型入口也可选，仅在该 Domain 允许 CodingAgent 生成 model plugin 时使用。最小工程可以是：

```text
my-baseline/
├── train.py                 # 参数入口与训练/评测流程
├── config.yaml              # 可选，默认配置
└── outputs/
    └── metrics.json         # 运行后生成，包含数值主指标
```

```json
{
  "nmse_db": -40.3,
  "parameter_count": 3890
}
```

### 从分解到运行

1. **准备 Baseline**：先在本地确认运行命令可重复执行，并会生成包含主指标的 JSON；输出路径不得逃逸 Baseline 目录。
2. **一键分解**：Domain Builder 校验路径和命令，静态分析入口脚本中的 `argparse`、显式写文件调用及源码哈希；此阶段不 import、不执行用户代码。
3. **可视化确认**：用户检查系统推断的实验目标、metric、direction、target、可调字段、工具、必需 artifacts 和 warnings，必要时直接修正。
4. **可选验证**：仅对已信任的本地代码执行 trusted-local verify，确认命令、数值主指标和必需产物确实存在；不可信代码应进入容器沙箱。
5. **内容寻址注册**：确认后生成不可变 Domain 包及 SHA-256 revision，由 `DomainRegistry` 以 fail-closed 方式注册为 `GeneratedBaselineDomain`。
6. **选择并运行**：新 Domain 立即出现在 Multi-Agent Domain 下拉框中；PlanAgent 消费它自己的 `DomainContract`，ExecutionAgent 通过注册的 baseline 工具执行，不再写死 NMSE 或 nonlinear 域。
7. **证据收口**：Evaluator 按当前 Domain 的 metric、direction、target 和 artifact contract 复核；WritingAgent 基于 EvidenceBundle 生成通用科研图、Domain 专属图片及 HTML/PDF。

Web UI 将上述流程收敛为两个用户动作：

1. **一键分解 Baseline**：静态分析并展示待确认契约；字段错误直接标注到输入框。
2. **确认、验证并启用**：按开关执行可信本地验证，生成内容寻址包并立即注册到 Multi-Agent Domain 下拉框。

底层 API 仍可独立调用：

```http
POST /domains/drafts
POST /domains/drafts/confirm
POST /domains/drafts/verify
```

`/domains/drafts` 只做静态分析；`/confirm` 在 `generated-domains/<domain>/<content-hash>/` 生成：

```text
domain.json
baseline_manifest.json
config_schema.json
tool_contract.json
artifact_contract.json
README.md
```

`/verify` 是显式的 trusted-local 执行步骤，返回 backend、`security_boundary=false`、耗时、metrics、artifact、stdout 与 stderr。确认后的包由 `GeneratedBaselineDomain` 适配成标准 `DomainPlugin`：PlanAgent 只能在审核过的设计空间中选择配置，ExecutionAgent 通过注册的 `run_baseline` 工具执行，结果按该域自己的 metric、direction 和 target 判断。可复现案例位于 [`examples/domain_onboarding/`](examples/domain_onboarding/README.md)：

```powershell
python examples/domain_onboarding/run_demo.py
```

## 五种 Web 工作流

| 模式 | 流程 | 适用场景 |
| --- | --- | --- |
| Multi-Agent | Idea/Plan → Gate → Coding → Execution → Writing | 探索新模型结构并形成完整实验报告 |
| 受控搜索 | Plan → Whitelist Guard → Train → Reflection | 在成熟模型族内锁定或开放指定参数 |
| Agent Planner | Planner → Tool Call → Runtime → Observation → Reflection | 展示单 Agent 工具循环与事实回传 |
| Fixed Workflow | Config → Train → Verify → Report | 确定性基线与 Harness 回归 |
| Domain Builder | Baseline → 一键分解 → 人工确认 → 验证并启用 | 把新 Baseline 转成 Multi-Agent 可直接选择的 Domain |

节点图的控制流、产物流和反馈流使用不同端口。运行节点显示流动描边，当前连线显示方向动画；切换模式后节点、连线、耗时和 artifact 状态不会丢失。

## Multi-Agent 如何工作

1. **PlanAgent** 消费目标、DomainContract、知识、typed memory、历史候选和失败事实，输出带证据引用的实验假设与计划。
2. **PlanGate** 确定性检查 schema、引用、预算、Domain capability 和设计空间；失败事实进入有界重规划。
3. **CodingAgent** 在模型插件域只生成 candidate package、manifest 与必要元数据；受控生成域不写代码，只投影经审核的 config。
4. **ExecutionAgent** 通过 ToolRegistry 校验 entrypoint、路径、AST、smoke、预算、必需 artifact 和 Domain 指标，再由对应执行后端运行。
5. **Reflection** 只提取已验证事实，不用硬编码策略替 LLM 决策。
6. **WritingAgent** 消费 EvidenceBundle、完整 round 历程、成本与最终复评结果，输出带引用的中文分析；不存在的引用或数字会被 fidelity gate 拒绝。`DomainReportAnalyzer` 确定性选择搜索最优、计算目标差距并区分独立终评，LLM 不负责数值排序。

失败不会等整轮结束才处理：PlanGate/Coding/Execution 的结构化错误在当前边界进入 checkpoint，并在重试预算内回到对应规划链路。异步细节见上方时序图。

### Domain-aware 实验报告

内置域与用户生成域都经过 WritingAgent。报告不再假定指标一定是 NMSE：`metric`、`direction`、`unit` 和 `target` 来自当前 `DomainContract`，`minimize` 与 `maximize` 使用同一确定性分析器。

即使 Baseline 只输出 JSON 和文本，报告仍自动生成候选性能对比、best-so-far 和各轮最优三张科研图；如果 Domain 额外产生 PSD、混淆矩阵或预测曲线等图片，则作为领域产物追加。HTML/PDF 明确分离搜索最优与最终评测，并保留原始 JSON、图表、失败事实、成本和复现命令。

## 量化证据

项目使用仓库内固定协议衡量工程改动，而不是宣称通用 Agent 排名。

### Agent 行为

18 个语义独立任务覆盖 ToolSpec、故障恢复、因果引用、工具顺序、预算停止、历史证据、Reflection Facts 和上下文压缩。

| 协议 | 任务 / 尝试 | pass@1 | pass@3 |
| --- | ---: | ---: | ---: |
| Scripted contract regression | 18 / 54 | 100.0% | 100.0% |
| DeepSeek 改进前 | 18 / 18 | 77.8% | - |
| DeepSeek 改进后 | 18 / 54 | **94.4%** | **100.0%** |

![Agent 行为通过率](docs/assets/evidence/v1/agent-pass-rate.png)

### 工程改动前后

在固定 10-case DeepSeek 协议中，修复 Domain 上下文注入、结构化输出契约和训练超时传递后：目标命中率 `50% → 90%`，Planner 合法率 `15.0% → 92.6%`，最佳验证 NMSE `-37.42 dB → -42.43 dB`。

![工程改动前后](docs/assets/evidence/v1/engineering-improvement.png)

### 搜索与运行时

`synthetic-hard` 固定预算消融中，History + Facts + Priors 的 target hit 为 `53.3%`，Direct 为 `33.3%`；当前结论是先验主要提高命中频率，尚不单独宣称最终最优值显著提升。

SQLite 控制面在 `concurrency=8`、300 请求、15% 故障注入下得到：重复执行率 `0%`、事件丢失率 `0%`、唯一终态一致率 `100%`、45 个注入故障恢复率 `100%`。

[Evidence 原始汇总](docs/assets/evidence/v1/evidence-summary.json) · [Evidence 报告](docs/assets/evidence/v1/evidence-report.md)

## 安全与恢复边界

- Preview/confirm 不执行 Baseline；trusted-local verify 需要用户信任输入代码。
- `research_sandbox` 不允许静默降级到本地执行。
- `ProcessRegistry` 只取消 run ID 拥有的进程树或容器，不扫描主机上的其他 Python 进程。
- Approval 持久化到 SQLite；payload 有字段白名单、secret 脱敏和 16 KiB 上限。
- Checkpoint 记录 run、round、budget、owner 与已完成节点；恢复时避免重复执行 Coding、Execution 和 Writing。
- 每次运行生成脱敏的 `reproducibility.json`，记录 commit、平台、DomainContract、seed、预算、结果、延迟和成本字段。

## Benchmark

| 层级 | 回答的问题 | 主要指标 |
| --- | --- | --- |
| Agent behavior | 是否正确计划、调用工具、消费失败事实并停止 | pass@k、planner success、invalid action rate |
| Search comparison | 同 Domain、seed、预算下搜索是否更有效 | best metric、target hit、95% CI、paired delta |
| Runtime stress | 并发与故障下是否保持一致性 | duplicate execution、event loss、terminal consistency、recovery rate |

```powershell
python agent.py agent-benchmark --provider scripted --attempts 1 --output-dir benchmarks/agent-tasks-v1
python agent.py compare-search --protocol benchmarks/protocol/nonlinear-search-v1.json --output-dir benchmarks/nonlinear-search-v1
python agent.py stress-runtime --concurrency 8 --requests 100 --failure-rate 0.1 --output-dir benchmarks/runtime-v2
```

默认 GitHub Actions 只运行离线测试和 Docker sandbox smoke；`real-llm-eval.yml` 需要人工确认费用并配置 Secret 才会调用 DeepSeek。

## 代码导航

| 路径 | 职责 |
| --- | --- |
| `domains/contracts.py` / `registry.py` / `builder.py` | DomainContract、fail-closed registry 与 Baseline 自动拆解 |
| `supervisor.py` / `supervisor_graph.py` | LangGraph 状态、循环、checkpoint、HITL 与终态 |
| `plan_gate.py` | 计划 schema、引用、capability、预算和设计空间检查 |
| `coding_agent.py` / `model_plugins/` | candidate package、manifest、插件契约与 CandidateRegistry |
| `execution_agent.py` / `execution_backends.py` | Tool Call、容器沙箱、进程所有权、训练与 artifact 复核 |
| `reflection.py` / `planner_context.py` | 事实提取、历史候选、知识和 typed memory 注入 |
| `writing_agent.py` / `reporting/` | EvidenceBundle、fidelity gate、HTML/PDF 与科研图 |
| `control_plane.py` / `server.py` / `web/` | SQLite 控制面、FastAPI、SSE 与 Operations Console |
| `evaluation_statistics.py` | bootstrap 95% CI、paired delta 与策略汇总 |

## 文档

- [新人上手指南](docs/onboarding/newcomer-guide.md)
- [最新学习文档](docs/learning/experiment-agent-harness-v1.6.2.md)
- [Domain Builder 示例](examples/domain_onboarding/README.md)
- [Evidence Benchmark](docs/assets/evidence/v1/evidence-report.md)
- [Domain Builder UI 设计](docs/superpowers/specs/2026-08-29-domain-builder-ui-design.md)

架构图通过 `python scripts/render_architecture_diagrams.py` 同步生成 `.drawio`、`.svg` 和 `.png`；`.drawio` 可在 [diagrams.net](https://app.diagrams.net/) 直接编辑。
