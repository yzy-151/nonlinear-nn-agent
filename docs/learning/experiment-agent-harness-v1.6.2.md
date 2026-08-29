# Experiment Agent Harness v1.6.2 学习文档

更新时间：2026-07-26

## 1. 版本主题

v1.6.2 是维护定版，不再扩张新概念，重点补齐 Agent Harness 的工程闭环：

- 实验产物路径不污染项目根目录。
- Reflection 不只落盘，而是进入下一轮 planner history。
- Benchmark 从 3 个 smoke case 扩展为 5 个关键场景。
- Web UI 和 Dashboard 统一为深色展示界面。
- 文档收敛为新人上手、交接维护、简历表达和版本学习四条主线。

## 2. 你应该从这个版本学会什么

### Artifact Guard

LLM planner 和手工配置都可能写出 `output_dir: exp001` 这类裸路径。如果不处理，训练脚本会在项目根目录生成大量实验文件。v1.6.2 增加 `artifact_paths.normalize_experiment_output_dir()`，把裸实验目录统一归入 `reports/`。

面试要点：

> Agent 系统要防止 LLM 生成的路径污染工作区。我的做法是在 planner validation 和 config generation 两层都归一化 output_dir，属于 runtime guardrail 的一部分。

### Reflection Context

旧问题是 reflection 只生成 `reflections/round-XXX.json`，但下一轮 planner 看不到这些恢复建议。v1.6.2 把 reflection 以 `run_status: reflection` 的记录写入 history，并在 benchmark/leaderboard 统计时过滤这种非实验记录。

面试要点：

> Reflection 要进入决策上下文才有意义。否则它只是日志，不是 agentic loop 的一部分。

### Benchmark Coverage

3 个 case 只能证明 smoke test。v1.6.2 使用 5 个 case 覆盖：

- target hit under budget
- invalid planner output rejection
- runtime failure handling
- reflection-based recovery
- experiment budget stop

指标口径：

- `target_hit_rate` = 达标 case 数 / 总 case 数。
- `rejected_rate` = rejected 记录数 / 全部实验记录。
- `runtime_failure_rate` = failed 记录数 / 全部实验记录。
- `average_experiments_used` = 消耗实验数 / case 数。
- `best_nmse_db` = 全部 case 最优 NMSE，越小越好。

### 文档收敛

本版本删除旧的零散 case/interview/plan 文档，把内容合并到：

- `docs/onboarding/newcomer-guide.md`
- 本地维护的实施与交接记录
- `docs/resume/experiment-agent-harness-resume.md`
- `docs/learning/experiment-agent-harness-v*.md`

这能避免后续维护时同一件事散落在多处，面试前也更容易复习。

## 3. 主要改动文件

```text
src/nonlinear_agent/artifact_paths.py
src/nonlinear_agent/planner_validation.py
src/nonlinear_agent/experiment_tools.py
src/nonlinear_agent/loop.py
src/nonlinear_agent/benchmark.py
src/nonlinear_agent/run_artifacts.py
src/nonlinear_agent/server.py
src/nonlinear_agent/web_ui.py
src/nonlinear_agent/dashboard.py
examples/nonlinear_fit/run_benchmark.py
tests/test_planner_validation.py
tests/test_experiment_tools.py
tests/test_reflection.py
tests/test_benchmark.py
tests/test_server_benchmark.py
tests/test_web_ui.py
```

## 4. 验证命令

```powershell
python -m unittest discover tests
python examples\nonlinear_fit\run_benchmark.py --output-dir benchmarks\fake-v16-doc-ui-check
python agent.py dashboard
python agent.py serve --host 127.0.0.1 --port 8000
```

预期：

- 单元测试全部通过。
- Benchmark 输出 5 个 case 的 summary。
- Dashboard 生成 `docs/diagnostics/agent-runtime-dashboard.html`。
- 浏览器打开 `http://127.0.0.1:8000/` 后能看到深色 Web UI，并可运行 Workflow / Agent Planner / Benchmark。

## 5. 简历写法

- 维护并定版面向算法实验的 Agent Harness Runtime，补齐 artifact path guard、reflection-to-history 决策闭环、5-case benchmark evaluation 和 Web/Dashboard 展示界面，使 LLM 实验 Agent 具备可复现、可审计、可交接的工程化能力。

## 6. 后续边界

本项目到 v1.6.2 已经适合作为 Agent Harness 岗位项目展示。后续优先做维护：

- 保证测试通过。
- 更新 README 和面试表达。
- 保持 Web UI 能演示。
- 不再无目标堆新模块。

RAG、长期语义记忆、多 Agent 协作等内容交给 Storm 或新的独立项目覆盖。
## 9. v4.0.0-a 补充：CodingAgent 生成的新模型怎样被执行

本阶段解决的不是“再给 `build_model()` 增加一个 `if model_type == ...`”，而是建立一个开放契约：模型名称可以完全未知，但它必须说明自己是谁、怎样训练、怎样估算参数量、架构由哪些节点和边组成。

### 四个核心对象

- `ModelDescriptor`：模型名、版本、训练模式、配置 schema、架构节点和边。WritingAgent 后续应读取它画图，而不是按模型名猜结构。
- `ModelPlugin`：插件必须实现 `estimate_parameters(config)` 和 `train(request)`。普通神经网络可在 `train()` 中复用公共 trainer，闭式算法或特殊优化也可提供自定义训练。
- `CandidateRegistry`：从 `models/candidates/*.json` manifest 加载插件。它不限制模型名字，但入口文件 resolve 后必须留在候选目录，并校验 descriptor、配置和参数预算。
- `TrainingResult`：统一返回终态、数值指标、artifact 路径和 descriptor hash，使 ExecutionAgent 与 WritingAgent 不依赖模型内部实现。

### 为什么要固定 runner

ExecutionAgent 不接受 CodingAgent 提供的任意 shell 命令，只能调用 `run_candidate_model`。工具内部启动固定的 `python -m nonlinear_agent.model_plugins.runner`，清理 secret 环境变量，并在子进程结束后重新检查：

1. `nmse_db`、`parameter_count` 等指标必须是有限数；
2. 报告参数量必须等于契约校验阶段的估算；
3. descriptor hash 必须和执行前一致，防止训练时替换模型描述；
4. 所有 artifact 必须真实存在且位于 workspace 内；
5. 插件返回 failed 或 runner 非零退出都不能伪装成成功。

### 当前边界

v4.0.0-a 证明的是“未知模型插件可被安全边界检查并由 ExecutionAgent 执行”，不是“LLM 已能稳定自主写模型”。当前子进程提供崩溃隔离和环境清理，但不是容器级 OS sandbox。

## 10. v4.0.0-b 补充：CodingAgent 怎样写出可执行的新模型

### 为什么不能只返回 ModelClass

单独一个网络类不能被 ExecutionAgent 直接执行，因为系统仍不知道输入怎样加载、损失怎样计算、参数量怎样估算、训练结果写到哪里。v4.0.0-b 使用两个结构化交接对象：

- `CodingTaskSpec`：包含任务目标、候选名、smoke config、参数上限、超时和额外约束；
- `CodeChangePlan`：LLM 必须返回完整替换文件集，包括 Python plugin 与 manifest。plugin 自己实现 `descriptor`、`estimate_parameters()` 和 `train()`。

因此 CodingAgent 可以设计仓库从未出现过的网络、闭式算法或自定义训练过程；ExecutionAgent 不需要认识模型名字，只认识稳定的 `ModelPlugin` 协议。

### 一次 coding 尝试经过哪些闸

1. 严格 JSON：拒绝 Markdown fence、缺字段、额外字段和不匹配的 task/candidate；
2. 路径：所有文件必须位于 `models/candidates/<candidate>/`，拒绝绝对路径、反斜杠和 `..`；
3. AST capability gate：先检查语法，再拒绝 `os/subprocess/socket/network/dynamic import/eval/exec` 等能力与模块顶层执行；
4. contract gate：子进程加载 manifest，校验 descriptor、配置 schema 和参数预算；
5. smoke gate：固定 runner 真实调用 `train()`，复核有限 NMSE、参数量、descriptor hash、`metrics.json` 与有效 PNG；
6. trace：只记录 prompt、response、文件的 SHA-256 和失败事实，不保存 API key 或整段生成源码。

AST gate 与清理环境的子进程是工程防线，不是容器或虚拟机级 OS sandbox。它能阻止常见越权代码和隔离崩溃，但不能对恶意 Python 给出形式化安全保证；生产环境仍应增加容器、只读挂载、网络隔离和资源 cgroup/job object。

### 两轮修复为什么算 agentic coding

第一次生成失败后，程序不替 LLM 写修复策略，只提取可验证事实，例如：

```text
static: plugin.py: SyntaxError line 18: '(' was never closed
RuntimeError: candidate runner failed: ValueError: estimated parameter count 4200 exceeds parameter budget 4000
FileNotFoundError: candidate result is missing required artifact: psd.png
```

