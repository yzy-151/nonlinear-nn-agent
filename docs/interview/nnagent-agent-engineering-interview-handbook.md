# NNAgent Agent 开发岗位面试手册

> 面向 Agent Harness / Runtime / Multi-Agent 工程岗位  
> 项目版本：v4.10.0  
> 内容原则：只讲当前仓库可以证明的能力；实验数字注明协议；设计设想与已实现能力严格分开。

---

## 使用说明

### 5 分钟速览

依次阅读：项目名片 → 1 分钟介绍 → 中文简历 Bullet → 主 STAR → Q01、Q04、Q08、Q15、Q24、Q31、Q38。

### 30 分钟面试前复习

重点掌握五条主线：

1. 为什么这是 Agent Harness，而不只是固定工作流。
2. PlanAgent、CodingAgent、ExecutionAgent、WritingAgent 如何分工。
3. 为什么把 train/eval/指标/绘图收回确定性运行时。
4. Reflection、History、Typed Memory、Knowledge 分别解决什么问题。
5. 如何证明系统更可靠，而不是只展示一次跑通截图。

### 深挖准备

能沿着一条失败链路讲清：输入契约 → Planner 输出 → PlanGate → candidate package → ToolRegistry → Execution backend → metrics/artifacts → Reflection facts → 下一轮 Plan → final evaluation → EvidenceBundle。

---

## 第一章 项目名片

### 1.1 一句话定位

NNAgent 是一个面向机器学习实验的 **Domain-driven Agent Harness**：LLM 负责提出假设、规划实验和生成受限模型候选，确定性运行时负责契约校验、工具调用、隔离执行、指标复核、失败恢复、人工审核和证据报告。

### 1.2 它解决什么问题

普通 LLM 工作流可以生成一段配置或调用训练脚本，但真实实验存在四类工程风险：

- **输出不稳定**：Planner 字段缺失、CodingAgent 代码语法错误、入口和文件名漂移。
- **执行不可信**：代码可能越权、超预算、超时，报告指标可能和落盘文件不一致。
- **失败不可恢复**：一次 tool call 失败后状态丢失，重试重复执行，人工审核无法跨进程恢复。
- **结果不可比较**：不同候选改变 train/eval、指标和绘图口径，最优结果不再公平。

项目的核心不是追求“让 LLM 什么都写”，而是定义一条清晰边界：**LLM 决定研究方向，runtime 决定什么可以执行、如何评测以及什么可以写进结论。**

### 1.3 核心技术栈

| 领域 | 采用技术 | 解决的问题 |
| --- | --- | --- |
| Agent 编排 | LangGraph、显式状态机、条件边 | 多 Agent 循环、失败回流、唯一终态 |
| 模型调用 | DeepSeek API、结构化 JSON、ModelRouter | 不同 role 路由、token/cost 统计、输出约束 |
| 工具系统 | ToolRegistry、JSON Schema、typed ToolResult | 工具发现、参数校验、超时、重试、错误分类 |
| 代码生成 | candidate package、manifest、临时 worktree、AST gate | 将自由代码收敛成可验证模型插件 |
| 执行治理 | ExecutionAgent、Docker sandbox、ProcessRegistry | 预算、路径、资源限制、超时和强制取消 |
| 上下文 | Knowledge retrieval、Typed Memory、HistoryCompressor | 先验注入、历史最优、失败事实、token 控制 |
| 人工审核 | 持久 ApprovalStore、HITL | 审批可恢复、输入输出脱敏、拒绝理由回传 |
| 证据 | EvaluationProtocol、EvidenceBundle、fidelity gate | 搜索/终评分离、指标复核、报告引用约束 |
| 可复现性 | manifest、trace、artifact、benchmark | 复算、回归、对比和简历量化 |

### 1.4 系统定位图

![NNAgent 系统定位](../assets/architecture/nonlinear-agent-executive.png)

图中四个阶段分别是 Baseline 输入契约、Domain 接入、Agent 实验闭环和证据交付。治理与恢复是贯穿链路的横切能力，不由 LLM 自行决定。

### 1.5 个人职责建议

面试时可以将个人职责概括为：

> 我主要负责 Agent Harness 的执行链路设计，重点是 CodingAgent 与 ExecutionAgent 的职责边界、候选代码契约和多级审查；随后扩展到失败事实回传、上下文与先验注入、持久化运行以及 Domain 自动接入。我懂原始仿真的输入、指标和展示口径，因此重点解决的是：如何让 LLM 有模型设计自由度，但不能改变实验公平性和证据口径。

这个表述比“我负责整个 Multi-Agent 系统”更可信，也能自然引出最有深度的工程决策。

---

## 第二章 面试介绍

### 2.1 30 秒介绍

> 我做了一个面向机器学习实验的 Agent Harness。它不是让 LLM 直接写整套训练代码，而是由 PlanAgent 提出假设，CodingAgent 只生成满足 manifest 和模型接口的 candidate package，ExecutionAgent 再经过静态检查、smoke、预算和产物一致性校验后执行。失败会被提取为结构化事实回到下一轮 Planner，最终报告只能引用复核后的 EvidenceBundle。项目还支持把一个可复现 Baseline 静态拆成 DomainContract，并注册进同一套 Multi-Agent 运行时。

### 2.2 1 分钟介绍

> 这个项目源于一个真实问题：让 LLM 自动设计神经网络实验时，它不仅会提出模型结构，还可能改训练循环、指标计算和绘图方式，导致不同实验无法公平比较，生成代码也经常跑不通。我的解决思路是把系统拆成智能决策面和确定性执行面。PlanAgent 负责假设和候选计划，PlanGate 检查 schema、预算和知识引用；CodingAgent 的自由度收敛为生成模型插件和 manifest，固定的 Torch scaffold 统一训练、评测、NMSE 和 PSD；ExecutionAgent 通过 ToolRegistry、临时 worktree、AST/smoke、参数预算和 artifact 一致性检查后再运行。失败后 Reflection 只提取事实，不替 LLM 写策略，这些事实和历史最优、知识先验一起进入下一轮 Plan。最终由独立复评和 EvidenceBundle 约束 WritingAgent。已有 18-task 真实 LLM fault fixture 中，pass@1 从 77.78% 提升到 94.44%，pass@3 达到 100%，但我会明确这测的是固定故障下的 Agent 行为，不代表开放域推理能力。[证据: exp-agent-pass-rate]

### 2.3 3 分钟介绍

> 项目定位是 Domain-driven Agent Harness，目标是把 LLM 研究实验从“能运行一次”提升到“可治理、可恢复、可复现”。系统分四层。第一层是 Domain：用 DomainContract 描述主指标、方向、目标、能力、必需产物和观察量。内置 nonlinear 域外，Domain Builder 可以静态读取用户 Baseline 的 argparse 和输出写入点，人工确认后生成内容寻址的 GeneratedBaselineDomain。第二层是 Agent 编排：LangGraph 将 Plan、Gate、Coding、Execution、final evaluation、Writing 和 terminal 编成显式状态机；失败是否重规划由 retryable 和 max_replans 控制，不是无限循环。第三层是确定性运行时：ToolRegistry 提供 schema、timeout 和 retry policy；CodingAgent 生成 candidate package 后，在临时 worktree 中检查路径、AST、禁用能力、manifest、entrypoint 和 smoke；对于 Torch 候选，LLM 只实现 build_model，train/eval、指标和 PSD 由 scaffold 统一。ExecutionAgent 再检查预算、非有限指标、必需 artifacts 和结果文件一致性，并通过 trusted-local 或 Docker backend 执行。第四层是证据：搜索阶段和 final evaluation 分离，DomainReportAnalyzer 按 metric direction 计算最优与目标差距，WritingAgent 只能解释 EvidenceBundle 中存在的数字和引用。
>
> 我认为最关键的工程决策是 CodingAgent 和 ExecutionAgent 的边界。最早给 CodingAgent 过高自由度时，它有时会把训练、评测甚至图都改掉，虽然“跑出了结果”，却无法证明结果可比。我把职责收敛成 model plugin，同时保留受控搜索的注册模型路径作为性能锚点。这样开放候选用于探索，白名单模型用于稳定下界；两条路径最后进入同一 Execution 和 Evaluation 口径。这个改进在现有 18-task 真实 LLM 固定故障协议上，把 pass@1 从 77.78% 提高到 94.44%，pass@3 达到 100%。另外在 10-case 已存真实 LLM 实验里，目标命中率为 90%、Planner 合法率 92.59%、最佳验证 NMSE 为 -42.43 dB，但这个协议样本只有 10 个，所以我不会把它泛化成生产 SLA。[证据: exp-agent-pass-rate][证据: exp-real-llm-10case]

### 2.4 面试讲述顺序

1. 先讲问题：LLM 生成实验不可控、不可比。
2. 再讲核心决策：模型自由度与实验口径分离。
3. 用 CodingAgent → ExecutionAgent 链路讲实现。
4. 用 failure facts → replan 讲 Agentic loop。
5. 用 benchmark 讲结果，同时主动声明边界。
6. 面试官继续追问时，再展开 Domain、Memory、HITL、Sandbox。

---

## 第三章 简历 Bullet

### 3.1 中文简历 Bullet

