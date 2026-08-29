# Baseline to Domain Demo

这个案例展示 Domain Builder 的两阶段接入流程：

1. 静态读取 baseline 的入口脚本，不 import、不执行用户代码。
2. 从 `argparse.add_argument` 提取配置字段、类型、默认值和候选集合。
3. 从显式写文件调用提取 metric artifact 与报告产物，并保留源码行号和源码哈希。
4. 人工确认后生成 `domain.json`、`baseline_manifest.json`、`config_schema.json`、`tool_contract.json` 和 `artifact_contract.json`。
5. 独立调用 trusted-local verification，执行已信任的 baseline 并校验主指标和必需产物。

运行：

```powershell
$env:PYTHONPATH=(Resolve-Path '.\src').Path
python examples/domain_onboarding/run_demo.py
```

结构化 Domain 包写入 `reports/domain-onboarding-demo/generated-domains/`，baseline 结果写入 `examples/domain_onboarding/compact-nonlinear-baseline/outputs/`；两者均被 Git 忽略。preview/confirm 本身仍不执行用户代码。对不可信代码应使用 Docker `research_sandbox`，不能把 trusted-local 当作安全边界。