下一次 coding prompt 同时包含原始 `CodingTaskSpec` 和这些干净事实，要求 LLM 重写完整候选包。默认最多修复两轮，即总计最多三次模型调用。离线 E2E 已验证“首轮语法错误 -> 第二轮完整插件 -> runner smoke 成功”，但这只证明闭环机制，不代表真实 DeepSeek 的 pass rate；后续必须在固定 coding task 集上单独统计 pass@1、pass@3、平均修复轮数和未授权写入数。

### 模型怎样切换

CodingAgent 接受 `ModelRouter`，固定使用 `coding` role。角色配置可以把 idea/planner 交给便宜模型，把复杂代码交给专用 coding 模型；OpenAI-compatible 与 SDK 客户端都支持角色化 system prompt，避免 coding 调用仍携带旧 planner 的“只能选择预置 model_type”限制。

### 面试表达

> 我没有让 CodingAgent 输出任意 shell，也没有把新网络硬塞进已有 model_type 分支。LLM 生成完整 ModelPlugin 候选包，Harness 先做 JSON、路径和 AST capability gate，再由固定子进程验证契约并真实 smoke 训练。失败只抽取事实回传，最多两轮修复；ExecutionAgent 最终只接收经过 descriptor hash、参数预算、NMSE 和 PSD 证据复核的结果。当前离线 E2E 证明闭环可用，真实模型能力用独立 pass@1/pass@3 评测，不混为一谈。

## 11. v4.0.0-c 补充：WritingAgent 怎样避免“漂亮地胡说”

### EvidenceBundle 不是把全部日志塞进 prompt

WritingAgent 不直接读取杂乱 history，而是接收压缩后的 `EvidenceBundle`。每条事实都有稳定 ID：

- `architecture:<name>`：ModelDescriptor 的节点、边、operation 和 details；
- `metric:<run_id>`：NMSE、基线、参数量、达标状态和成本；
- `artifact:psd:<run_id>`：真实 PSD 路径；
- `failure:<id>`：确定性失败事实；
- `constraint:<name>`、`plan:hypotheses`、`trace:<n>` 和 `aggregate:performance`。

这使 LLM 的任务从“重新理解整个工程”缩小为“在已给事实之间组织叙事”，也让报告结论可以反向追到来源。

### NarrativeSpec 的双层 fidelity

WritingAgent 输出执行摘要、架构分析、性能分析、失败分析、经验和限制六段内容。每段必须引用 EvidenceBundle 中存在的 ID。随后确定性 checker 做两层检查：

1. 引用 fidelity：未知或虚构 evidence ID 直接拒绝；
2. 数字 fidelity：叙事里的数字必须来自原始 source 或派生聚合指标，并允许与显示精度一致的舍入。比如把真实 `-37.49 dB` 写成 `-99 dB` 会失败。

LLM 负责语言与归纳，程序负责事实边界。这样比让程序写固定模板更灵活，也比完全相信 LLM 更可审计。

### 为什么报告能支持任意新模型

旧架构图根据 `model_type` 在 `complex_lstsq` 和神经网络模板之间二选一，会把未知模型画错。v4.0.0-c 的 `ArchitectureGraphSpec` 直接读取 `ModelDescriptor.nodes/edges`，通用 DAG 布局器展示每个节点的 label、operation、details 和边标签。缺 descriptor 时只显示 `Descriptor unavailable`，不会猜测隐藏层、激活函数或卷积结构。

### 为什么 HTML 和 PDF 必须同源

旧实现的网页和 ReportLab PDF 是两套模板，同一报告会出现章节、字体和分页差异。新实现先生成一份 print-ready HTML，再由 headless Edge 打印为 PDF：

- A4 print CSS 控制页边距、不可拆分图像和跨页表头；
- Microsoft YaHei 优先，消除中文与 Unicode 黑框；
- 页面同时包含关键指标、架构、真实 PSD、执行表、失败/消融、代码、trace、复现与限制；
- HTML 仍可响应式浏览，PDF 与浏览器看到的是同一份事实和版式。

### 面试表达

> WritingAgent 不直接自由发挥。我先把 ModelDescriptor、TrainingResult、PSD、失败和 trace 转成带 evidence ID 的 EvidenceBundle；LLM 输出每段带引用的 NarrativeSpec，确定性 fidelity gate 再检查未知引用和不受支持的数字。架构图完全由 descriptor 的节点和边动态生成，HTML 与 PDF 同源。这样新模型不需要预制原理图，报告也不会因为 LLM 文笔流畅就绕过事实校验。

## 12. v4.0.0-d 补充：四个 Agent 怎样成为一条可运行主链

### Multi-Agent 的价值不在角色数量

此前 Idea/Plan、Coding、Execution 和 Writing 都有独立组件与单测，但 `supervisor_graph.py` 只有一个 supervisor 节点。准确说法只能是“有多个 Agent 组件”，不能说“完成了 Multi-Agent runtime”。v4.0.0-d 的变化是把它们放进同一个 LangGraph，并由 Supervisor 统一拥有状态、路由、预算、取消、失败回路和终态：

```text
idea_plan -> plan_gate -> coding -> execution -> writing -> terminal
                    execution failure -> idea_plan (bounded)
```

Worker 不共享聊天记录，只收到窄的结构化 handoff。Plan Agent 接收 goal 和上次失败事实；Coding 接收已批准 plan；Execution 接收通过 gate 的 manifest 与 config；Writing 接收 plan、代码变化、真实执行结果和失败列表。这样既减少 token，也避免一个角色看到不该看到的 secret 或 raw history。

### Reflection 在这里是什么

Execution 失败后，程序先用 `FailureHandoff` 把异常转成事实：classification、tool、error、retryable 和 suggested action。它不替 LLM 决定新模型或超参数。若失败可恢复且 `max_replans` 尚未用完，这组事实成为下一次 Idea/Plan 的 `failure_facts`；Plan Agent 再负责提出新的因果方案。

这正是“确定性程序提取事实，LLM 做策略推理”的分工。timeline 同时记录 `failure:<classification>` 引用和完整 failure facts，因此在 Web 控制台能看到“上次为什么错、下一次计划基于什么改”。

### 为什么只有一个 terminal

每个节点只更新 `status`，最终都路由到统一 terminal 节点。正常完成、取消、invalid plan、Coding gate 失败、不可恢复执行错误、重规划预算耗尽、token/cost 越界最终都生成同一结构：run ID、status、error 和报告路径。Web 和调用方不需要猜“哪个 Agent 的最后一条消息算结束”。

取消采用协作式语义：正在执行的 LLM 或训练调用先返回，Supervisor 在进入下一节点前检查 cancel event。它不会粗暴杀死正在写文件的线程，因此产物状态更可解释；真正的进程级强制取消仍由底层训练工具的 timeout/control plane 负责。

### 角色 timeline 怎样支持面试讲解

每个角色事件包含：

- `run_id / sequence / role / status`：谁在何时序做了什么；
- `input_refs / output_refs`：handoff 来自哪个 plan、failure、artifact 或 report；
- `model_usage`：实际 provider、model、prompt/completion token、cost 和 latency；
- `failure_facts`：执行失败的干净事实，不含 raw chain-of-thought。

Execution 事件的 `model_usage` 必须为空，因为它只能调用 ToolRegistry。Idea/Coding/Writing 可配置不同模型，但选择来自 ModelRouter 配置，不由 Agent 临时绕过预算。

### 隔离 worktree 与可下载报告如何同时成立

CodingAgent 继续只在自有 worktree 写候选源码，main 的新模型源码写入数仍为 0。训练也在该 worktree 验证 manifest、descriptor hash、参数量、metrics.json 和 PSD。通过后，确定性 runtime 只把已存在且路径位于 worker workspace 内的 trace/metrics/PSD 发布到主工程 `reports/<run>/evidence/`；Writing 报告再写到主工程的 `reports/<run>/task-report/`。因此安全隔离没有被破坏，Web `/artifacts/` 又能真正下载证据和报告。

### 面试表达

> 我把原先可单测但互相独立的四个 Agent 接进同一 LangGraph。Supervisor 只负责结构化状态、路由、预算、取消和唯一终态；Execution 保持 tool-only。失败由程序提取成 FailureSpec，再由 Plan Agent 基于这些事实重规划，最大次数受限。每个节点产生可回放 timeline，记录 handoff 引用和实际模型 token/cost。候选代码始终留在隔离 worktree，只有校验后的实验产物和报告由确定性 runtime 发布到主工程。离线测试证明编排与安全契约成立，真实 DeepSeek 的成功率和收益需要下一阶段固定协议评测。

## 13. v4.0.0-e：真实 3x3 API 验收学到了什么

### 13.1 “Planner 看见错误”不等于“Coding 能修错误”