- 设计并实现面向机器学习实验的 Domain-driven Agent Harness，基于 LangGraph 编排 Plan、Coding、Execution、final evaluation 与 Writing，使用显式条件边实现失败回流、有界重规划、checkpoint 恢复和唯一终态。[证据: impl-durable-runtime]
- 主导 CodingAgent/ExecutionAgent 职责拆分，将 LLM 代码自由度收敛为带 manifest/entrypoint 的 model candidate package，固定 train/eval、指标与绘图 scaffold，并以路径、AST、禁用能力、smoke、预算和 artifact 一致性多级 gate 阻断不可信候选。[证据: impl-coding-boundary][证据: impl-execution-gates]
- 构建“开放模型插件 + 注册模型白名单”的双轨候选机制，按 Domain capability/freedom level 路由，使新结构探索与稳定性能锚点共用同一执行和评测口径。[证据: impl-double-track]
- 将 Reflection 重构为确定性事实提取，结合 top-k 知识、namespaced typed memory、历史压缩和历史最优向 Planner 注入可追溯上下文；3-seed 搜索消融中，history+facts+priors 的平均目标命中率由 direct LLM 的 33.33% 提升到 53.33%，同时明确小样本限制。[证据: impl-reflection-facts][证据: impl-context-memory][证据: exp-search-priors]
- 实现 DomainContract、fail-closed DomainRegistry 与 Baseline 静态接入，将 argparse、主指标、优化方向、可调字段和 artifact 契约打包为内容寻址 GeneratedBaselineDomain，复用统一 Multi-Agent 运行时。[证据: impl-domain-contract][证据: impl-domain-onboarding][证据: impl-generated-domain]
- 建立 Agent 行为、搜索质量与运行时可靠性三层评测；18-task 真实 LLM 固定故障协议中 pass@1 由 77.78% 提升至 94.44%、pass@3 达 100%，300-request 压测中重复执行率和事件丢失率均为 0，45/45 注入失败完成恢复。[证据: exp-agent-pass-rate][证据: exp-runtime-reliability]

### 3.2 英文简历 Bullet

- Built a domain-driven Agent Harness with LangGraph-based bounded replanning, durable checkpoints, persistent HITL, run ownership, cancellation, and a single terminal state. [Evidence: impl-durable-runtime]
- Defined the CodingAgent/ExecutionAgent contract: LLMs emit manifest-backed model plugins while deterministic scaffolds own training, evaluation, metrics, and artifacts; enforced AST, capability, smoke, budget, and evidence gates. [Evidence: impl-coding-boundary][Evidence: impl-execution-gates]
- Introduced dual-track experimentation across open model plugins and registered whitelist baselines, routed by domain capabilities while preserving one evaluation protocol. [Evidence: impl-double-track]
- Improved real-LLM pass@1 from 77.78% to 94.44% and achieved 100% pass@3 on an 18-task deterministic fault fixture; explicitly separated this harness benchmark from open-domain model-quality claims. [Evidence: exp-agent-pass-rate]

### 3.3 Bullet 使用建议

- 一页简历最多放 3–4 条，优先选择前两条和最后一条。
- 如果岗位偏 Agent Runtime，使用 LangGraph、HITL、checkpoint、sandbox、ToolRegistry。
- 如果岗位偏算法 Agent，使用双轨候选、Reflection facts、priors、final evaluation。
- 不要同时写 10-case、18-task、300-request 的所有数字，会像堆指标；面试中再分协议解释。

---

## 第四章 事实边界

| 可以确定地说 | 需要带限定条件 | 不能这样说 |
| --- | --- | --- |
| 当前代码有 Plan/Coding/Execution/Writing、DomainContract、checkpoint、HITL、sandbox 和 EvidenceBundle | “pass@1 94.44%”仅限 18-task deterministic fault fixture | “在真实生产流量中可用性 100%” |
| Reflection facts 会进入下一轮 Planner context | “目标命中率 90%”仅限已存 10-case DeepSeek 协议 | “Agent 在任意实验域都能达到目标” |
| Torch scaffold 固定 train/eval/NMSE/PSD | Docker backend 是代码中的安全边界，但仍需生产容器平台强化 | “trusted-local 是安全沙箱” |
| GeneratedBaselineDomain 能执行确认后的 Baseline | Domain Builder 只擅长静态可识别的 argparse/写文件模式 | “扔任意 notebook 就能自动接入” |
| WritingAgent 受 EvidenceBundle 和 fidelity gate 约束 | 3-seed 消融只说明该固定协议上的趋势 | “Priors 已被大规模统计证明一定有效” |

---

## 第五章 架构与职责边界

![Agent 自由度与确定性边界](assets/agent-deterministic-boundary.png)

### 5.1 端到端架构

![端到端架构](../assets/architecture/nonlinear-agent-system.png)

### 5.2 四个 Agent 的职责

| Role | 输入 | 主要输出 | 明确不负责 |
| --- | --- | --- | --- |
| PlanAgent | goal、DomainContract、knowledge、memory、历史候选、失败事实、预算 | hypothesis、candidate plan、citation、预算声明 | 直接运行 shell；凭空声明结果 |
| CodingAgent | validated plan、candidate spec、scaffold contract、历史候选与失败事实 | model source、manifest、rationale、candidate package | 改固定 train/eval；自行更换指标与画图口径 |
| ExecutionAgent | tool call、candidate/config、预算、Domain artifact contract | typed status、metrics、artifacts、error classification | 设计下一轮策略；相信 LLM 自报指标 |
| WritingAgent | EvidenceBundle、round journey、成本、final evaluation、允许引用 | 有引用的分析、HTML/PDF、图表说明 | 重新排序候选；计算不存在的指标；补写无证据结论 |

### 5.3 为什么 CodingAgent 只写模型插件

模型创新需要一定自由度，但实验比较需要不变量。当前 Torch scaffold 要求候选继承 `TorchArchitecturePlugin` 并实现 `build_model`，参数量估算、优化器、训练循环、验证、NMSE、baseline improvement、metrics.json 和 PSD 由 runtime scaffold 统一。这样可以把“模型架构变了”与“评价口径变了”分离。

这不是说 CodingAgent 永远只能写一个 class。candidate package 仍可包含 Python 和 JSON 多文件，并由 manifest 指定 entrypoint；但在受约束的神经网络路径中，核心接口被收敛为 model architecture plugin。未来若开放 custom trainer，应作为更高 freedom level，进入更严格 sandbox 和独立 benchmark，不能默认开放。

### 5.4 三层审查如何讲

1. **候选契约与静态 gate**：JSON schema、文件数量/类型、candidate 目录边界、manifest、entrypoint、AST 语法、禁用 import/call/capability、secret pattern。
2. **可执行性与预算 gate**：隔离 worktree、模块加载、模型构建、参数量估算、smoke、timeout、tool schema、最大执行次数。
3. **结果与证据 gate**：有限数值、必需 metric、参数量一致、artifact 存在、metrics.json 与返回值一致、PSD 文件头、目标是否达成、独立 final evaluation。

第三层中的“是否达标”不是安全 gate，而是实验判定。要把“候选是否合法”“能否执行”“结果是否满足目标”三个概念分开。

### 5.5 Agentic Loop 在哪里

Agentic loop 不是简单的 `for` 循环，而是状态驱动的条件回流：

```text
Plan → PlanGate → Candidate Route → Execution → Evidence
  ↑                                           │
  └──── retryable failure facts + budget ─────┘
```

Execution 或审核失败后，系统生成结构化 failure facts；只有错误可重试且 `replan_count < max_replans` 时才回到 Idea/Plan。否则进入 terminal 或报告收口。这样既保留 LLM 根据新观察重新规划的能力，又避免无限循环和隐性成本失控。

### 5.6 异步与持久运行

![异步运行时序](../assets/architecture/nonlinear-agent-async-sequence.png)

---

## 第六章 Bad Case：现象、改进与结果

### 6.1 Planner 上下文缺失

**现象：** Planner 只看到用户目标和最近一次结果，不知道 Domain 的 metric direction、可用工具、参数约束和历史失败；同类错误重复出现，甚至在新 Domain 中继续输出 `nmse_db`。

**根因：** 把 prompt 当作一段自然语言，而没有把 DomainContract、工具 schema、历史候选、知识引用和失败事实建模成可追溯上下文。

**定位：** 对比 Planner 实际 prompt 与状态对象；检查 domain id、objective、available citation ids、history/facts 是否进入；将“LLM 返回不合法”进一步分成缺字段、未知字段、预算越界、未知引用和错误 metric。

**改进：** 用 PlannerContextBuilder 限制 top-k knowledge/top-k valid memory；将 DomainContract、historical best、candidate outcomes、failure facts 与预算分别注入；PlanGate 再确定性检查 schema、citation 和 parameter budget。

**结果：** 已存 10-case 真实 LLM 协议中 Planner success rate 为 92.59%，目标命中率 90%；这个数字只说明固定协议，不外推生产。[证据: exp-real-llm-10case]

**残余风险：** 上下文增加会带来 token 和注意力成本；需要继续做字段消融、prompt 版本化和 context budget 监控。

### 6.2 CodingAgent 代码不确定性

**现象：** LLM 有时返回 Markdown 而不是 JSON，entrypoint 错、文件写出 candidate 目录、导入危险模块、覆盖 train/eval，或者代码能 import 但模型接口不匹配。

**根因：** 自然语言“写一个能跑的模型”没有稳定交付契约，且给了 LLM 过大的工程表面。

**定位：** 按 response parse → manifest → path → AST → capability → scaffold interface → smoke 分层记录失败 stage，而不是统一报 `coding failed`。

