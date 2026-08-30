# NNAgent Agent 开发岗位面试手册设计

## 1. 目标

为 Agent Harness、Agent Runtime、Multi-Agent 工程岗制作一份中文面试 PDF。文档必须同时满足三项需求：帮助候选人形成可信的项目叙事；支持面试官沿实现细节继续深挖；提供可临场复习的系统设计与故障定位题库。

文档以前者岗位为主、通用 Agent 应用开发能力为辅，只讨论 NNAgent 的 Agent 工程贡献，不把前端和 UI 作为项目亮点。

## 2. 事实与表达边界

所有项目事实分为三类：

1. **已实现**：能够由当前代码、测试、版本提交、运行产物或 benchmark 直接证明，可以使用确定语气。
2. **实验结论**：能够由仓库内协议、原始结果和图表证明，必须同时说明样本规模、provider、预算、目标与评价口径。
3. **后续设计**：属于合理改进方向但尚未实现，只能放入“如果继续建设”或系统设计题回答，不能写入简历 bullet 和 STAR 结果。

文档不得把 scripted/offline benchmark 写成真实 LLM 能力，不得把 trusted-local 执行描述为安全沙箱，不得把动态报告生成归因于 LLM 数值计算，不得声称支持仓库中不存在的协议、模型或部署能力。

## 3. 交付物

- `docs/interview/nnagent-agent-engineering-interview-handbook.md`：可维护的中文内容源。
- `docs/interview/nnagent-agent-engineering-interview-handbook.html`：带目录、分页和打印样式的排版源。
- `docs/interview/NNAgent-Agent开发岗位面试手册.pdf`：最终交付 PDF。
- `docs/interview/assets/`：仅保存本手册新增且无法复用现有正式资产的图表；架构图和 benchmark 图优先直接复用 `docs/assets/`。
- `scripts/render_interview_handbook.py`：确定性地从内容和已存在证据生成 HTML/PDF，便于后续更新。

## 4. 内容结构

### 4.1 阅读导航与事实摘要

- 一页项目名片：定位、目标用户、核心矛盾、系统边界和技术栈。
- 一页证据索引：关键能力对应代码、测试、产物与指标来源。
- 一页阅读路径：5 分钟速览、30 分钟复习、深挖准备三种入口。

### 4.2 项目叙事

- 30 秒、1 分钟、3 分钟三种项目介绍。
- 面试开场时应强调的个人职责，以及不应过度声称的团队/LLM贡献。
- 4–6 条中文简历 bullet 和 3–4 条英文 bullet；每条标注可证明的指标来源。
- 项目核心设计：Domain-driven Multi-Agent、确定性运行时边界、双轨候选、失败事实回传、EvidenceBundle 报告。

### 4.3 Bad Case 与技术演进

使用统一表格描述：现象、根因、定位证据、改进、结果、残余风险。至少覆盖：

- Planner 缺少 domain context 或结构化输出不稳定。
- CodingAgent 生成候选代码失败率高、自由度过大、产物口径漂移。
- Reflection 输出策略但没有形成可复用失败事实，或历史未进入下一轮 Plan。
- Multi-Agent 初始性能缺少 priors，容易低于注册基线。
- 运行失败、超时、取消和进程所有权不完整。
- 仅短期 history 导致跨轮与跨 run 经验无法受控复用。
- benchmark case 少、scripted 与真实 LLM 口径混淆、搜索与终评数据泄漏风险。
- WritingAgent 对动态 Domain 的指标、最优候选和图表解释不足。
- Baseline 接入成本高，用户必须手工理解 DomainPlugin 契约。

### 4.4 难点、STAR 与成就事项

至少提供四个 STAR 故事：

1. CodingAgent 与 ExecutionAgent 的职责收敛及三层审查。
2. 失败事实驱动的有界重规划与 typed memory。
3. DomainRegistry、Baseline 静态拆解与生成域运行适配。
4. 容器化沙箱、checkpoint、持久 HITL、强制取消与唯一终态。

成就事项使用“问题规模—工程决策—证据结果—业务意义”表达，优先选择可量化的合法计划率、目标命中率、最佳验证指标、候选执行成功率、恢复/治理测试结果。若不同 benchmark 口径不一致，分别陈述，禁止拼接成单个百分比。

### 4.5 面试题库

题量为 40 道左右，每题包含：面试意图、推荐回答、仓库证据、追问与易错点。题目分为：

- 项目定位与 Agent 架构：6 题。
- Plan/Coding/Execution/Writing 职责和 Tool Calling：8 题。
- Knowledge、Memory、Reflection 与 Context Engineering：6 题。
- Domain-driven 接入与扩展：5 题。
- Runtime、HITL、checkpoint、并发、取消和沙箱：7 题。
- Evaluation、benchmark、可复现性与报告可信度：5 题。
- 故障定位和开放系统设计：5 题。

故障题统一使用“定义症状和口径 → 缩小层级 → 检查输入/状态/工具/执行/证据 → 最小复现 → 修复 → 回归与监控”的回答框架。设计题统一回答约束、接口、状态机、失败语义、观测指标和验收方法。

## 5. 图形与排版

- A4 纵向，白底科研报告风格，正文 10–11 pt，标题分级明确。
- 使用现有系统定位图、端到端架构图和异步时序图；不使用 UI 截图或演示 GIF。
- 使用现有 benchmark 柱状图、折线图和结果分布图，但图注必须标明协议和数据来源。
- 新增一张“Agent 职责与确定性边界”图和一张“故障定位树”，二者必须由当前实现推导。
- 页眉显示章节，页脚显示页码和“Evidence-backed interview handbook”。
- 长表格必须允许跨页；代码和路径采用等宽字体；避免小字、文字溢出、孤行和空白页。

## 6. 取证方法

取证优先级为：代码与测试 > 原始 JSON/CSV > 版本化实验文档 > README 描述。出现冲突时以当前代码和原始数据为准，并在手册中说明版本差异。

重点检查模块包括：`workflow.py`、agent role 实现、Domain contracts/registry/builder/generated adapter、ToolRegistry/CandidateRegistry、execution backend、sandbox、checkpoint/HITL、memory/knowledge、evaluation protocol、benchmark 与 reporting fidelity。

## 7. 验收标准

1. PDF 不少于 30 页，目标 35–45 页，约 40 道完整问答。
2. 项目介绍、简历 bullet、bad case、STAR、成就事项和题库均存在。
3. 不以 UI/前端作为贡献；架构图中出现 Web/API 仅用于解释系统边界。
4. 所有量化结论能够定位到仓库中的原始证据，且明确 benchmark 口径。
5. 至少包含五张有信息价值的图，其中三张为现有架构图，至少两张为实验或诊断证据图。
6. PDF 可复制搜索中文文本，目录和页码完整，无裁切、重叠、乱码或明显空白页。
7. 使用 PDF 文本抽取和逐页 PNG 渲染做机械检查，并人工查看封面、目录、表格密集页、架构图页和最后一页。
8. 现有未提交文件不得被覆盖或纳入提交。