第一版 batch graph 只把上一轮 facts 交给 Planner；CodingTask 仍只有总目标、候选 config 和 risk，所以 Planner 即使解释了 `ArchitectureNode(id=...)` 错误，CodingAgent 仍会重复。修复后 Supervisor 把 prior outcomes 压成 `{round, experiment_id, candidate, status, metrics, failure_facts}`，去掉源码、worktree 和原始 execution payload，再交给 CodingTask。面试时应强调：**reflection 的消费者不只 Planner，事实必须沿 handoff 到真正能采取行动的角色。**

### 13.2 开放 Coding 契约必须精确，不应靠模型猜内部 API

真实 DeepSeek 连续暴露了 `id/node_id`、非法 `training_mode`、不存在的 `train_data`、`success/completed`、artifact dict/tuple 和 metrics 元数据问题。处理原则分两类：

1. 研究语义必须严格：同一 MPDPD `x/d`、固定 split/seed、保留复数 I/Q、参数/epoch 预算、真实 PSD；
2. 等价表示可以规范化：成功状态同义词、命名 artifact mapping 的 values、非数值 metrics metadata、候选目录名漂移。

这比“提示词写详细一点”更重要：LLM 输出位于不可信边界，适配层要把常见表示差异变成 canonical contract，再由确定性 gate 检查真正影响正确性和安全性的条件。

### 13.3 三轮真实结果怎样解读

连续 run `deepseek-3x3-20260811-l` 完成 9 次搜索与一次终评，8/9 搜索成功。Round 1 最好只有 `-0.0474 dB`；Round 2 修复 LUT 但仍为 `0.6773 dB`；Round 3 的 `LUTSplineV3` 达到 `-23.0778 dB / 24 params`，独立终评复现同一数值。它证明 Agent 能从失败事实逐轮推进，但没有达到 `-41 dB`，也明显弱于项目历史先验。

面试时不要说“Agent 找到最优通信模型”，应说：

> 我用真实 DeepSeek 跑了 3 轮 9 候选，8 个完成。系统从第一轮实现失败和接近 0 dB 的弱模型出发，第三轮找到 24 参数、-23.08 dB 的 LUT-Spline，并在独立终评复现。目标 -41 dB 没命中，所以结论是 Harness 的闭环和故障恢复成立，但自主算法质量仍需知识检索、标准 evaluator 和更强 coding 模型提升。

### 13.4 WritingAgent 为什么需要“生成后自修复”

真实报告两次被 fidelity gate 拒绝：一次把错误行号写进 failure analysis，却没有把字符串中的数字纳入被引事实；一次在 limitations 中写 `-23.08`，却只引用 `task:limits`。最终实现保留 section-scoped citation，不放宽成“全报告数字都可用”；第一次失败后把具体 fidelity errors 回传 WritingAgent，允许一次修改文本或 evidence refs。第二次仍失败才终止。

### 13.5 当前还很 toy 的部分

- 候选自己上报 NMSE，Executor 只检查有限值和参数一致性；下一版应要求预测 artifact，由 Executor 在固定测试集上重算 NMSE。
- Coding 源码塞在单个 JSON 字符串中，长响应会截断；应改为结构化文件流、patch tool 或分文件 tool call。
- batch 内是先完成三个 Coding 再执行，长候选拖慢整轮；可改为候选级流水并发，同时保持 round barrier。
- Windows 外层取消没有杀完整进程树，曾留下孤儿 run；应使用 Job Object 或 control plane 记录并递归终止 owned process tree。
- 最终 PSD 来自候选插件，能证明 artifact 链路真实，但图的领域基线和统一绘图语义仍应由 Executor 负责。

### 13.6 本阶段可核验资产

- PDF：`docs/reports/v4.0.0-e-deepseek-3x3-report.pdf`
- 架构：`docs/assets/results/v4.0.0-e/architecture.png`
- 最终 PSD：`docs/assets/results/v4.0.0-e/final-psd.png`
- 九实验 NMSE：`docs/assets/results/v4.0.0-e/nine-experiment-nmse.png`
- 主搜索：21 次模型调用，37,914 prompt tokens，71,483 completion tokens，估算 `$0.08886808`

## 14. v4.1.0：从“页签表单”到 Agent Operations Console

### 14.1 为什么要拆掉单文件 Web UI

旧 `web_ui.py` 把 HTML、CSS、表单、SSE 解析和结果绘制混在一个大字符串中。它能运行，但事件语义、视觉布局和后端接口相互牵连，修改日志颜色也可能误伤表单。v4.1.0 将边界拆成 `index.html`、`styles.css`、`event_view_model.js` 和 `app.js`；Python 只从白名单读取这些资产，wheel 也显式打包 `web/*`，因此源码运行和安装运行保持一致。

### 14.2 Timeline、Console、Raw 与 Inspector 各自回答什么

- Timeline 回答“哪一个 Agent/Tool 按什么顺序做了什么”，适合讲 Agentic Loop 和角色 handoff。
- Console 回答“运行时具体输出了什么”，保留错误原因、reflection facts、新计划、metrics 和 artifacts。
- Raw Events 回答“后端实际上发了什么”，用于核对 UI 没有改写指标或隐去错误。
- Inspector 回答“当前事件来自哪里、输入输出引用什么、模型用量是多少”，原始 payload 默认折叠。

`normalizeEvent(raw)` 是四种视图的共同语义层。未知事件仍保留 raw；warning、failure、planner、reflection 和 benchmark 使用不同状态色。这样面试时可以从 Timeline 讲全链路，再下钻到 Inspector 证明 provenance，而不是滚动一整屏字符串。

### 14.3 为什么 Multi-Agent 结果需要后端裁剪

九次实验的真实指标原本存在 Supervisor state，旧 SSE 只发送角色和 artifact refs，前端无法诚实生成实验表。现在 execution 事件增加 `experiments`，final-evaluation 事件增加 `final_evaluation`，但服务端只公开 experiment ID、模型名、状态、有限数值 metrics、artifacts 和失败计数。候选源码、CodingAgent 内部结果、详细失败文本和 worker state 不进入浏览器。

运行控制采用单活动 run 互斥：任何工作流运行时，其他启动按钮一起禁用，防止覆盖当前 `AbortController/session_id`。Stop 只设置该 session 的协作式取消事件，不再扫描并误杀系统内所有 `train.py`；训练中的即时终止需要后续在 control plane 建立 `session_id -> owned process` 映射。

### 14.4 Knowledge 与 Memory 如何真正进入下一轮决策

v4.2.0 将原先只存在于 UI 的入口接到了 Multi-Agent 主链路：每轮由 goal、round 和最近的验证记录形成检索 query，`PlannerContextBuilder` 分别从白名单知识库和同 namespace 的有效 typed memory 取 top-k。Runtime 只把有限的 evidence 字段放进 Idea/Plan prompt，不传完整文档、raw history、源码或密钥。

两类上下文必须分清：Knowledge 是项目维护者审核过的领域先验，citation 形如 `knowledge:<chunk_id>`；Memory 是 Execution 产生的可验证经验，citation 形如 `memory:<memory_id>`。PlanGate 使用本轮 evidence ID 作为 allowlist，拒绝引用不存在材料的 hypothesis 或 candidate。这样 citation 既是给人看的出处，也是运行时安全边界。

Execution 完成或失败后会写一条 episodic memory，包含状态、候选名、有限数值指标、artifact refs、config hash、模型和角色 provenance。下一轮按 `(domain, dataset_hash, model_family)` namespace 检索，失效 memory 会被过滤，跨数据集经验不会串入。Web 的 `/memory` 与 Multi-Agent 使用同一个进程内 backend，Inspector 展示裁剪后的 evidence provenance；当前默认 backend 在服务重启后不持久化，生产环境应切换已有 Postgres adapter。

### 14.5 为什么 Reflection 与 Memory 不能混为一谈

Reflection 是当前 run 内的确定性事实提取：它把 metrics、失败类型和 artifacts 压缩进 planner history，不替 LLM 输出策略。Memory 是跨轮或跨 run 的可检索经验，必须有 namespace、置信度和 evidence refs。前者保证错误事实马上到达下一次决策，后者避免重复踩已经验证过的坑。两者同时存在，才不是“有 history 就等于有长期记忆”。

### 14.6 当前可用于面试的工程点

> 我把单文件演示页重构成无 Node 构建步骤的 Agent Operations Console，并把白名单 Knowledge 与 typed Memory 接入 Multi-Agent 每轮规划。检索只注入 top-k evidence，PlanGate 用 evidence allowlist 拒绝伪造 citation；Execution 将验证结果写回按 domain、dataset 和 model family 隔离的 episodic memory。SSE Inspector 展示 provenance 而不泄露完整 prompt，Web 开关和 CLI 参数可以做 context on/off 消融。当前诚实边界是默认 Memory 仍为进程内存储，算法增益还需固定预算评测。

### 14.7 为什么保留受控模型搜索

开放式 CodingAgent 能展示代码生成、隔离执行和失败修复，但它的算法质量受模型能力和领域先验影响。v4.2.0 因此保留另一条生产路径：受控搜索只在 `DomainPlugin.design_space()` 注册的成熟模型族内规划，并通过 `FilteredDomain` 同时限制允许的模型取值与可覆盖字段。