**改进：** 定义 CodeChangePlan 和 CodingTaskSpec；Supervisor 指定 task/candidate id 并覆盖模型返回的同名元数据；candidate package 限制 Python/JSON、文件数量和大小；对 Torch 路径只允许实现 `build_model`，失败事实进入最多两次 repair。

**结果：** 形成稳定 candidate package 边界，并在 18-task 真实 LLM fixed-fault 协议中参与将 pass@1 从 77.78% 提升到 94.44%、pass@3 提升到 100%。不能把该结果全归因于 CodingAgent 单模块。[证据: impl-coding-boundary][证据: exp-agent-pass-rate]

### 6.3 Reflection 策略污染

**现象：** 早期 Reflection 直接用若干 `if` 生成 recovery action，但这些规则无法理解复杂实验原因；更糟糕的是，输出策略如果没有进入下一轮 Planner，就只是报告文本。

**根因：** 混淆“观察事实”和“决定下一步”，并缺少明确的 state handoff。

**定位：** 检查 reflection artifact 是否被 `_planner_round_records` 或 planner context 消费；追踪失败记录中的 id、status、error_type、metric 和 config 是否保留。

**改进：** ReflectionPolicy 只提取 status counts、error types、best metric、failure causes 和逐实验 facts；Planner LLM 基于这些事实、知识和预算决定策略。图中回边由 retryable 与 max_replans 控制。

**结果：** Reflection 成为可审计的事实压缩层，不再假装是第二个 Planner。[证据: impl-reflection-facts]

### 6.4 Priors 缺失

**现象：** Multi-Agent 从零设计模型时，初始候选经常不如已有注册模型，搜索预算浪费在明显较差区域。

**根因：** 让 LLM 只依赖通用模型知识，没有提供当前任务的历史最优、物理先验和可行配置锚点。

**定位：** 固定 seed、预算和数据划分，对比 direct、history only、history+facts、history+facts+priors；不能只看单次 best metric，还要看 target hit、拒绝率和有效 trial。

**改进：** 注入带 provenance 的 verified priors、historical best 和 namespaced memory；保留注册模型受控搜索作为性能锚点，不强迫所有候选都走自由 CodingAgent。

**结果：** 3-seed、每方法 30 effective trials 的存量消融中，平均 target hit 从 direct 的 33.33% 提升到 history+facts+priors 的 53.33%。样本只有 3 个 seed，结论应表述为“固定协议下趋势”，而不是普遍显著提升。[证据: exp-search-priors]

### 6.5 进程所有权与取消不完整

**现象：** API 标记取消后训练进程仍在跑；恢复时可能重复执行；不同 run 误杀进程；终态事件与 checkpoint 不一致。

**根因：** 取消被实现成内存布尔值，没有把 run id、实际 process/container owner、checkpoint 和 terminal transition 绑定。

**定位：** 从 run id 查 owner；检查 registry 是否恰有一个 active owner；对比取消请求、terminate 结果、checkpoint status、SSE terminal；确认没有扫描全机进程。

**改进：** ProcessRegistry 显式登记每个 run 的 local process 或 Docker container；取消只派发给已登记 owner，先优雅 stop，再 kill；状态机只允许写入一个 terminal 结果。

**结果：** 存量 300-request、并发 8、15% 注入失败的 runtime stress 中，重复执行率和事件丢失率均为 0，terminal consistency 与 recovery rate 为 100%，45/45 失败恢复；这是确定性 runtime 压测，不代表 LLM 推理质量。[证据: exp-runtime-reliability]

### 6.6 只有短期 History

**现象：** 全量 history 注入导致 token 膨胀和注意力分散；只保留最近几条又会忘记历史最优和典型失败。

**根因：** 将审计日志、prompt context 和长期经验当成同一种存储。

**定位：** 统计 prompt 中 history token；检查最优候选是否在窗口外；确认完整 trace 是否仍可审计；检查 memory namespace 是否串域、串数据集或串模型版本。

**改进：** 完整 history 保存在 artifacts；prompt 使用 HistoryCompressor，将旧记录压成 status counts、best experiment 和 notable errors，最近窗口保留原始记录；跨 run 经验进入带 namespace 和 invalidated_at 的 typed memory，只取 top-k valid items。

**结果：** 上下文从“完整日志堆积”变成分层记忆：短期 recent history、压缩摘要、可失效长期 memory 和外部 knowledge。[证据: impl-context-memory]

### 6.7 评测口径混淆

**现象：** scripted case、真实 LLM fault fixture、模型训练搜索和 runtime stress 的百分比被放在一起，容易把 Harness 行为当成模型质量；搜索集最优也可能被当成独立泛化结果。

**根因：** benchmark 只定义一个总分，没有声明 evaluation mode、样本、provider、seed、预算和 claim scope。

**定位：** 每个数字追溯到原始 JSON；确认是 scripted、real LLM 还是 training；检查搜索 trial 与 final evaluation 是否使用独立数据；检查 pass@k 的分母是 task 还是 attempt。

**改进：** 分成 Agent behavior、Search quality、Runtime reliability 三层；结果带 protocol/version/provider/sample size；scripted 明确 `no LLM reasoning claim`；搜索最优和 final evaluation 分开呈现。

**结果：** 简历中可以安全使用 pass@1 和 runtime reliability，但必须在面试中主动说明范围，这反而体现评测意识。

### 6.8 动态 Domain 报告

**现象：** 新 Domain 运行后只有结果列表，没有按自身 metric/direction 选最优，也没有通用曲线；WritingAgent 仍按 NMSE 模板解释。

**根因：** 报告层写死领域语义，并让 LLM 负责数字排序和差值计算。

**定位：** 检查 DomainContract objective 是否进入报告；最优选择是否使用 `minimize/maximize`；final evaluation 是否与 search best 混淆；引用数字是否存在于 EvidenceBundle。

**改进：** DomainReportAnalyzer 确定性计算排序、best-so-far、round best、target gap；通用图适配任意 scalar metric，Domain 图片作为扩展；WritingAgent 只解释已有证据，fidelity gate 拦截未知引用和数字。

**结果：** 内置和 Generated Domain 共用报告链路，且不再默认 metric 一定是 NMSE。[证据: impl-evidence-report]

### 6.9 Baseline 接入成本

**现象：** 新增实验域需要用户手写 DomainPlugin、tool schema、artifact contract 和 registry 代码，门槛过高。

**根因：** 运行时接口是为开发者设计的，没有给实验拥有者提供渐进式 onboarding。

**定位：** 将用户实际能提供的东西列清：工程目录、非交互命令、主指标和方向；其余字段判断能否静态推断，哪些必须人工确认。

**改进：** Domain Builder 不 import、不执行地分析入口、argparse 和显式输出写入；生成 draft 供人工修正；可选 trusted-local verify 后持久化内容寻址 package，再由 GeneratedBaselineDomain 适配统一工具调用。

**结果：** 用户无需理解完整 DomainPlugin 即可接入受控 Baseline；但任意 notebook、动态配置和隐式输出仍不保证自动识别。[证据: impl-domain-onboarding][证据: impl-generated-domain]

---

## 第七章 难点、STAR 与成就事项

#### STAR 1：收敛 CodingAgent 与 ExecutionAgent 边界

**Situation：** LLM 生成完整实验代码时会同时修改模型、训练、指标和绘图；即使跑通，也无法判断提升来自模型还是评价口径变化。

**Task：** 在保留模型创新自由度的前提下，保证候选可执行、可比较、可审计，并降低 pass@1 失败率。

**Action：** 我定义 candidate package、manifest 和 entrypoint；把 Torch 候选收敛为实现 `build_model`，禁止覆盖 train/estimate；训练、评测、NMSE、参数统计、PSD 和落盘由固定 scaffold 承担；在 Coding 侧做 response/path/AST/capability/interface/smoke gate，在 Execution 侧做 tool/budget/numeric/artifact/consistency gate；失败按 stage 转成 facts 供 repair 或 replan。

**Result：** 实验口径从 LLM 代码中剥离，开放候选和注册模型可以公平进入同一 Evaluation；整体 Harness 在 18-task real-LLM fixed-fault fixture 上 pass@1 从 77.78% 到 94.44%，pass@3 100%。[证据: exp-agent-pass-rate]

**追问落点：** `coding_agent.py::CodeChangePlan/generate_candidate`、`model_plugins/torch_scaffold.py`、`model_plugins/execution.py::_validate_result`。

#### STAR 2：把失败日志变成下一轮可用事实

**Situation：** 系统有 history 和 reflection 文件，但 Planner 仍重复相同错误；Reflection 用硬编码规则给策略，既不智能也未必进入下一轮。

**Task：** 建立可审计、token 可控、不会污染策略的失败反馈闭环。

**Action：** Reflection 只提取 status、error_type、metric、config 和 failure cause；HistoryCompressor 保留最近窗口并压缩旧记录；typed memory 按 domain/dataset/model namespace 隔离并支持 invalidation；Planner context 只取 top-k knowledge/top-k valid memory，并显式带上 historical best 和 failure refs；回边受 retryable 和 max_replans 限制。

**Result：** 失败反馈从“文本日志”变成状态机真实消费的结构化 observation；固定搜索消融中 history+facts+priors target hit 为 53.33%，direct 为 33.33%，但只作为小样本趋势。[证据: impl-reflection-facts][证据: impl-context-memory][证据: exp-search-priors]

**追问落点：** `reflection.py`、`context_memory.py`、`memory/planner_context.py`、`supervisor_graph.py::_planner_round_records`。

