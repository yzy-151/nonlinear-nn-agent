# Domain Builder UI 与架构图设计

## 目标

让用户在 Operations Console 中提交 baseline 目录、运行命令、主指标和优化方向，看到系统静态拆解得到的配置字段、工具、指标与产物，人工确认后生成结构化 Domain 包，并可显式运行可信 baseline 做验证。同时更新项目概览图、工程详细图和异步时序图，使 README 与 v4.9.0 的实际实现一致。

## 产品流程

Domain Builder 作为第五种运行模式进入现有节点式控制台。流程固定为 `Baseline -> Static Analysis -> Contract Review -> Confirm Package -> Optional Verification`。Preview 仅通过 AST 读取入口、`argparse`、路径绑定和写出点，不 import、不执行；Confirm 写入内容寻址的 Domain 包；Verify 单独标记为 `trusted_local/security_boundary=false`，只允许用户主动点击。

Preview 结果分四组展示：可调配置字段、Objective/metric、Tool contract、Required artifacts。每项展示值、来源文件和行号；warnings 单独显示。确认后展示包路径和六个文件，支持直接打开 artifact。验证后展示退出状态、耗时、主指标和已核验产物。

## API

- `POST /domains/drafts`：返回 contract、analysis、warnings，不执行 baseline。
- `POST /domains/drafts/confirm`：返回 package path、文件清单和 contract。
- `POST /domains/drafts/verify`：显式执行已审核 baseline，返回 backend、安全边界、metrics、artifacts、stdout/stderr 摘要。
- `GET /artifacts/{path}`：复用现有受限 artifact 服务打开生成文件，不允许越界路径。

## 前端

保留现有原生 HTML/CSS/JavaScript，避免引入构建链。Domain Builder 使用独立节点图和右侧 Inspector；节点状态由请求阶段驱动并保存在 `graphSnapshots.domain-builder`，切换模式后不丢失。表单默认填入仓库自带可运行案例，便于面试现场一键演示。

## 图与 README

- 更新 `nonlinear-agent-executive.drawio`：突出 Domain onboarding、Multi-Agent、Sandbox、Checkpoint 与 Evidence 五层能力。
- 更新 `nonlinear-agent-system.drawio`：加入 DomainContract/Registry、Builder 五阶段、受控与开放执行分支、持久 HITL。
- 新增 `nonlinear-agent-async-sequence.drawio`：展示 Web、FastAPI、Builder、Reviewer、Registry、LangGraph、Execution backend、SQLite 与 Writing 的异步消息时序。
- 三张图均导出 SVG/PNG；README 首屏引用新概览图和 Domain Builder 截图，删除 v4.7/v4.8 的重复旧 UI 叙述与旧截图。

## 验收

1. API 测试覆盖 preview、confirm、verify 与错误路径。
2. 前端测试检查第五模式、输入控件、节点图、结果容器和请求函数。
3. 浏览器从主工作区启动服务，一键跑通示例 baseline，无控制台错误，桌面和窄屏无页面级横向溢出。

## v4.9.2 可执行域闭环

Domain Builder 不再是孤立的文件生成器。用户点击“一键分解”后先看到可编辑的目标确认摘要，包括主指标、优化方向、目标值、可调字段、观察量和必需产物；点击“确认、验证并启用”后，服务自动执行可信本地验证并把内容寻址包注册为 `GeneratedBaselineDomain`。字段错误必须显示在对应输入框下方，并给出可直接修正的中文原因。

Multi-Agent 启动表单从 `/domains` 动态读取内置域与生成域。选择域后，指标标签、单位、优化方向、目标默认值、能力等级和可调字段同步刷新；请求携带 canonical `domain_id`、`objective_target` 与 `freedom_level`。运行时再次从 `DomainRegistry` 解析同一契约，禁止回退到 NMSE 或 nonlinear 默认域。生成域采用 `controlled` 自由度，由通用 baseline adapter 将 PlanAgent 的结构化 config 映射回已审核命令并收集声明的 metric/artifact。

浏览器验收必须使用真实 DeepSeek API，按“Baseline -> 一键分解 -> 人工确认语义 -> 验证并启用 -> Multi-Agent 选择新域 -> 运行 -> 查看指标与产物”的完整用户路径执行一次。
4. 三个 `.drawio` 可在 diagrams.net 编辑，对应 SVG/PNG 非空且文字不溢出。
5. 本地完整回归通过；GitHub Linux Offline CI 安装 Chromium 与中文字体后通过；Docker sandbox job 通过。