Web 中“允许模型”决定 Planner 可选的固定实现；“可调参数”决定本轮可写入 overrides 的字段。未勾选字段继承 baseline，越权修改由 Guard 拒绝。即使可调参数全部关闭，空列表也不会退化为“全部可调”。两条路径共享 ExperimentPlannerLoop、ToolRegistry、真实训练、Reflection、Trace 和报告，因此性能稳定性与 Agent 工程展示可以同时保留。

面试时可表述为：

> 我没有把所有任务都强制交给自由代码生成，而是设计了双轨实验系统。开放式 Multi-Agent 用于新架构探索；受控搜索在经过验证的模型族内优化，用户可以分别锁定模型集合和参数字段。Planner 只看到允许空间，Guard 再做一次确定性校验，两条链路最终进入同一训练和评测内核。

## 20. v4.4.0：Coding 契约修复与运行级统计

真实 Multi-Agent 历史运行中，CodingAgent 的失败发生在训练之前：LLM 返回的 `manifest.name`、候选目录或 `entrypoint` 形式与请求略有差异，严格 parser 在三次修复内重复拒绝。修复没有放开 AST、路径、参数预算和 smoke-training gate，而是把 Supervisor 拥有的 `task_id`、`candidate_name`、manifest name 与候选根目录做确定性 canonicalization，并兼容单一 JSON code fence；prompt 同时给出完整 manifest 示例。安全边界与格式容错被拆开处理。

受控搜索的空表来自前端数据契约错误：`plan_generated.experiments` 只是待执行计划，旧组件却把它当成结果行。现在只有 `experiment_end`、`experiment_rejected`、Multi-Agent execution 和 final-evaluation 能写入结果表。服务端还为 Coding role 投影 `candidate_count / passed_count / failed_count / repair_attempts`，不公开源码或详细 worker state。

受控搜索中的 `output_dir` 是运行时产物路径，不是模型超参数。`FilteredDomain` 现在把它作为经过底层路径规范化的 operational metadata 允许通过，但不把它放进 Planner 可调 design space。模型/超参数锁定能力不受影响。

### 20.1 真实 API 回归结果

`v440-coding-smoke-final` 关闭本地知识注入，仅向 DeepSeek 发送公开目标与任务契约。CodingAgent 第一次调用就生成可执行的 `mlp_tanh_2x8` 插件，固定 gate 复核为 `162` 参数；ExecutionAgent 通过注册工具独立运行，得到 `-20.1689 dB`，无失败事实、无修复尝试。Idea/Plan、Plan Gate、Coding、Execution、Writing、Terminal 六个 timeline 节点均为 `completed`。

WritingAgent 连续调用两次，是因为第一份草稿未满足证据忠实度约束，第二次用于基于具体错误修复。若第二次仍不合规，系统不放宽引用或数字规则，而是生成只包含 evidence registry 已知引用、且不引入未验证数字的确定性保底叙述，再用同一个 `NarrativeFidelityChecker` 复核。这样把“报告模型能力不足”降级为可观测质量事件，而不是让已经完成的实验整体失败。

完整回归为 `508/508` 通过。这里要分清两类证据：单次真实 API run 证明 Agent 间契约、代码执行和报告降级能闭环；固定任务集上的 pass@1/pass@3 与多 seed NMSE 才能证明模型质量，二者不能混写。

面试表达：

> 我把 Planner proposal 与 Execution observation 分成不同事件契约，UI 只从 observation 构建统计，避免把待执行计划误算成实验结果。CodingAgent 对服务端身份字段做 canonicalization，但危险能力、越界路径、参数预算和真实 smoke run 仍由确定性 gate 拦截。最终两条搜索链路都能给出运行级成功率、失败分类、目标命中和最优性能证据。

## 21. 面试复盘：为什么这样设计、遇到了什么、怎样解决

### 21.1 90 秒项目介绍

> 这个项目最初解决的是非线性拟合实验依赖人工改模型、调参、跑训练和整理结果的问题。我希望让 LLM 负责提出假设和探索方向，但很快发现“让模型输出一份配置”只是工作流，并不等于可靠的 Agent Harness：它可能生成非法参数、看见错误却无法修正、写出不能执行的代码，也可能在报告里编造数字。因此我把系统逐步拆成 Idea/Plan、Coding、Execution、Writing 四个角色，由 Supervisor 管理结构化状态、预算、失败回路和唯一终态；把训练、参数校验、artifact 检查和报告 fidelity 留给确定性运行时。开放式 Multi-Agent 用来探索新模型，受控搜索用白名单模型和字段锁定提供稳定路径。最后我又把 Agent 行为、搜索质量和运行时可靠性拆成三套评测，避免用单个 NMSE 代表整个系统。固定协议下，10-case 目标命中率从 50% 提升到 90%，Planner 合法率从 15% 提升到 92.6%；18 项真实 DeepSeek 行为评测 pass@1 达到 94.4%、pass@3 达到 100%；508 项回归测试通过。

### 21.2 最初的出发点

第一层需求是**减少实验机械劳动**：用户只描述目标、参数预算和时间预算，系统自动设计实验、执行训练、比较 NMSE/PSD 并汇总结果。

第二层需求是**让迭代有因果依据**：下一轮不能只看到一大段日志，而要消费“哪个候选失败、在哪个 gate 失败、得到了什么指标、哪些 artifact 可验证”等事实。

第三层需求是**把 Demo 变成可解释的 Agent 工程**：系统必须回答谁做了决定、调用了哪个工具、为什么重试、证据来自哪里、花了多少 token、最终为什么停止，而不仅是最后跑出一张图。

核心设计原则因此是：**LLM 负责开放推理，确定性程序负责权限、执行、验证和记账。** 不是因为 LLM 不聪明，而是因为安全边界、状态一致性和指标真实性必须可复现。

### 21.3 演进过程中的关键困难与解决方法

| 困难 | 为什么是问题 | 解决方法 | 我学到的工程原则 |
| --- | --- | --- | --- |
| 早期系统只是 Planner 输出固定配置 | 没有基于 observation 的循环，也不能探索仓库外的新模型 | 建立 `Plan -> Tool -> Observation -> Reflection Facts -> Replan`，再引入可生成完整插件包的 CodingAgent | Agentic 不取决于角色数量，而取决于是否能根据环境反馈改变下一步动作 |
| Reflection 产物没有真正影响下一次决策 | “生成了反思文本”不等于消费者拿到了可执行信息；Planner 看见错误，Coding 仍会重复犯错 | Reflection 只提取验证事实，不输出硬编码策略；Supervisor 将压缩后的失败事实同时传给 Planner 和真正能修代码的 CodingAgent | 先确定信息的消费者，再设计 memory/reflection；不要为了有 Reflection 而 Reflection |
| CodingAgent 只输出 `ModelClass`，ExecutionAgent 无法运行 | 缺少数据入口、训练函数、参数统计、产物协议和配置 schema | 定义 `ModelPlugin + manifest + descriptor` 完整候选包；固定 runner 负责加载、训练和输出 metrics/PSD | 跨 Agent 交接必须是可验证协议，不能依赖隐含约定 |
| 放开代码生成后存在执行风险 | LLM 代码可能路径逃逸、导入危险模块、读取密钥或启动任意命令 | 候选在隔离 worktree 中生成；依次执行 JSON、路径、AST capability、参数预算、descriptor hash 和 smoke-training gate；ExecutionAgent 只能调用注册工具 | LLM 可以提议能力，但能力授予必须由 runtime 决定 |
| 真实 DeepSeek 多次因格式细节在训练前失败 | `manifest.name`、候选目录、entrypoint 等由 Supervisor 已知，却要求模型逐字复制，浪费修复轮次 | 对 Supervisor 拥有的身份元数据做确定性 canonicalization，同时保留路径、AST、预算和 smoke gate | 严格应该用于安全语义，不应用于机器可确定修复的表面格式 |
| 报告看起来完整但可能“漂亮地胡说” | 数字、模型结构和失败原因若没有来源，报告越专业风险越高 | 建立 EvidenceBundle、section-scoped evidence refs 和 numeric fidelity checker；一次 LLM 定向修复后仍失败则生成保守的确定性叙述，并再次走同一 checker | 生成质量与事实忠实度是两件事；失败降级不能绕过原验证器 |
| MultiAgent 自由生成模型的实际性能不稳定 | 开放探索能展示能力，但弱模型可能远差于已有通信先验 | 保留双轨入口：开放 Multi-Agent 探索新结构；受控搜索选择成熟模型白名单，并分别锁定允许模型与可调字段 | 生产系统不应把所有请求都押在开放生成上，要允许探索与稳定路径共存 |
| Web 里计划行被画成空实验结果 | 前端把 `plan_generated.experiments` 当 observation，出现空白 NMSE/参数列，统计失真 | 明确 proposal 与 observation 事件契约；只有 execution/final-evaluation 事件进入结果表，并增加运行级聚合统计 | 可观测性不是多打印日志，而是每类事件语义稳定、来源明确 |
| 早期 benchmark 把不同能力混成一个结论 | 算法 NMSE、Planner 决策和控制面可靠性互相受随机性干扰，无法归因 | 拆成 Agent behavior、Search comparison、Runtime stress 三层；同模型、同 seed、同 trial budget 做消融并保留原始结果和修正 provenance | 评测先回答“想证明什么”，再选择指标；不能用一个总分替代因果分析 |