#### STAR 3：把用户 Baseline 自动接入 Domain Runtime

**Situation：** 系统支持多个 Domain 后，新用户仍需手写 contracts、plugin 和 tools，接入成本与 Agent 自动化目标矛盾。

**Task：** 让用户只提供可复现 Baseline 和实验目标，就能得到可确认、可注册、可运行的 Domain，同时避免直接执行不可信代码。

**Action：** 我设计两阶段接入：preview 静态解析命令入口、argparse 和写文件调用，不 import、不执行；人工确认 metric/direction/target/tunable/artifacts；可选 trusted-local verify；生成 domain/config/tool/artifact manifests 和 SHA-256 revision；Registry 只加载有效 package，未知域 fail closed；GeneratedBaselineDomain 将候选配置映射为注册 tool call。

**Result：** Baseline 所有者不必理解内部 Agent 协议，新 Domain 可复用 Planner、Execution、Evaluation 和 Writing；安全边界也被明确为 preview 不执行、trusted-local 仅限可信代码。[证据: impl-domain-onboarding][证据: impl-generated-domain]

**追问落点：** `domains/builder.py`、`domains/generated.py`、`domains/registry.py`、`examples/domain_onboarding/`。

#### STAR 4：补齐可恢复运行与强制取消

**Situation：** 长时间训练中，单纯在内存里设置 cancelled 无法终止子进程；服务重启后审批和执行状态丢失，还可能重复执行。

**Task：** 让长任务具备 run ownership、持久 HITL、checkpoint 恢复、进程树终止和唯一终态。

**Action：** 将 LangGraph state 与稳定 thread/session id 绑定；审批落 SQLite 并用稳定 approval id 消费；ProcessRegistry 每个 run 只登记一个 local process 或 container owner；取消时只终止该 owner，Windows 使用 taskkill 进程树，Docker 先 stop 后 kill；terminal update 集中写入，恢复前读取 checkpoint。

**Result：** 300-request deterministic stress 中零重复执行、零事件丢失、terminal consistency 100%、45/45 注入失败恢复。[证据: exp-runtime-reliability]

**追问落点：** `approval.py`、`process_registry.py`、`execution_backends.py`、`supervisor_graph.py::_invoke_checkpointed`。

### 7.1 最有成就感的事项

建议回答：

> 最有成就感的不是某次 NMSE 跑到多少，而是我把“LLM 写出一份能跑的代码”改造成“LLM 交付一个可验证候选”。早期模型会连训练和画图一起改，结果看起来更好但无法比较。我把 train/eval/指标/产物固定在 Execution scaffold 中，让 CodingAgent 只对模型架构负责，再用 manifest、AST、smoke、预算和 artifact consistency 把失败分类。这样一来，失败不再是模糊的 `coding failed`，而是可以 repair、replan、统计和 benchmark 的工程事件。这个边界后来也支撑了双轨候选、Domain 扩展和 Evidence 报告。

### 7.2 可量化成就清单

| 事项 | 结果 | 正确解读 |
| --- | --- | --- |
| 18-task real-LLM fault fixture | pass@1 77.78% → 94.44%，pass@3 100% | 固定故障下的 action selection 与 recovery |
| 10-case stored DeepSeek protocol | target hit 90%，Planner success 92.59%，best NMSE -42.43 dB | 小样本真实 API 实验，不是生产 SLA |
| Search ablation | direct 33.33% → history+facts+priors 53.33% target hit | 3 seeds 的趋势证据 |
| Runtime stress | 300 requests，0 duplicate，0 event loss，45/45 recovery | 确定性运行时可靠性，不含 LLM 质量 |

![真实 LLM 固定故障任务 pass@k 对比](../assets/evidence/v1/agent-pass-rate.png)

图中 pass@1/pass@3 只对应 evidence-pack-v1 的 18 个固定故障任务，不代表开放实验域的模型质量。

![History、Facts 与 Priors 搜索消融](../assets/evidence/v1/search-convergence.png)

搜索消融仅含 3 个 paired seeds；适合说明 Context Engineering 的固定协议趋势，不适合宣称普遍统计优势。

---

![Agent 故障定位树](assets/agent-troubleshooting-tree.png)

## 第八章 面试题库

> 每题先给结论，再讲边界与取舍。定位题不要直接猜模型，先确认症状属于 Planner、Gate、Tool、Execution、Evidence 还是状态恢复。

### Q01：为什么说它是 Agent Harness，而不是普通工作流？

**面试意图：** 判断你是否理解 Agentic system 与固定 DAG 的区别。

**推荐回答：** 固定工作流的节点和转移在设计时基本确定，而 Agent Harness 给 LLM 一个受约束的决策空间：Planner 可以根据 observation 生成不同候选，CodingAgent 可以交付新模型插件，Execution 结果和 failure facts 会改变下一轮路径。与此同时，Harness 还必须提供工具 schema、状态、预算、checkpoint、HITL、取消、证据和评测。NNAgent 的 agentic 部分在“根据新事实重新规划”，工程部分在“每次转移都有确定性 gate 和有界终态”。如果去掉 LLM，它仍能退化为受控工作流；加入 LLM 后，候选和路径可变，但执行边界不变。

**代码/证据落点：** `supervisor_graph.py::build_multi_agent_graph`、`plan_gate.py`、`tools.py`。[证据: impl-durable-runtime]

**常见追问与易错点：** 不要用“用了 LangGraph 所以是 Agent”回答。框架不是判断标准；状态驱动决策、工具交互和 observation feedback 才是。

### Q02：为什么选 LangGraph，不直接写 while 循环？

**面试意图：** 考查编排框架取舍。

**推荐回答：** while 循环适合原型，但当系统有 PlanGate、Coding/Execution 失败分支、HITL、checkpoint、resume、final evaluation 和唯一终态时，隐式控制流很难审计。LangGraph 的价值是把 state、node 和 conditional edge 显式化，并提供 checkpointer 接口。选择它不是因为节点图好看，而是因为需要可恢复状态机。代价是 state schema 和路由函数会变复杂，因此我把 LLM role 和确定性 gate 分开，不把所有函数都包装成 Agent node。

**代码/证据落点：** `supervisor_graph.py` 中 `add_node/add_conditional_edges` 与 `_invoke_checkpointed`。

**常见追问与易错点：** 如果任务只有两三个固定步骤且不需要恢复，普通函数/DAG 更简单；不要把 LangGraph 当作所有 Agent 的默认答案。

### Q03：Agentic Loop 如何避免无限循环和成本失控？

**面试意图：** 看你是否考虑终止语义和预算。

**推荐回答：** 终止由多层条件共同决定：任务有 round/experiment/token/cost/time budget；Execution failure 要先分类为 retryable 或 terminal；只有 `replan_count < max_replans` 才能回到 Plan；达到目标、预算耗尽、审核拒绝不可恢复、取消或 final evaluation 完成都会进入集中 terminal。每轮使用量从 ModelRouter 聚合，tool call 也有最大执行次数与 timeout。关键是把“模型说继续”降级为建议，最终路由由 runtime state 决定。

**代码/证据落点：** `supervisor_graph.py::_execution_failure/_terminal_update`、`execution_agent.py::max_executions`、`model_router.py`。

**常见追问与易错点：** max rounds 不是唯一预算；如果一次训练两小时，只有轮数限制仍然不安全。

### Q04：PlanAgent、CodingAgent、ExecutionAgent 为什么要拆开？

**面试意图：** 考查职责边界与 least privilege。

**推荐回答：** 三者面对的风险不同。PlanAgent 处理“做什么”，输出 hypothesis 和 candidate config；CodingAgent 处理“模型结构如何实现”，只写 candidate package；ExecutionAgent 处理“是否允许执行、如何执行、结果是否可信”。如果合并，LLM 可以自己提出方案、写代码、运行并解释结果，形成自证闭环，任何一步出错都难定位。拆开后可以为每一层配置不同模型、prompt、权限、重试和评测，也能让确定性 runtime 对 LLM 输出做独立验证。

**代码/证据落点：** `supervisor_graph.py`、`coding_agent.py`、`execution_agent.py`。[证据: impl-coding-boundary][证据: impl-execution-gates]

**常见追问与易错点：** Multi-Agent 不等于 Agent 越多越好。这里拆分是因为权限和产物边界不同，不是角色扮演。

### Q05：Planner 经常输出非法计划，你怎么定位？

**面试意图：** 考查结构化输出问题排查。

**推荐回答：** 先确认非法的定义，不把所有失败都归因于“模型不行”。按 parse、schema、semantic、context 四层定位：JSON 能否解析；必需字段/未知字段是否正确；参数预算、metric、tool、citation 是否属于当前 Domain；Planner 是否真的收到 DomainContract、工具描述、历史事实和目标。然后统计每类拒绝率，拿同一输入回放，区分 prompt 缺失、模型遵循性和 gate 过严。

**定位步骤：**

1. 保存脱敏 raw response、prompt version 和 model id。
2. 检查 JSON extraction 与 schema error。
3. 检查 PlanGate 的具体 error list，而不是只看 `rejected`。
4. 对照 available tools/citations/parameter budget/DomainContract。
5. 用同一 fixture 做 deterministic replay。
6. 修 prompt 或 schema 后增加 bad-case 回归，并观察合法率和任务成功率是否同时改善。

**代码/证据落点：** `plan_gate.py::validate`、`planner_validation.py`、`supervisor_graph.py::plan_gate_node`。

