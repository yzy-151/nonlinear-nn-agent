# Domain Builder 到 Multi-Agent 操作指导

这份指导只描述 Web 页面上的真实操作。目标是把用户已有的 Baseline 变成可选择、可运行、指标口径明确的实验 Domain。

## 1. 启动

```powershell
python agent.py serve --host 127.0.0.1 --port 8000
```

打开 `http://127.0.0.1:8000/?view=domainbuilder`。真实 Multi-Agent 需要项目根目录的 `.env.local` 中存在 `DEEPSEEK_API_KEY`。

## 2. 一键分解 Baseline

1. 在左侧选择 **Domain Builder**。
2. 填写 Baseline 根目录和可复现命令。路径必须位于当前项目工作区内。
3. 填写主指标。名称必须与 Baseline 产出的 metrics JSON 数字字段完全相同，例如 `nmse_db`、`accuracy` 或 `val_mse`。
4. 选择 `minimize` 或 `maximize`，填写业务目标值。
5. 点击 **一键分解 Baseline**。

页面会展示 Domain ID、入口脚本、主指标、优化方向、目标、可调字段、类型、候选值、源码位置、必需产物、推断来源和警告。

如果主指标写成 `NMSE`，但代码实际写出 `nmse_db`，输入框会显示具体原因，并阻止启用错误契约。路径、命令、目标值和确认人也采用字段级提示。

## 3. 人工确认并启用

确认以下四件事后再继续：

1. **目标是否正确**：到底要降低误差，还是提高准确率。
2. **观察指标是否正确**：主指标必须能从声明的 JSON 产物读取到数字。
3. **优化对象是否正确**：可调字段是允许 Agent 改动的范围；输出路径不会作为研究变量。
4. **产物是否齐全**：报告、metrics 和展示图是否与实际 Baseline 一致。

保持“启用前运行 Baseline”开启，点击 **确认、验证并启用**。该动作依次完成可信本地验证、内容寻址打包和 DomainRegistry 注册。成功后页面显示验证指标、产物、stdout/stderr，并出现 **在 Multi-Agent 中使用这个 Domain**。

## 4. 运行真实 Multi-Agent

1. 点击 **在 Multi-Agent 中使用这个 Domain**。
2. 检查 Domain 摘要卡：主指标、优化方向、执行自由度和可调字段应与刚才确认的契约一致。
3. 设定搜索轮次和每轮实验数。首次验收建议均设为 `1`。
4. 检查目标值。标签会使用当前域的指标名，不会固定显示 NMSE。
5. 保持 API 模式和 Auto 审核，点击 **启动 Multi-Agent**。

生成域默认使用 `controlled` 自由度：PlanAgent 提出结构化配置，Coding 阶段验证候选是否落在审核过的设计空间，ExecutionAgent 调用域注册的 `run_baseline`，WritingAgent 只消费运行证据。它不会把未知实验域强行套进非线性模型插件协议。

## 5. 查看结果

运行图会依次高亮 Idea/Plan、Coding、Execution、Writing。结果区按当前 Domain 的 objective 展示：

- 最优主指标值；
- 优化方向；
- 目标值与是否达标；
- 每个实验的配置、状态、主指标和参数量；
- WritingAgent 报告及 ExecutionAgent 产物路径。

从 `v4.10.0` 开始，用户生成域不再走“仅罗列结果”的降级模板。所有 Domain 都会进入 WritingAgent，但职责严格分开：

- `DomainReportAnalyzer` 按 `minimize/maximize` 确定性选择搜索最优，计算目标差距、基线提升和最终评测差值；
- WritingAgent 读取动态 EvidenceBundle，解释每轮假设、结果、失败和调整，不能自行计算或改写最优值；
- 没有自定义图片的 Domain 也会生成候选对比、best-so-far、各轮最优三张图；
- PSD、混淆矩阵、预测曲线等图片如果出现在 artifact 中，会追加到 Domain 专属产物章节；
- HTML、PDF、原始 JSON 和 PNG 路径都显示在 Writing 节点产物中。

报告中的“搜索最优”和“最终评测”不是同一概念：前者从搜索候选中选择，后者使用选中配置独立复跑。面试或排障时应同时查看两者，不能只引用搜索阶段最好值。

需要排查时，点击对应节点，再查看右侧 Inspector 的 Inputs、Outputs 和 Raw payload。不要仅凭最终标题判断成功；应同时确认 terminal status、主指标和必需 artifacts。

## 6. 常见错误

| 页面提示 | 原因 | 处理 |
| --- | --- | --- |
| 未找到主指标 | 输入名称与 metrics JSON 字段不一致 | 使用完全相同的大小写和下划线名称 |
| Baseline 根目录不在工作区 | 路径越过服务配置的 workspace | 把 Baseline 放入项目目录后重新选择 |
| 缺少必需产物 | 命令成功但未产生契约声明文件 | 修正命令输出参数或 Baseline 写出逻辑 |
| Candidate validation failed | PlanAgent 给出的值不在审核设计空间 | 查看 Coding 节点反馈，调整 choices 或重新规划 |
| Domain 不在下拉框 | 尚未确认启用，或生成包无效 | 回到 Domain Builder 完成验证并刷新目录 |

## 7. v4.9.2 真实 API 验收记录

2026-08-29 使用 Edge 按本文步骤完成了一次真实 DeepSeek API 操作，运行 ID 为 `ui-multi-1787993247487`：

- Domain：`compact-nonlinear-baseline`，来源为 Domain Builder 生成包；
- Objective：`nmse_db / minimize / target=-40.0`；
- 自由度：`controlled`；
- 预算：`1 round x 1 experiment`，包含独立终评；
- PlanAgent 候选：`activation=tanh, learning_rate=0.01, width=8`；
- 搜索与终评：`nmse_db=-40.3`，均命中目标；
- Coding Gate：`1/1` 通过，运行失败数为 `0`；
- API 成本：约 `$0.000755`；
- 报告：`reports/ui-multi-1787993247487/task-report/` 下的 HTML、JSON 和 PDF。

本记录证明的是当前仓库示例 Baseline 的端到端链路可用，不代表其他用户代码无需适配即可达到同样指标。