### 21.4 最值得讲的三次真实故障

**故障一：Planner 明明看见错误，Coding 下一轮仍重复。**

排查后发现 history 只进入 Planner prompt，没有沿结构化 handoff 进入 CodingTask。修复不是增加一段更长的全局 prompt，而是把 prior outcomes 压缩为 round、candidate、status、metrics 和 failure facts，再发送给能够采取行动的角色。这个案例可以用于回答“你怎样设计跨 Agent 上下文”和“怎样控制 token”。

**故障二：CodingAgent 连续失败，但训练根本没有开始。**

根因并非模型不会写网络，而是候选名、manifest 名和目录等重复元数据存在轻微不一致。系统原先把格式一致性与安全性混在同一个严格 parser 中。修复后由 Supervisor canonicalize 自己拥有的字段，危险导入、越界路径、参数超限和 smoke 失败仍严格拒绝。真实最小回归中，DeepSeek 第一次 Coding 就通过，生成 162 参数插件并由 ExecutionAgent 完成运行。

**故障三：WritingAgent 导致已完成实验整体失败。**

真实报告中模型会引用不存在的 evidence ID，或在某一节写入没有被该节证据支持的数字。第一步把 fidelity errors 反馈给 WritingAgent 修复；第二次仍失败时，不降低 checker 标准，而由程序生成不引入未知数字的保底叙述，再交给同一 checker。结果是报告质量问题被降级和记录，训练成果不会丢失，最终 terminal 仍然唯一且可解释。

### 21.5 可以量化的结果，以及它们分别证明什么

| 证据 | 结果 | 只证明什么 |
| --- | --- | --- |
| 10-case 前后版本对照 | target hit `50% -> 90%`；Planner 合法率 `15% -> 92.6%`；最佳 NMSE `-37.42 -> -42.43 dB` | 固定项目协议下，Domain 上下文、输出契约和 timeout 传递修复有效 |
| 18 项 Agent 行为集 | DeepSeek pass@1 `77.8% -> 94.4%`，pass@3 `100%` | 同 ToolSpec 和评分器下，停止、去重、坏 JSON 事实化和初始证据注入有效 |
| 3 seeds 固定预算搜索消融 | Direct target hit `33.3%`；History `43.3%`；完整 Priors `53.3%` | 知识与历史提高命中频率；尚不能证明最终 best 有显著增益 |
| 运行时压力测试 | 并发 8、300 请求、15% 故障注入；重复执行和事件丢失均为 0，唯一终态一致率和注入故障恢复率均为 100% | 本地单进程 SQLite 控制面的可靠性基线，不是分布式 SLA |
| 真实 3x3 DeepSeek run | 搜索候选 `8/9` 完成，最佳 `-23.0778 dB / 24 params` 并独立复现 | MultiAgent 能跨轮生成、失败恢复和终评；没有证明算法达到 `-41 dB` |
| 工程回归 | `508/508` tests passed | 当前代码契约未发生已覆盖范围内的回归，不代表真实 LLM 永不失败 |

### 21.6 STAR 讲法

**S（背景）**：非线性拟合实验需要反复改结构、调参、跑训练和整理 PSD/NMSE；单纯让 LLM 生成配置无法保证代码可执行、迭代有依据和报告可信。

**T（任务）**：设计一个能够自主提出实验、生成新模型、受控执行、根据失败修正并交付可核验报告的 Agent Harness，同时限制参数量、epoch、时间和代码能力。

**A（行动）**：我用结构化 handoff 和 Supervisor 串联四个 Agent；将执行收敛到 ToolRegistry；为生成代码增加隔离 worktree、AST/路径/预算/smoke gate；把 Reflection 改为事实提取并定向传给决策消费者；为报告建立 evidence registry 与 fidelity checker；最后拆分三层 benchmark，并用真实 DeepSeek、固定预算消融和故障注入验证。

**R（结果）**：固定 10-case 协议下目标命中率提高 40 个百分点，Planner 合法率提高 77.6 个百分点；真实行为评测 pass@1 达到 94.4%、pass@3 达到 100%；本地压力测试保持零重复执行和零事件丢失；完整回归 508 项通过。对于没有达到的 `-41 dB`，我保留了失败证据并引入受控模型搜索，而没有把 Harness 成功偷换成算法 SOTA。

### 21.7 面试官可能追问什么

**为什么不用一个 Agent 加很多工具？** 角色拆分不是为了显得复杂，而是为了建立最小权限和清晰交接。Coding 可以写候选包但不能任意执行；Execution 只能调用注册工具；Writing 只读证据。简单任务仍可走 Fixed Workflow 或受控搜索，不强制 MultiAgent。

**Reflection 为什么不用纯 LLM？** LLM 适合从干净 observation 中归纳失败事实，但事实 schema、数值提取、权限判断和状态写入应由程序校验。当前设计是 LLM 推理加确定性约束，而不是几个 `if` 替代推理，也不是把原始日志全部塞回 prompt。

**Memory 与 Reflection 有什么区别？** Reflection 是本轮 observation 到事实的转换；Memory 是跨轮或跨 run 的持久化与检索。Memory 按 domain、dataset hash、model family 隔离，并带 provenance/confidence；无效或过期记忆不能进入 Planner context。

**为什么需要受控搜索？** 自由 CodingAgent 的价值是探索未知结构，但真实 3x3 结果显示算法质量不稳定。受控搜索复用同一 Planner Loop、训练、Reflection 和报告链路，只把设计空间限制在成熟模型与用户开放字段内，适合要求稳定结果的场景。

**这个项目还有什么不足？** 当前隔离主要是子进程和 worktree，不是容器或微虚拟机；SQLite 压测只代表单机控制面；知识增益对最终 best 尚无显著证据；开放 Coding 还需要更大的固定任务集统计 pass@1/pass@3；当前只有一个 nonlinear-modeling domain。主动说明这些边界，比声称“已经量产级”更可信。

### 21.8 一句话收尾

> 这个项目真正的贡献不是让 LLM 多跑了几次神经网络，而是把不稳定的模型推理放进了一个有协议、有权限、有反馈、有证据、可降级、可评测的实验运行时里，并且用真实失败推动每一层设计。

## 22. v4.4.1：为什么 Web Multi-Agent 一直没有结果

真实 UI run `ui-multi-1786683942603` 生成了六份 Coding trace，但每个候选的三次响应都是空内容哈希，插件和训练都没有开始。原因是 DeepSeek V4 默认启用 thinking，而 Coding 的结构化调用只读取最终 `content`；在输出预算主要消耗于 reasoning 时，最终 JSON 可能为空。修复后，`deepseek-v4-flash` 和 `deepseek-v4-pro` 的 JSON Agent 请求显式发送 `thinking.type=disabled`，SDK 与手写兼容客户端保持同一行为。

第二个问题由真实 `1 x 1` SSE 复现：请求明确要求每轮一个实验，但 `_idea_plan()` 的文字和 JSON 示例始终写死三个候选，模型正确遵循了错误的 prompt，随后又被 PlanGate 以候选数不等于一拒绝。修复不是放宽 gate，而是根据 `experiments_per_round` 动态生成候选 contract 和 DAG。Web 同时开放轮次、每轮实验数和独立终评开关，默认 `1 x 1`，需要批量探索时再改为 `3 x 3`。

修复后通过同一个 Web `/multi-agent/{run_id}/events` 接口真实调用 `deepseek-v4-flash`：七个阶段全部 `completed`，Coding `1/1` 通过，候选 `mlp_tanh_16_8` 在第二次尝试通过 gate，搜索与独立终评均得到 `-21.0804 dB / 266 params`，HTML/PDF 报告可访问。完整回归为 `511/511`。

面试时可以这样总结：

> 这次故障不是训练算法问题，而是控制面同时存在模型推理模式和实验预算契约不一致。我先从六份空响应 trace 定位到 V4 thinking，再通过真实 1 x 1 SSE 找到 prompt 写死三候选。最终保持 PlanGate 严格，只在请求源头关闭结构化任务的 thinking 并动态生成 contract；修复后用默认 V4 完成 Coding、训练、独立终评和报告全链路。

## 23. 多轮真实 API 诊断：为什么能收口但结果仍差

### 23.1 固定连接的 3 x 3 诊断结果

运行 `codex-diagnose-3x3-20260815` 使用 `deepseek-v4-flash`，关闭知识注入以单独检查 Multi-Agent runtime，配置为三轮、每轮三个候选、目标 `-41 dB`、参数上限 4000，并执行独立终评。SSE 连接一直保持到 terminal，约 11 分钟后完整收口。