**常见追问与易错点：** 不能为了提高合法率把 gate 放松到接受未知工具；合法率提升但任务质量下降不算修复。

### Q06：为什么需要 PlanGate，LLM 已经能输出 JSON Schema 了？

**面试意图：** 判断是否理解 probabilistic output 与 deterministic policy。

**推荐回答：** JSON Schema 只能提高格式遵循，不能代替授权和业务语义。LLM 可能输出格式正确但引用不存在、参数超预算、候选重复或 Domain 不支持的 freedom level。PlanGate 是服务器端策略执行点，它不依赖模型自觉，能稳定返回错误事实供重规划。我的原则是：模型负责提议，runtime 负责裁决。

**代码/证据落点：** `plan_gate.py::validate/is_duplicate/citation_coverage`。[证据: impl-plan-gate]

**常见追问与易错点：** Gate 也不能包含复杂研究策略，否则会把 Agent 退化成硬编码专家系统。

### Q07：为什么保留开放模型插件和受控搜索两条路径？

**面试意图：** 考查探索与稳定性的取舍。

**推荐回答：** 开放 CodingAgent 可以提出未注册结构，适合探索，但 pass@1 和性能下界不稳定；受控搜索只允许在注册模型和白名单字段内变化，适合稳定复现与提供 baseline。两者不是互相替代，而是由 DomainCapabilities/freedom level 决定。它们最终使用同一执行、指标和报告口径，这样可以回答“新结构是否真的优于可靠基线”。

**代码/证据落点：** `domains/contracts.py::DomainCapabilities`、`supervisor_graph.py::coding_node`、`model_plugins/registry.py`。[证据: impl-double-track]

**常见追问与易错点：** 受控路径不能冒充 LLM 从零设计结果；开放路径也不能绕过最终评测。

### Q08：CodingAgent 最终到底生成什么？

**面试意图：** 验证是否真的理解项目实现。

**推荐回答：** 它生成结构化 CodeChangePlan：task id、candidate name、rationale、manifest path 和 Python/JSON 文件集合。Supervisor 提供的 id 会覆盖模型复制的元数据；manifest 指向 `relative.py:ClassName` entrypoint。通用 candidate package 可以多文件，但神经网络受约束路径要求 entrypoint class 继承 `TorchArchitecturePlugin` 并实现 `build_model`，不能覆盖 `train` 和 `estimate_parameters`。因此它不是只返回几行 config，也不是自由写整仓库。

**代码/证据落点：** `coding_agent.py::CodeChangePlan.from_json/_validate_torch_scaffold_package`、`model_plugins/torch_scaffold.py`。

**常见追问与易错点：** 不要说 CodingAgent 永远只写一个 Model class；准确说法是 candidate package 可以多文件，但当前 Torch scaffold 将核心自由度收敛为 model architecture。

### Q09：CodingAgent 全部失败时，你如何排查？

**面试意图：** 考查生成代码链路定位能力。

**推荐回答：** 首先看失败发生在哪个 gate，而不是盲目加重试。解析失败通常是 prompt/模型输出契约；manifest/entrypoint 失败是 package schema；AST/capability 失败是代码安全边界；import/build/smoke 失败是接口或依赖；runtime 失败属于 Execution。每次 attempt 保存 failure facts，下一次 repair 只带必要事实和固定 task spec，防止上下文污染。

**定位步骤：**

1. 统计 `parse/static/manifest/interface/smoke/runtime` 各 stage 占比。
2. 检查 raw response 是否被 Markdown fence 或额外 prose 包裹。
3. 检查 canonicalized manifest 与实际文件路径。
4. 对每个 Python 文件运行 AST capability inspection。
5. 在隔离 worktree 单独执行 validate/smoke 命令。
6. 检查模型接口、input shape、parameter budget 和 timeout。
7. 将最小 failure facts 回传 repair；超过上限回 Plan，不无限修代码。

**代码/证据落点：** `coding_agent.py::generate_candidate/CandidateGateError`、coding trace artifact。

**常见追问与易错点：** 重试率高不等于恢复能力强；如果相同错误重复，应该修 contract 或 scaffold。

### Q10：为什么 train/eval、NMSE 和 PSD 不让 CodingAgent 写？

**面试意图：** 考查实验公平性和工程边界。

**推荐回答：** 因为它们属于比较实验的不变量。若每个候选都能修改数据划分、训练轮次、指标公式和图形处理，结果提升无法归因于模型。固定 scaffold 统一 optimizer 调用、训练和验证、参数量、NMSE、baseline improvement、metrics.json 与 PSD；CodingAgent 只改变模型结构。若未来确实要研究新 loss/trainer，应升级为显式 `custom_loss/custom_trainer/research_sandbox` capability，并用独立协议比较，不能偷偷放开。

**代码/证据落点：** `model_plugins/torch_scaffold.py::TorchArchitecturePlugin.train`、`domains/contracts.py::DomainCapabilities`。

**常见追问与易错点：** “写死 train/eval”不是拒绝创新，而是把创新变量显式化。要改变它，应建立新的实验维度和公平对照。

### Q11：manifest、entrypoint、candidate package 分别是什么？

**面试意图：** 检查插件系统基本概念。

**推荐回答：** candidate package 是一次候选交付单元，包含模型源码、JSON manifest 和 rationale；manifest 是机器可读元数据，声明 schema version、name、entrypoint 等；entrypoint 是运行时加载实现的定位符，例如 `models/candidates/x/model.py:CandidateModel`。运行时先验证 package 和 manifest，再解析 entrypoint，而不是扫描任意类。这样候选可以被注册、hash、审计和重复执行。

**代码/证据落点：** `coding_agent.py::CodeChangePlan`、`model_plugins/contracts.py::CandidateManifest`、`model_plugins/registry.py::CandidateRegistry`。

**常见追问与易错点：** entrypoint 不是 shell 启动命令；它是 Python 源文件和符号的受控定位。

### Q12：模型代码能 import，但执行结果仍失败，你怎么定位？

**面试意图：** 考查 import success 与 semantic correctness 的区别。

**推荐回答：** import 只证明语法和模块依赖基本成立，不证明模型能接收真实 shape、参数量不超限、训练数值有限、artifact 完整。应把 validate、smoke、full run、result consistency 分开。尤其检查模型输出 shape、complex/IQ 特征约定、参数估算与实际参数是否一致、metrics 是否为 finite、metrics.json 是否和返回值一致。

**定位步骤：**

1. validate runner：manifest hash、entrypoint、类接口、parameter estimate。
2. smoke：最小 batch 前向和短训练，确认 dtype/shape/device。
3. full run：检查 timeout/OOM/NaN 分类和 stderr。
4. result gate：必需 metric、parameter_count、artifact 与 PNG header。
5. 对照 DomainContract observations 和 artifact contract。

**代码/证据落点：** `model_plugins/execution.py::validate_candidate_model_tool/run_candidate_model_tool/_validate_result`。

**常见追问与易错点：** 不要把训练未达目标当成 runtime error；它可能是合法但性能差的实验结果。

### Q13：ExecutionAgent 有没有 LLM？它的“智能”在哪里？

**面试意图：** 判断是否滥用 Agent 名称。

**推荐回答：** 当前 ExecutionAgent 核心是确定性的，不依赖 LLM 做安全裁决。它接收 tool name/args，经 ToolRegistry 调用，返回分类后的 ExecutionResult，并检查 max executions、NaN 和 artifact。上游 Supervisor/Planner 决定调用什么工具，ExecutionAgent 负责可靠执行。把它叫 Agent 是因为它是 Multi-Agent role 边界，但不意味着每个 role 都必须有独立 LLM。生产系统里，权限越高的执行层越应该少依赖概率决策。

**代码/证据落点：** `execution_agent.py::ExecutionAgent`、`tools.py::ToolRegistry`。

**常见追问与易错点：** 不要虚构 ExecutionAgent 会“看日志自己修代码”；修复策略属于 Coding/Plan 的下一轮。

### Q14：Tool Calling 和普通函数调用有什么区别？

**面试意图：** 考查 Agent 工具抽象。

**推荐回答：** 普通函数调用由程序员在代码里确定；Tool Calling 由模型或 Planner 输出结构化的 tool name 和 args，再由 runtime 根据注册表解析。成熟实现不能只是 `getattr`：需要 ToolSpec、JSON Schema、timeout、retry policy、unknown-tool policy、typed result、错误分类和 trace。NNAgent 中模型没有直接 shell 权限，只能调用 ToolRegistry 暴露的能力；ExecutionAgent 再执行并把 observation 返回状态机。

**代码/证据落点：** `tools.py::ToolCall/ToolSpec/ToolRegistry.run`、`execution_agent.py`。

**常见追问与易错点：** Function Calling 是模型输出结构化调用意图的能力；工具真正是否执行、权限如何、失败如何处理仍由应用 runtime 决定。

### Q15：MCP 和 Function Calling 如何解释？项目里二者是什么关系？

**面试意图：** 考查协议层次。

**推荐回答：** Function Calling 解决一次模型响应如何表达“我要调用函数”；MCP 解决客户端与外部 tool/resource/prompt provider 如何发现能力、交换 schema 和调用，属于更完整的上下文与工具协议。项目内部 ToolRegistry 是 canonical capability source，Planner、guard 和 MCP adapter 应复用同一 ToolSpec，避免三套 schema 漂移。MCP 不替代 runtime 权限、sandbox 或业务状态机，它只是标准化接入边界。

**代码/证据落点：** `mcp_server.py`、`tools.py::describe_tools/get_tool_spec`。

**常见追问与易错点：** 不要说 MCP 就是“远程 Function Calling”；它还包含资源、发现和传输约定，但安全策略仍在服务端。

### Q16：Tool Call 经常 unknown tool 或参数错误，你怎么排查？

**面试意图：** 考查工具系统可观测性。

**推荐回答：** unknown tool 可能是 Planner 上下文没有最新工具、模型拼写、Domain capability 不允许、MCP/Registry schema 漂移。参数错误要区分 JSON parse、schema type、必需字段、路径和语义。先看 Planner 可见的 `describe_tools`，再看 PlanGate，最后看 ToolRegistry 收到的 canonical ToolCall。

**定位步骤：**

1. 记录 model output 中原始 tool name/args。
2. 对照当前 Domain 过滤后的 tool catalog。
3. 校验 Planner prompt 中 schema 版本是否与 registry 一致。
4. 检查 PlanGate 是否应在执行前拦截。
5. 查看 ToolResult 的 error_type、attempts、timeout 和 retry policy。
6. 用固定 ToolCall 直接回放，区分模型选择错误与工具实现错误。

**代码/证据落点：** `tools.py::describe_tools/run`、`plan_gate.py`、`mcp_server.py`。

**常见追问与易错点：** 不要对 unknown tool 自动 fuzzy match 并执行，可能把错误意图映射成高风险工具。

### Q17：Tool retry 应该如何设计？为什么不能所有错误都重试？

**面试意图：** 考查分布式系统与幂等性意识。

**推荐回答：** 重试必须基于错误类型和幂等性。timeout、暂时性资源错误可以按 policy 重试；schema、unknown tool、permission、预算越界是确定性错误，重试只会浪费成本。训练工具还要考虑重复执行副作用，因此需要 run/experiment id、输出目录隔离和 exactly-once 风格的 owner/registry 约束。项目 ToolCall 包含 retries 和 RetryPolicy，ToolResult 记录 attempts 与 error type。

**代码/证据落点：** `tools.py::RetryPolicy/_should_retry`、`process_registry.py`。

**常见追问与易错点：** exactly-once 在分布式系统中通常通过幂等和去重近似实现，不要轻易声称绝对 exactly-once。

### Q18：Reflection 为什么不用 LLM？LLM 不是更聪明吗？

**面试意图：** 考查概率组件和确定性组件分工。

**推荐回答：** 这里的 Reflection 目标是提取可审计事实，而不是写策略。状态、错误类型、最优 metric 和 config 都能确定性计算，用 LLM 会增加成本、幻觉和不可复现性。下一步策略确实适合 LLM，所以 Planner 消费 facts 后推理。若日志是非结构化文本，可以增加 LLM 归因辅助，但必须保留原始引用、结构化字段和置信度，不能让它覆盖事实。

**代码/证据落点：** `reflection.py::ReflectionPolicy`。[证据: impl-reflection-facts]

**常见追问与易错点：** 不要把 Reflection 去 LLM 化说成“LLM 不会分析错误”，而是强调职责和可验证性。

### Q19：History、Reflection、Memory、Knowledge 有什么区别？

**面试意图：** 考查 Context Engineering 概念。

**推荐回答：** History 是当前 run 的原始事件/实验记录；Reflection 是从一轮 history 提取的结构化事实；Memory 是跨轮或跨 run 可复用、可失效、带 namespace 的经验；Knowledge 是外部验证材料和领域先验，通过 retrieval 提供 citation。它们生命周期不同，不能都塞进一个 messages 列表。Planner 最终看到 recent history + compressed summary + top-k valid memory + top-k knowledge + DomainContract。

**代码/证据落点：** `context_memory.py`、`reflection.py`、`memory/planner_context.py`、`knowledge/`。[证据: impl-context-memory]

**常见追问与易错点：** Memory 不等于把整段对话存在向量库；必须定义写入、查询、失效和隔离策略。

### Q20：为什么 Memory 要 namespace 和 invalidation？

**面试意图：** 考查长期记忆污染风险。

**推荐回答：** 同一个超参数经验在不同 Domain、数据集 fingerprint 或模型版本下可能完全失效。如果不隔离，旧任务“最优配置”会误导新任务。namespace 至少包含 domain/dataset/model 或等价维度；memory item 带 provenance 和 invalidated_at，查询时先过滤失效项，再 top-k。写入也不能把所有失败都永久保存，应只保留具有复用价值的事实并设置容量/衰减策略。

**代码/证据落点：** `memory/ports.py::MemoryItem`、`memory/planner_context.py::PlannerContextBuilder`、`memory/langgraph_store.py`。

**常见追问与易错点：** 向量相似并不能保证语义适用，metadata filter 通常比只调 embedding 更重要。

### Q21：检索到的 Knowledge 与项目事实冲突，怎么处理？

**面试意图：** 考查 RAG 冲突、幻觉与 provenance 治理。

**推荐回答：** 先定义权威层级：当前 DomainContract 和运行证据高于通用知识；经过验证的项目 priors 高于未经审查的外部片段。检索结果必须带 source id、版本和分数，Planner 的 hypothesis/candidate 要引用 allowlist 中的 citation，PlanGate 拒绝未知引用。冲突时不让 LLM静默融合，应把冲突双方、版本和适用条件显式呈现；无法裁决时降低置信度或请求人工审核。

**定位步骤：**

1. 检查命中的 source、chunk、版本和 namespace。
2. 区分 retrieval miss、rerank 错误和源文档本身过期。
3. 对照 DomainContract、当前 evidence 和数据 fingerprint。
4. 检查 Planner 引用是否来自 allowlist。
5. 标记冲突、失效旧 memory/knowledge，补充 bad-case retrieval 测试。

**代码/证据落点：** `knowledge/retriever.py`、`knowledge/reranker.py`、`plan_gate.py::citation_coverage`、`memory/planner_context.py`。

**常见追问与易错点：** RAG 不能消灭幻觉，只能把生成建立在可追溯上下文上；最终约束仍需要 gate 和 evidence。

### Q22：为什么只取 top-k，不把全部知识和 history 都给 Planner？

**面试意图：** 考查上下文预算与注意力管理。

**推荐回答：** 全量注入会增加 token 成本、稀释关键证据并放大冲突。项目把完整 history 留在 artifact 供审计，prompt 只保留 recent window、旧记录摘要、top-k valid memory 和 top-k knowledge。top-k 不是固定真理，应结合 context budget、query 类型和 coverage 做评测；关键约束如 DomainContract 不应通过 retrieval 获取，而应固定注入。

**代码/证据落点：** `memory/planner_context.py::build(top_k)`、`context_memory.py::HistoryCompressor`。

**常见追问与易错点：** 不能为了省 token 丢掉错误详情；recent raw facts 和关键 failure refs 应保留。

### Q23：如何评价 Memory/Priors 真的有效，而不是 prompt 变长碰巧变好？

**面试意图：** 考查消融设计。

**推荐回答：** 固定 provider、prompt 主体、seed、数据划分、候选预算和 target，做增量消融：direct → history only → history+facts → history+facts+priors。每个方法报告有效 trial、target hit、best metric、reject/runtime failure、token/cost，并做 paired seed 比较。当前 3-seed 结果显示 target hit 33.33% 到 53.33%的趋势，但 facts 和 priors 对 best val_mse 的增量并不显著，因此不能只选一个好看的指标下结论。

**代码/证据落点：** `docs/assets/evidence/v1/evidence-summary.json::search_quality`、`docs/experiments/nonlinear-search-ablation-v3.md`。[证据: exp-search-priors]

**常见追问与易错点：** target hit 提升和 best metric 提升是两件事；小样本 CI 也不能被过度解释。

### Q24：Domain-driven Multi-Agent 解决了什么？

**面试意图：** 考查扩展性设计。

**推荐回答：** 早期系统把 NMSE、PSD、模型类型和工具写死在 Agent prompt 与执行逻辑里，新增任务会复制整套工作流。Domain-driven 设计将变化点收敛到 DomainContract 和 DomainPlugin：objective 定义 metric/direction/target，capabilities 定义允许的 freedom level，artifact/observation 定义结果契约。通用 Supervisor、Execution、Evaluation 和 Writing 读取 contract，不猜领域。这样扩域不是“让 LLM 更自由”，而是给自由度加一个机器可读边界。

**代码/证据落点：** `domains/contracts.py`、`domains/base.py`、`domains/registry.py`。[证据: impl-domain-contract]

**常见追问与易错点：** Domain 不是 prompt 模板集合；它必须能约束工具、执行和评测。

### Q25：加入一个新 Domain，用户最少需要提供什么？

**面试意图：** 检查 onboarding 是否真实可用。

**推荐回答：** 最小输入是一个可独立复现、非交互运行、能把主指标写入 JSON 的 Baseline 工程目录，再提供运行命令、主指标名和 `minimize/maximize`。目标值和 model entrypoint 可选。Builder 静态推断 argparse 字段和显式输出路径，用户确认 metric、direction、tunable fields 和 artifacts；可选验证后注册。对于动态 notebook、隐式全局状态或没有结构化指标的代码，必须先改造成可复现 baseline，不能承诺自动接入。

**代码/证据落点：** `domains/builder.py`、`examples/domain_onboarding/README.md`。[证据: impl-domain-onboarding]