| 轮次 | Coding 通过 | 有效 NMSE / dB | 当轮最佳 |
| --- | ---: | --- | ---: |
| Round 1 | 2/3 | MLP `-17.52`；PolyNet `-26.28` | `-26.28` |
| Round 2 | 3/3 | PolyNetV2 `-27.97`；MLPv2 `-26.57`；FourierMLPv2 `-22.03` | `-27.97` |
| Round 3 | 2/3 | PolyNetV3 `-25.28`；FourierMLPv3 `-14.15` | `-25.28` |
| Final | completed | PolyNetV2 `-27.97 / 202 params` | `-27.97` |

累计 Coding/Execution 成功 `7/9`，终评与 Writing 均完成，terminal 为 `completed`。三次 Plan 调用、十五次 Coding 调用和一次 Writing 调用总计约 74.5k token，记录成本约 `$0.053`。因此当前准确结论不是“Multi-Agent 完全跑不通”，而是“运行时能完成，但开放代码生成通过率约 78%，且算法质量离目标较远”。

### 23.2 失败集中在哪里

FourierMLP 三次尝试依次出现矩阵形状错误、构造函数缺少 config、参数量报告与验证估计不一致。PolyNet 前两次出现 descriptor schema 错误和未定义变量，第三次通过。ResMLP 三次都属于 residual/broadcast 维度不一致。失败呈现两个簇：

1. **插件契约与计量口径**：config schema、构造函数、parameter count；
2. **张量形状推理**：Fourier 特征维度、residual projection、输入输出通道。

失败不是同一个错误机械重复。LLM 往往已经修复上一项，却在第三次暴露下一项，固定三次尝试刚好耗尽。因此后续应优先把 gate 错误改成带阶段、expected、actual 和相关 contract 的结构化 FailureSpec，并评测 Coding pass@1/pass@4；只把重试次数无限增大既浪费 token，也不能解决形状推理质量。

### 23.3 Reflection 是否真正生效

生效。第二轮 Idea/Plan 的 input refs 包含第一轮三个 experiment facts 和 best fact；第三轮包含前两轮全部完成/失败/best facts。Planner 也据此完成了 `PolyNet -> PolyNetV2 -> PolyNetV3`、失败 Fourier 修复和 residual 探索。第二轮最佳比第一轮改善约 `1.69 dB`，说明反馈链路有因果作用。

但 Reflection 只能提供事实，不能自动补足领域知识。第三轮把 polynomial degree 从 5 增到 7 后反而退化，Fourier 扩展也退化，说明 Planner 进入局部试错平台期。它没有凭空重建项目中经过验证的 complex least-squares、memory polynomial 或 LUT/spline 实现。

### 23.4 为什么历史受控搜索能到约 -42 dB，而开放 Multi-Agent 只有 -28 dB

两者不能直接视为同一种算法能力。受控搜索调用仓库中成熟、调试过的模型实现，并在白名单参数空间里优化；开放 Multi-Agent 只拿到文字先验，必须从零生成完整插件、训练逻辑和网络维度。知识文档能告诉它“complex memory polynomial、LUT/spline 值得尝试”，却没有把成熟实现本身交给 CodingAgent，因此同名方案也可能只是质量较差的重新实现。

合理的下一阶段不是删除开放 Multi-Agent，而是建立三候选组合：一条经过验证的 anchor baseline、一条基于 best fact 的受控变体、一条真正开放的新架构。这样每轮既保留探索能力，也有稳定性能下界，并能直接测量 LLM 新方案相对 anchor 的增益。

### 23.5 截图中的 10 x 5 为什么在第二轮附近停止

用户 run `ui-multi-1786778689604` 实际完成了前两轮 10 个 Coding 候选，其中 8 个通过；第一轮最佳 `-23.48 dB`，第二轮最佳 `-28.14 dB`。之后没有继续产生第三轮文件。

没有持久化的父级 terminal，无法把停止原因当作已证实事实。但固定 3 x 3 实测 9 个候选消耗约 74.5k token，平均约 8.3k token/候选；按同一量级估算，50 个候选约需 410k token。截图预算只有 100k，理论容量约 12 个候选，与在 10 个候选后停止高度一致。因此首要怀疑是 token budget exceeded，而不是轮次循环失效。Web 后续应显示基于轮次、候选数和历史均值的预算预估，并持久化 terminal 原因，刷新后仍可诊断。

### 23.6 当前结论与后续优先级

1. 已解决 V4 空正文和候选数量写死问题；3 x 3 主链能够完整收口。
2. Coding 可靠性下一步测 pass@1/pass@4，并增强 FailureSpec 的 expected/actual/phase 信息。
3. 算法质量下一步加入 anchor baseline + controlled mutation + open exploration 三候选策略。
4. 控制面下一步增加 token 预算预估、terminal/result 持久化和断线后的运行状态恢复。
5. 不应直接跑 10 x 5。先用 3 x 3 验证策略收益，再依据实测约 8.3k token/候选配置预算。

面试表达：

> 我没有把“Agent 流程完成”和“算法效果好”混为一谈。真实 3 x 3 中系统以 7/9 的候选成功率完成三轮和独立终评，证明 Supervisor、跨轮 facts、Coding 修复、Execution 与 Writing 能闭环；但最佳只有 -27.97 dB。进一步分析发现，工程失败集中在插件契约和张量维度，算法上则陷入局部架构变体。于是下一步不是盲目增加轮次，而是增强结构化失败反馈，并用成熟 anchor、受控变体和开放探索组成可比较的候选集。

## 24. v4.5.0：混合 Multi-Agent 达到 -40 dB

### 24.1 为什么不能只增加开放搜索轮次

上一节的真实 3 x 3 运行已经证明 Supervisor 和跨轮事实链能够收口，但最佳只有 `-27.97 dB`。根因是开放 CodingAgent 必须从零重写特征工程、模型、训练和绘图代码，而历史 `-40~-42 dB` 结果来自经过长期调试的 complex-MP 特征与成熟训练实现。继续增加开放候选只会扩大 token 和训练成本，不能保证跨越实现质量差距。

v4.5.0 将候选分成两类：

1. `registered_model`：Supervisor 注入固定名称的、带历史指标证据的模型 profile；Coding 阶段执行 schema、参数量和 epoch 预算校验，不伪造“新生成模型”；Execution 仍只能调用注册的 `generate_config` 与 `run_training` 工具。
2. `generated_plugin`：Idea/Plan 与 CodingAgent 自由提出并实现新架构，继续经过路径、AST、插件契约、参数预算和 smoke-training gate。

两类候选进入同一个 Execution、事实提取、全局排序、最终独立复评和 Writing 链路。注册 profile 只接受固定名称，不接受任意源码或路径，因此没有把安全边界退化为 shell 执行。

### 24.2 真实 DeepSeek 运行

运行 ID 为 `codex-multiagent-40db-20260815`，使用 `deepseek-v4-flash`，配置为 `1 round x 3 candidates + final evaluation`，目标 `NMSE <= -40 dB`。知识库正文未发送给外部 API；模型只收到实验目标、结构化计划契约、固定锚点参数和本轮运行事实。

| 候选 | 来源 | Coding gate | NMSE / dB | 参数量 | 目标 |
| --- | --- | ---: | ---: | ---: | --- |
| `tiny_mlp` | 注册锚点 | PASS | **-40.5434** | 7922 | PASS |
| `volterra_nn` | CodingAgent 生成 | PASS | -10.0993 | 3906 | MISS |
| `gru_nl` | CodingAgent 生成 | PASS | -25.0672 | 2466 | MISS |
| `tiny_mlp-final` | 独立复评 | completed | **-40.5434** | 7922 | PASS |

锚点使用 causal complex-MP 特征，`memory_depth=15`、`mp_order_count=3`、单隐藏层 `80`、ReLU、Adam、`1500 epochs`、`seed=42`。输入 No-DPD 基线为 `-21.8258 dB`，改善量为 `18.7176 dB`。最终评测重新生成配置并再次训练，而不是复制首轮 metrics；配置、resolved config、模型、PSD、summary 与 metrics 均保存在对应 run evidence 目录。

三个候选全部完成，说明本轮 Coding 可执行率是 `3/3`；但只有锚点达标，目标命中率是 `1/3`。这两个指标必须同时报告：前者衡量 Harness 工程可靠性，后者衡量候选算法质量。

### 24.3 这次新增了哪些工程能力