**常见追问与易错点：** 不要说只给一个模型 class 就够；系统需要可运行实验和可验证结果。

### Q26：为什么 DomainRegistry 要 fail closed？

**面试意图：** 考查默认安全策略。

**推荐回答：** 如果未知 domain 自动回退到 nonlinear 默认实现，任务可能以错误 metric、工具和 artifact 运行，还会生成看似成功的报告。fail closed 要求 domain id 和 contract 明确注册，未知、损坏或不兼容 package 直接报错并列出可用域。Generated domain 扫描最新 revision 时也只注册第一个可以完整解析的包。

**代码/证据落点：** `domains/registry.py::resolve/_register_generated_domains`。[证据: impl-generated-domain]

**常见追问与易错点：** fail closed 会牺牲“自动容错”体验，但在执行用户代码和报告指标的系统中，错误成功比显式失败更危险。

### Q27：Generated Domain 运行后没有最优结果或图，你怎么定位？

**面试意图：** 考查跨层动态指标排查。

**推荐回答：** 先确认 baseline 是否真的产出数值主指标和必需 artifacts，再确认 GeneratedBaselineDomain 把它们复制到 run output；随后检查 DomainContract 的 metric/direction 是否传给 analyzer；最后检查 search outcomes 与 final evaluation 是否被 report spec 消费。不能看到“报告缺图”就直接改 WritingAgent prompt，因为最优排序和通用图是确定性层职责。

**定位步骤：**

1. 查看 baseline command、stdout/stderr 和 metric artifact。
2. 验证 JSON 中存在数值 `objective.metric`。
3. 验证 required artifacts 路径存在且未逃逸。
4. 检查 run result 的 `metrics/artifacts/domain_id`。
5. 检查 DomainReportAnalyzer 的 direction、best candidate 和 target gap。
6. 检查 EvidenceBundle refs，再检查 WritingAgent/fidelity gate。

**代码/证据落点：** `domains/generated.py::run`、`reporting/domain_analysis.py`、`reporting/domain_figures.py`。

**常见追问与易错点：** LLM 不应负责从候选列表中“猜”哪个最优。

### Q28：HITL 应该放在哪些位置？为什么不是每一步都审？

**面试意图：** 考查人工审核策略。

**推荐回答：** HITL 应围绕风险和不可逆操作，而不是围绕所有 Agent 节点。典型审核点是：高自由度 plan、将执行的新代码、外部副作用工具、超预算申请和最终发布。每一步都审会破坏自动化和长任务吞吐，因此支持 auto/review mode，并在 role 前保存 checkpoint。审核 payload 应包含原因、输入输出摘要、成本、风险和预期文件修改，且要脱敏限长。

**代码/证据落点：** `approval.py::ApprovalController/_bounded_payload/_redact`、`supervisor_graph.py::_review`。

**常见追问与易错点：** HITL 不是弹一个确认框；需要持久状态、稳定 id、并发消费和拒绝后的路由。

### Q29：持久 HITL 如何避免服务重启后重复审批或重复执行？

**面试意图：** 考查状态一致性。

**推荐回答：** approval id 由 session/role/phase/payload 等稳定字段生成，审批记录落持久 store，状态按 pending→approved/rejected→consumed 转移；LangGraph 在 role 前 checkpoint，恢复时先读 snapshot 和审批记录。如果已 consumed，不再次创建审批；如果执行已经拥有 process owner，也不能重复启动。最终 terminal update 集中处理，避免两个恢复路径各写一次。

**代码/证据落点：** `approval.py::_stable_approval_id/_consume_if_needed`、`supervisor_graph.py::_checkpoint_snapshot`。

**常见追问与易错点：** SQLite 足以证明单机持久语义，但多实例生产部署需要分布式锁、事务队列或数据库 lease。

### Q30：任务卡住、取消无效，怎么定位？

**面试意图：** 考查长任务运行时排障。

**推荐回答：** 先区分是 LLM 请求、tool await、local subprocess、Docker container、checkpoint/HITL 还是事件消费卡住。取消无效通常是 run controller 只改了状态但没有真正的 execution owner，或者进程派生子进程后只 kill 父进程。项目用 ProcessRegistry 显式绑定 run→owner，Windows 终止进程树，Docker stop 后 kill。

**定位步骤：**

1. 查询 run status、last event、当前 node 和 checkpoint timestamp。
2. 检查是否 pending approval，还是实际 execution active。
3. 从 ProcessRegistry 查唯一 owner，核对 PID/container name。
4. 检查 timeout 是否传递到 backend 和 tool layer。
5. 发 cancel 后核对 terminate detail、owner unregister 和 terminal state。
6. 检查是否遗留子进程、重复 terminal 或 SSE 断连未重放。

**代码/证据落点：** `process_registry.py`、`execution_backends.py::_LocalProcessOwner/_DockerContainerOwner`、`run_control.py`。

**常见追问与易错点：** 不要通过扫描并杀掉所有 Python 进程解决，必须按 run ownership 精确终止。

### Q31：trusted-local 和 Docker sandbox 的边界是什么？

**面试意图：** 考查安全边界诚实性。

**推荐回答：** trusted-local 只是对已信任代码的执行便利，不是安全边界；它继承宿主权限和网络环境。Docker backend 才在当前设计中承担隔离边界：禁网、read-only root、非 root user、cap drop、CPU/memory/PID/tmpfs/timeout，并绑定 container owner 支持 kill。但 Docker 也不是绝对安全，生产还需受控镜像、seccomp/AppArmor、只读数据挂载、机密隔离、镜像扫描和专用节点。

**代码/证据落点：** `execution_backends.py::LocalProcessBackend/DockerExecutionBackend/SandboxPolicy`。[证据: impl-sandbox-boundary]

**常见追问与易错点：** 不要把 AST 禁用 import 当成沙箱；AST gate 是预防与错误提示，容器才是执行隔离层。

### Q32：如果要把这个运行时做成多实例生产系统，你会改什么？

**面试意图：** 考查从单机到分布式的演进设计。

**推荐回答：** 当前 SQLite checkpoint/approval 和进程内 ProcessRegistry 适合单机。多实例需要：外部数据库保存 state/approval；持久任务队列承载 node execution；每个 run 使用 lease/fencing token 防止双 owner；artifact 放对象存储；SSE 事件进入可重放 event log；取消通过控制平面路由到持 lease 的 worker；secret 进 KMS/Vault；sandbox 使用 Kubernetes Job 或独立执行集群。仍保留同一 DomainContract、ToolSpec 和 terminal state machine，避免重写业务语义。

**代码/证据落点：** 当前基线见 `approval.py`、`process_registry.py`、`sse_replay.py`；分布式部分属于后续设计。[证据: future-distributed-runtime]

**常见追问与易错点：** 不要只回答“上 Kubernetes”；核心是状态所有权、幂等、fencing 和事件一致性。

### Q33：为什么需要 final evaluation，搜索阶段最优不够吗？

**面试意图：** 考查模型选择偏差与数据泄漏。

**推荐回答：** 搜索阶段反复用 validation 选择候选，best metric 已经对该 split 产生选择偏差；把它当最终结果会高估泛化。系统应在候选选择完成后冻结模型/config，用独立 final protocol 或 holdout 复评，并在报告中并列 search best 和 final result。WritingAgent 不参与选择，排序和差值由 analyzer 计算。

**代码/证据落点：** `evaluation_protocol.py`、`supervisor_graph.py::final_evaluation_node`、`reporting/domain_analysis.py`。[证据: impl-evidence-report]

**常见追问与易错点：** 如果数据量太小不能独立留出，也要明确交叉验证或 nested CV，而不是隐藏限制。

### Q34：指标突然变好很多，你如何判断是真提升还是管线问题？

**面试意图：** 考查实验异常定位。

**推荐回答：** 先怀疑口径和泄漏，再庆祝模型。检查 dataset fingerprint、split/seed、预处理、baseline、metric direction、参数量、训练预算和 artifact；确认返回 metrics 与 metrics.json 一致，PSD 或预测曲线是否物理合理；用固定候选重放旧版本和新版本，做 paired comparison。若只有搜索 best 提升而 final evaluation 不变，多半是过拟合选择。

**定位步骤：**

1. 对比 reproducibility manifest 和 resolved config。
2. 验证输入数据 hash、split、seed 和目标对齐。
3. 重算主指标，不信任模型自报。
4. 检查 train/val/final 是否混用。
5. 检查 parameter count、epoch、timeout 是否突破预算。
6. 看原始曲线/PSD 和多 seed 分布。
7. 在相同 protocol 下回放 baseline 与 candidate。

**代码/证据落点：** `reproducibility.py`、`evaluation_protocol.py`、`model_plugins/execution.py::_validate_result`。

**常见追问与易错点：** 单次最优不能证明稳定提升；需要方差、CI 或至少 paired seeds。

### Q35：pass@1、pass@3 是什么？为什么项目需要它？

**面试意图：** 考查 Agent benchmark 指标。

**推荐回答：** pass@1 表示任务第一次尝试就成功的比例，反映默认可靠性；pass@3 表示最多三次独立或修复尝试内至少一次成功，反映恢复上限。Agent 系统不能只看最终成功率，因为靠大量重试达到成功会增加延迟和成本。当前 18-task fault fixture 中 pass@1 为 94.44%、pass@3 100%，说明仍有任务需要 repair；这个 benchmark 测固定故障上的 action selection/recovery，不测开放研究能力。[证据: exp-agent-pass-rate]