- Plan contract 显式区分 `registered_model` 与 `generated_plugin`，首轮由 Supervisor 注入可追溯锚点，其余候选保持开放探索。
- 注册锚点 Coding 阶段复用现有 `validate_planned_overrides` 与参数估计，不调用 LLM 重写成熟代码。
- 注册锚点 Execution 严格经过 ToolRegistry 中的 `generate_config -> run_training`，并把配置与训练 artifact 发布到统一 evidence 目录。
- 注册模型补充真实 `ModelDescriptor`，报告可以画出 complex-MP features、Dense+ReLU 与 complex output，而不是显示 `Descriptor unavailable`。
- 报告复现命令根据实际 round、每轮候选数和 final-evaluation 动态生成，不再写死为 3 x 3。
- v4.5.0 修改后完整离线回归为 `516/516`；真实 API run 的 terminal 为 `completed`。

### 24.4 如何在面试中解释

> 我先用真实 3 x 3 证明开放 Multi-Agent 能闭环，但最佳只有 -27.97 dB。分析后发现这不是 Reflection 没传回去，而是 LLM 从零实现的算法质量和成熟通信模型存在明显差距。我没有用更多轮次掩盖问题，而是设计了混合候选策略：一个 trace-backed 注册锚点保证性能下界，两个开放候选衡量探索增益；它们共享同一执行、事实、终评和报告链。真实 DeepSeek 1 x 3 中三个候选全部跑通，锚点搜索与独立复评都达到 -40.5434 dB，而开放候选只有 -10.10 和 -25.07 dB。这个结果既证明系统能稳定交付，也诚实暴露了 CodingAgent 的算法质量上限。

需要主动说明：本次 `-40.5434 dB` 来自 LLM 选择和执行经过验证的 profile，不是 LLM 从零发明的新网络。Agent 的贡献是把稳定基线、开放探索、执行隔离、独立复评和证据交付统一进一条可审计链路。

## 25. v4.6.0：先验、失败回滚、人工审核与节点式控制台

### 25.1 为什么四个 Agent 不能只看自己的当前任务

多 Agent 不等于把一个长 prompt 拆成四段。每个角色需要不同的最小充分上下文：PlanAgent 第一轮读取带来源和已知指标的 historical priors，后续读取计划校验失败、人工驳回和执行事实；CodingAgent 读取 hypothesis、候选 config、设计空间、参数预算、历史候选指标和失败事实；ExecutionAgent 读取 goal、hypothesis、历史最优 metric 和经过 gate 的执行描述；WritingAgent 读取最终评测、每轮证据、模型用量与成本摘要。Supervisor 只传结构化摘要，不传播原始 prompt、密钥或不受控源码，从而同时控制 token 和权限边界。

此前 batch PlanGate 校验失败会直接收口为 invalid plan，PlanAgent 看不到自己的失败。v4.6.0 把校验错误变成 `plan_failure_facts`，在 `max_replans` 内重新路由到 Idea/Plan；新计划必须基于这些事实修正。历史先验也不再只存在于独立搜索器，而是在第 1 轮作为 `prior:<id>` evidence 注入，并由 citation allowlist 约束引用。

### 25.2 为什么审核应位于角色边界

审核开关分为 `auto` 和 `review`。Auto 模式没有额外阻塞；Review 模式在 Idea/Plan 输出、Coding 输出、Execution 输入和 Writing 输出处创建待审核项，展示角色、阶段、裁剪后的输入输出、继续执行原因与风险。批准后继续当前链路；驳回必须填写原因，该原因会转成 `human_rejected` 事实并回到 PlanAgent，而不是把一次人工否决当成无解释的终态。

实现上由线程安全的 `ApprovalController` 管理 pending/decision，Web 通过 `/approvals/{session_id}` 轮询，并向 decision endpoint 提交批准或驳回。审核 payload 使用字段 allowlist，明确排除 API key、原始 source 和内部 worker state。审核超时、最大重规划次数与 token/cost 预算仍由运行时控制，因此 Human-in-the-loop 没有绕过原有安全边界。

### 25.3 节点式 UI 如何映射真实运行

节点图不是静态演示动画。四个模式是可点击起点，Multi-Agent 的四张角色卡片消费与 Timeline 相同的 SSE：未运行、运行中、待审核、完成、失败和驳回分别映射到不同状态；曲线连接按阶段点亮。每个角色事件由服务端补充端到端墙钟 `latency_ms`，并汇总该角色 `model_usage` 的 `cost_usd`。点击卡片仍进入统一 Inspector 查看输入引用、输出引用、failure facts 和 provenance；Writing 节点从 `report:` 引用生成可下载的 HTML/PDF 链接。

默认产品入口改为 DeepSeek API，避免用户以为 UI 正在调用 LLM、实际却跑离线 FakeClient；测试和演示仍可显式选择 fake/simulated 保持可重复性。视觉验收同时检查桌面与窄屏无页面级横向溢出；节点画布在窄屏内部滚动，不挤压参数面板和事件 Inspector。

### 25.4 面试表达

> 我发现 Multi-Agent 初始轮没有利用项目历史，计划校验失败又直接终止，导致角色数量增加了但决策质量没有形成闭环。我把可验证历史候选作为带 citation 的 prior evidence 注入第一轮，把 PlanGate、执行失败和人工驳回统一成结构化事实，在有界预算内回传 PlanAgent。不同角色只拿到完成职责所需的上下文。为了让链路既能自动跑也能受控上线，我在四个角色边界增加 Auto/Review 审核门，并把驳回理由继续送回规划，而不是直接结束。Web 端使用同一 SSE 构建节点图，展示每个角色的输入输出、状态、耗时、费用和最终报告，因此页面不是另写一套演示状态，而是运行时的可观测投影。

## 26. v4.7.0：多轮证据契约与可观测 LangGraph

### 26.1 为什么 round 大于等于 2 会稳定失败

问题不在循环次数，而在证据 ID 的契约不一致。Planner 上下文把历史先验的真实 ID 定义为 `prior:exp016`，但展示字段 citation 使用 `historical-prior:exp016`。真实 DeepSeek 有时复制展示字段；第一轮 Plan 校验因此报 unknown citation。进入第二轮时，Planner 又会把已验证 prior 写入 `based_on_fact_refs`，而旧 PlanGate 只认可上一轮实验产生的 `fact:*`，于是合法先验再次被判 unknown fact ref。表面现象是“第二轮必败”，实质是 producer、prompt 和 validator 对同一证据使用了不同命名空间。

修复遵循最小信任原则：运行时只在别名对应目标已存在于本轮 allowlist 时，将 `historical-prior:*` 规范化为 `prior:*`；PlanGate 只额外接纳 PlannerContext 中种类为 `prior` 或 `memory` 的已验证 evidence。任意新造 ID、未知知识引用和未登记 fact 仍然拒绝，不能为了提高通过率放松证据门。

### 26.2 真实回归证明了什么

真实 run `verify-round2-fixed-20260822` 使用 DeepSeek V4 Flash，配置为 `2 rounds × 1 experiment`、候选训练最多 1 epoch。第一轮选择已验证 `complex_lstsq`，得到 `-37.4875 dB / 3980 params`；第二轮 Idea/Plan 的 input refs 同时包含第一轮 completed/best facts、历史 priors、Knowledge 和新写入的 episodic memory。第二轮 PlanGate、Coding 和 Execution 全部通过，Writing 生成 HTML/PDF，terminal 为 `completed`。

该回归只证明多轮证据回传、校验和终态正确。第二轮开放候选因只训练 1 epoch，NMSE 很差，不能作为算法性能结论。流程正确性用低成本回归验证，模型性能仍应使用足够 epoch、固定数据切分和独立终评验证。

### 26.3 UI 为什么要画三种线和多个回路

一条普通箭头无法同时表达“谁接下来执行”和“什么证据被交付”。v4.7.0 将端口分为 control、artifact 和 feedback：control 决定状态机推进，artifact 表示 plan/code/metrics/report 产物，feedback 表示 PlanGate、Coding 或 Execution 的失败事实回到 Idea/Plan。每种运行模式有独立图；Multi-Agent 图映射真实 LangGraph 分支。节点与连线直接消费 SSE，执行中流动高亮、完成后保留耗时和费用，点击 Writing/Result 可查看报告路径和下载入口。

### 26.4 面试表达

> 我遇到过一个很典型的 Agent 工程问题：round 大于等于 2 时 Planner 稳定失败。最初看起来像 LangGraph 循环错误，但我用真实 SSE trace 隔离后发现，是检索上下文、LLM 输出和 PlanGate 对证据 ID 的命名空间约定不一致。我没有直接放宽校验，而是只规范化 allowlist 内的已验证 prior 别名，并让 Gate 显式接纳 typed prior/memory。真实 DeepSeek 两轮回归中，第二轮成功消费第一轮 facts、历史先验和 episodic memory，最终生成 PDF 并正常收口。随后我把控制流、产物流和失败反馈流分别映射到节点图，让页面能够解释系统为什么走某条回路，而不只是显示一串日志。

## 27. v4.8.0：有状态节点投影与可恢复 UI

### 27.1 为什么切换模式会丢失高亮

旧实现把 `running / complete / active` 直接写在当前 DOM class 上。`setView()` 切换模式时会重新生成整张图，旧 DOM 被销毁，节点和连线状态也随之消失。更隐蔽的问题是，受控搜索、Agent Planner 和 Fixed Workflow 的事件路由依赖当前正在显示的 `graphMode`：用户一旦切到别页，后台事件即使继续到达，也可能被错误模式忽略。