**代码/证据落点：** `agent_benchmark.py`、`docs/assets/evidence/v1/evidence-summary.json::agent_behavior`。

**常见追问与易错点：** pass@k 的估计方法取决于每题采样数；不要把“同一次 run 内重试”与“独立采样 k 次”混为一谈，报告应说明 protocol。

### Q36：为什么不能只用 3 个 benchmark case？

**面试意图：** 考查评测覆盖设计。

**推荐回答：** 三个 case 只能做 smoke，无法覆盖正常路径、非法 plan、unknown tool、runtime failure、长 history、budget edge、reflection recovery、取消和不同 target。合理做法是先定义 capability matrix，再为每类设计 deterministic fixture；真实 LLM 层控制数量和成本，scripted 层扩大回归覆盖，runtime stress 单独测并发。项目曾有 50-case 参数化 scripted benchmark，但它不证明 LLM 推理，只证明 Harness 在不同阈值和故障模板下行为一致。

**代码/证据落点：** `agent_benchmark_cases.py`、`docs/experiments/nonlinear-benchmark-50case.md`。

**常见追问与易错点：** case 多不等于质量高；相同模板改 50 个阈值主要测参数化一致性，不等于 50 种独立能力。

### Q37：真实 LLM benchmark 结果波动很大，怎么定位？

**面试意图：** 考查概率系统评测方法。

**推荐回答：** 先固定可固定因素：model version、temperature、prompt version、tool catalog、seed（若 provider 支持）、case fixture、budget 和 timeout；保存原始 response、token/cost、gate result 和 trace。将失败分为 planner invalid、wrong tool、coding gate、runtime、target miss。然后按 case 做多次采样，报告 pass@k、置信区间和成本，不只报告最好一次。

**定位步骤：**

1. 检查 provider/model 是否发生静默升级。
2. 对比 prompt hash、context ordering 和 tool schema。
3. 按 failure stage 聚合，不只看总 hit rate。
4. 用 scripted fixture 验证 runtime 未回归。
5. 用 stored raw response replay gate，区分模型波动和代码变化。
6. 增加重复采样并报告 pass@k/CI/token/cost。

**代码/证据落点：** `model_router.py`、`trace.py`、`agent_benchmark.py`、evidence pack。

**常见追问与易错点：** 真实 LLM benchmark 不能要求逐 token 确定性；应追求协议可复现和统计稳定。

### Q38：项目最关键的技术取舍是什么？为什么不用“全自由 Coding Agent”？

**面试意图：** 评价你的工程判断。

**推荐回答：** 最关键取舍是把模型设计自由度和实验执行自由度分开。全自由 Coding Agent 看似更通用，但它会同时改变模型、训练、指标、输出和依赖，导致 pass@1 低、攻击面大、结果不可比。当前选择是 candidate package + model plugin + fixed scaffold，并保留更高 freedom level 的演进接口。这样牺牲了一部分“任意代码”能力，换来公平评测、可定位失败和可复现证据。对 Agent Harness 岗位，我认为这是比“让模型写更多代码”更重要的系统能力。

**代码/证据落点：** `coding_agent.py`、`model_plugins/torch_scaffold.py`、`domains/contracts.py::DomainCapabilities`。[证据: impl-coding-boundary]

**常见追问与易错点：** 不要声称固定 scaffold 永远正确；它只是当前 protocol 的受信实现，也需要版本化和测试。

### Q39：一次 Multi-Agent run 性能差、失败率高，你给出完整定位路径。

**面试意图：** 综合排障能力。

**推荐回答：** 我会先把“性能差”拆成 Agent 行为失败还是模型指标差。前者看 plan legality、tool correctness、candidate pass@1、runtime failure；后者只在成功有效 trials 上看 metric、target hit 和 final evaluation。按控制平面到数据平面逐层缩小：输入/Domain → Planner/context → Gate → Coding → Tool/Execution → Evidence → Replan → Final。

**定位步骤：**

1. 确认 run id、DomainContract、goal、budget、provider 和 protocol。
2. 看 node/event 时间线，确定首次异常节点。
3. Planner：检查 raw plan、context refs、schema/citation/budget errors。
4. Coding：按 parse/static/interface/smoke stage 聚合。
5. Execution：检查 tool schema、timeout/OOM/NaN、owner、metrics/artifacts。
6. Evidence：复算 metric，区分 search best 与 final evaluation。
7. Replan：确认 failure facts 进入下一轮且没有重复旧候选。
8. 与注册 baseline、上一 commit、scripted fixture 做最小对照。
9. 修复后增加对应 stage 的 bad-case test 和 dashboard metric。

**代码/证据落点：** `supervisor_graph.py`、`trace.py`、`replay.py`、`agent_benchmark.py`。

**常见追问与易错点：** 不要一开始就换更强模型或增加轮数；这会掩盖 contract/runtime bug。

### Q40：如果你继续做三个月，会优先改什么？

**面试意图：** 考查路线判断和对项目短板的诚实认识。

**推荐回答：** 第一优先级是扩大真实 LLM 行为评测：更多独立 task family、重复采样、pass@k/CI、token/cost/latency，并把 provider/model/prompt hash 固化。第二是把单机 durable runtime 升级为外部 checkpoint、lease worker、durable queue 和对象存储，验证 crash/restart/duplicate delivery。第三是提高 Domain onboarding 鲁棒性：支持显式 descriptor、容器内 verify、数据 fingerprint 与 contract compatibility。第四是为高 freedom research sandbox 建立更严格依赖锁定和供应链安全。不会优先继续增加 Agent 数量，因为当前瓶颈是候选质量、评测覆盖和分布式运行语义。

**代码/证据落点：** 当前短板基线见 `docs/diagnostics/agent-engineering-review-2026-08-10.md`；这些属于后续设计，不是已交付能力。[证据: future-distributed-runtime]

**常见追问与易错点：** 回答路线时要说明优先级依据：风险、用户价值、可量化验收，而不是罗列热门技术。

---

## 第九章 临场回答模板

### 9.1 “为什么这样设计”模板

> 当时的核心约束是 ___；如果使用 ___，会带来 ___ 风险；因此我把系统拆成 ___ 和 ___，由前者负责 ___，后者负责 ___；代价是 ___，我用 ___ benchmark 验证，并保留 ___ 作为后续演进接口。

### 9.2 “出了问题如何定位”模板

> 我先定义症状和指标口径，不直接猜模型。然后按输入/状态、Planner/context、Gate、Tool、Execution、Evidence、恢复七层找到首次异常；保留 raw response、结构化错误和 trace 做最小回放；修复后增加同层 bad case，并同时观察成功率、成本、延迟和副作用是否回归。

### 9.3 “这个指标可信吗”模板

> 这个数字来自 ___ protocol，样本是 ___，provider 是 ___，测量的是 ___；它能支持的结论是 ___，不能支持 ___。我还会同时看 ___ 指标，避免只选一个好看的数字。

### 9.4 面试结束前的项目总结

> 这个项目让我形成的核心方法不是如何堆 Agent，而是如何给概率决策建立确定性边界：输入有 contract，计划有 gate，代码有 package，工具有 schema，执行有 owner 和 sandbox，失败有 facts 和 checkpoint，结论有 independent evaluation 和 evidence。这样 Agent 才能从 demo 变成可工程化的 runtime。

---

## 附录 A：证据索引

完整机器可读索引见 `docs/interview/evidence-index.json`。以下四组数字不得跨协议合并：

1. 10-case stored DeepSeek experiment：模型实验目标与 Planner 合法性。
2. 18-task real-LLM fault fixture：Agent action selection、repair 和 pass@k。
3. 3-seed search ablation：history/facts/priors 的固定协议趋势。
4. 300-request deterministic stress：runtime ownership、事件与恢复，不含 LLM reasoning。

## 附录 B：代码导航

| 主题 | 首选入口 |
| --- | --- |
| LangGraph Agent loop | `src/nonlinear_agent/supervisor_graph.py` |
| Plan contract | `src/nonlinear_agent/plan_gate.py`、`planner_validation.py` |
| Coding candidate | `src/nonlinear_agent/coding_agent.py` |
| 固定训练 scaffold | `src/nonlinear_agent/model_plugins/torch_scaffold.py` |
| Candidate 执行和结果复核 | `src/nonlinear_agent/model_plugins/execution.py` |
| Tool Calling | `src/nonlinear_agent/tools.py`、`execution_agent.py` |
| Reflection/History | `src/nonlinear_agent/reflection.py`、`context_memory.py` |
| Knowledge/Memory | `src/nonlinear_agent/knowledge/`、`memory/` |
| Domain | `src/nonlinear_agent/domains/` |
| HITL/恢复/取消 | `approval.py`、`process_registry.py`、`execution_backends.py` |
| Evaluation/Report | `evaluation_protocol.py`、`reporting/domain_analysis.py`、`reporting/fidelity.py` |

## 附录 C：最后检查清单

- 能在 1 分钟内讲清核心矛盾和职责边界。
- 能画出 Plan → Gate → Candidate → Execution → Evidence → Replan。
- 能解释 CodingAgent 为什么不拥有 train/eval。
- 能区分 History、Reflection、Memory、Knowledge。
- 能解释 Function Calling、ToolRegistry 和 MCP 的层次。
- 能说清 trusted-local 不是安全边界。
- 能主动声明四套 benchmark 的样本与结论边界。
- 能给出一次从症状到最小复现、修复和回归的完整定位路径。