v4.8.0 增加按模式隔离的 `graphSnapshots`。每份快照保存节点状态、连线状态、当前角色、耗时、费用和报告路径。事件处理先更新快照，再由 `applyGraphSnapshot()` 投影到当前 DOM。切换页面只是重新渲染并恢复快照；如果后台还在推进，返回时看到的是更晚的新状态，而不是旧状态或全 Pending。

### 27.2 为什么以前不是所有卡片和线都会亮

旧实现只有 Multi-Agent 在发起请求时显式点亮首节点，其他三种模式必须等第一条 SSE 才可能更新；部分阶段只完成上一节点，却没有把下一条边设为 active。v4.8.0 将 URL 明确映射为四种 `runMode`，请求发出后统一完成 Start、点亮首条边并启动首节点。后续事件边界同时完成上一步、激活传输边并启动下一步。

例如受控搜索的真实映射是：

`plan_generated → Planner DONE → planner-guard ACTIVE → Guard RUNNING`

`experiment_start → Guard DONE → guard-training ACTIVE → Train RUNNING`

`experiment_end → Train DONE → training-facts ACTIVE → Facts RUNNING`

`reflection → Facts DONE → facts-planner ACTIVE → Planner RUNNING`

### 27.3 端口、产物和动画如何表达真实语义

节点图借鉴 PaperStorm 的双层语义：控制线表示下一个执行者，产物线表示实际 handoff 文件，反馈线表示失败事实回到规划。图上直接标出 `plan.json`、`plugin.py`、`metrics.json + psd.png`、`reflection_facts.json` 和 `report.pdf`，避免只看到箭头却不知道传递了什么。

运行边框不再使用伪元素闪烁，而是在每张卡片内放置独立 SVG outline，通过 `stroke-dashoffset` 让高亮段沿四周连续移动。连线同样使用 dash offset 表示正在传输；节点完成后变为稳定绿色，失败和拒绝保持红色证据态。

### 27.4 面试表达

> 我把 Web UI 定义成 runtime 的状态投影，而不是一套独立动画。最初节点状态只存在 DOM，切换模式就丢失，而且后台事件依赖当前页面，导致流程实际在跑但卡片不亮。我引入按模式隔离的 graph snapshot，让 SSE 先更新状态模型，再投影到 DOM；同时把每个事件边界拆成“完成上一节点、激活传输边、启动下一节点”。因此模式切换、后台推进和反馈回路都能保持一致。端口还标注实际 JSON、Python、Metrics 和 PDF handoff，页面可以直接解释系统在每一步传了什么。

### 27.5 验收证据

- 17 项 Web UI 定向回归通过；完整套件 550 项通过；
- Edge 浏览器验证四种模式均渲染独立节点图，无控制台错误和页面级横向溢出；
- 真实受控搜索 SSE 验证 Planner、Guard、Training 及相邻连线按事件推进；
- 切换到其他模式后返回，已完成和正在执行的状态继续保留，后台进展不会回退；
- 运行卡片的 `runningGlow` 与 SVG `nodeOutlineFlow` 动画均实际生效。

## 28. v4.9.0：领域驱动、执行沙箱与可恢复 HITL

### 28.1 为什么只有 DomainPlugin 还不够

旧代码虽然能选择 domain，但 Multi-Agent Runtime 的 prompt、候选类型、最优值比较、记忆事实和报告仍写死 `nmse_db`、`ModelPlugin` 与 `psd.png`。这会造成危险的“假泛化”：界面显示 synthetic，底层却仍按通信模型执行。v4.9.0 增加不可变 `DomainContract` 和 fail-closed `DomainRegistry`，由 contract 统一提供 objective、direction、target、artifacts、observations 与 capability。Supervisor 使用 objective 决定 minimize/maximize；Planner 使用本域 design space；Execution 只加载本域 ToolRegistry；Memory namespace 使用 canonical domain ID 与 dataset hash；非 PSD 领域使用通用证据报告。

受控领域的 Coding 节点不生成源码，而是把 Planner 候选物化为 `domain_config` 并调用本域 validator。只有声明 `model_plugin` 能力的领域才能进入开放 Coding。这个区分把“用户只调参数”和“LLM 写可执行代码”分成不同风险等级，不会为了扩展 domain 而迫使用户提供完整 train/eval/plot 实现。

### 28.2 Sandbox 的诚实边界

AST、路径 gate 和 worktree 能减少误操作，但不是恶意 Python 的 OS 安全边界。v4.9.0 把执行抽象为 backend：LocalProcessBackend 明确标注 `trusted_local/security_boundary=false`；DockerExecutionBackend 使用 network none、read-only root、non-root user、cap-drop、no-new-privileges、CPU/memory/PID/tmpfs/timeout 限制，并只给本次 run 的 output 子目录写权限。`research_sandbox` 必须选择 Docker，不能静默回退 local。

进程取消不再扫描所有 Python。每个 backend 在启动后把 process/container owner 注册到 `ProcessRegistry(run_id)`，完成、失败和超时都在 finally 清理。取消只终止精确 owner，grace period 后才升级 hard kill，并返回 PID 或 container name 证据。

### 28.3 Checkpoint 与持久 HITL 怎样配合

只把审批窗口放在内存里，服务重启后 pending review 就消失；只保存 checkpoint 而不保存审批，又会恢复到一个永远等不到决定的节点。现在 approval 与 graph state 分别写入 SQLite：approval 使用原子状态转换和稳定 approval ID，payload 在入库前经过 allowlist、secret redaction 与大小限制；LangGraph 使用稳定 `thread_id=run_id`。恢复时，已完成 thread 直接返回 terminal，未完成 thread 以 `None` 输入从 checkpoint 的 next node 继续，避免重复训练和重复收费。

### 28.4 如何在面试中表达

> 我发现项目的 domain 选择最初只是接口层泛化，Multi-Agent 内部仍把 NMSE、PSD 和模型插件写死。我引入类型化 DomainContract 和 fail-closed Registry，让指标方向、artifact、prompt、工具、记忆 namespace 与报告都从 resolved domain 派生；受控领域只产生经过 validator 的 config，不调用 Coding LLM。另一方面，我把候选执行从子进程升级为可替换 backend：可信测试可用 local，开放研究代码必须进入无网络、只读、非 root 且有资源限制的 Docker。最后用 SQLite approval 与 LangGraph checkpoint 解决服务重启后的人工审核恢复，稳定 thread ID 保证已完成的训练和报告不会重复执行。这样我解决的不是某个模型分数，而是“新领域怎样低成本接入、开放代码怎样隔离、长流程怎样恢复”三个运行时问题。

### 28.5 验收证据与限制

- 最终完整离线回归为 `594 tests, OK, skipped=1`：593 项通过，唯一跳过项是本机无 Docker 时的真实容器 integration；
- Domain、backend、process ownership、checkpoint、persistent approval、reproducibility 与 server 定向测试均通过；
- workflow YAML 已完成本地解析，真实 API workflow 未触发，因此没有产生外部费用；
- 本机未安装 Docker，真实容器 integration test 未执行，当前只验证了 Docker policy command 和 fail-closed backend 选择；
- SQLite 结论仅代表单机恢复与并发状态转换，不宣称分布式高可用；生产多副本仍应使用 Postgres checkpointer/control plane。

### 28.6 Baseline 如何自动拆成 Domain 包

Domain Builder 采用“静态预览、人工确认、显式验证”三段式，而不是收到目录就直接执行。静态阶段从 baseline command 定位 Python 入口，用 AST 提取 `argparse.add_argument` 的字段名、类型、默认值、枚举候选和本次 baseline 值；再追踪显式 `Path(...).write_text/savefig/to_csv/to_json` 写出点，把主指标绑定到 metric artifact。每个事实都记录源码行号，入口文件记录 SHA-256。它不会 import 用户模块，也不会猜测无法静态解析的动态工厂、反射注册或跨进程产物。

人工确认后生成五类机器可读文件：`domain.json` 记录目标与能力，`baseline_manifest.json` 记录命令和源码指纹，`config_schema.json` 约束 Planner 可调字段，`tool_contract.json` 描述 Execution 可调用的工具，`artifact_contract.json` 约束指标和交付物。独立 `verify_domain_baseline()` 才会以 `trusted_local/security_boundary=false` 运行已信任 baseline，检查退出码、主指标类型和必需 artifact；不可信代码必须转 Docker sandbox。

仓库案例 `examples/domain_onboarding/run_demo.py` 自动识别宽度、激活函数、学习率和两个输出路径，生成完整结构包，并在真实运行中读回 `nmse_db=-41.6 dB`、`outputs/metrics.json` 与 `outputs/report.md`。这证明的是 onboarding 数据流和契约校验已跑通，不代表静态分析可以理解任意 Python 工程。
