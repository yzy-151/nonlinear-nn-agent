"""Generic evidence report for domains without nonlinear PSD semantics."""

from __future__ import annotations

import html
import json
import os
from pathlib import Path
from typing import Any

from nonlinear_agent.reporting.domain_analysis import (
    DomainReportAnalysis,
    DomainRunEvidence,
    analyze_domain_report,
)
from nonlinear_agent.reporting.domain_figures import write_domain_figures


def write_domain_report(
    workspace: Path | str,
    task_source: dict[str, Any],
    output_dir: str | None = None,
    narrative: dict[str, Any] | None = None,
) -> dict[str, Any]:
    root = Path(workspace).resolve()
    out = (root / (output_dir or "reports/domain-report")).resolve()
    try:
        out.relative_to(root)
    except ValueError as exc:
        raise ValueError("report output_dir must remain inside workspace") from exc
    out.mkdir(parents=True, exist_ok=True)

    analysis = analyze_domain_report(task_source)
    figure_paths = write_domain_figures(task_source, out / "figures")
    relative_figures = {
        name: _relative(Path(path), root) for name, path in figure_paths.items()
    }
    task_id = str(task_source.get("task_id") or "run")
    json_path = out / f"domain-report-{task_id}.json"
    html_path = out / f"domain-report-{task_id}.html"
    json_path.write_text(
        json.dumps(
            {
                "source": task_source,
                "analysis": analysis.to_dict(),
                "narrative": narrative or {},
                "figures": relative_figures,
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    html_path.write_text(
        _render_html(
            root,
            out,
            task_source,
            analysis,
            figure_paths,
            narrative or {},
        ),
        encoding="utf-8",
    )

    artifacts = [_relative(json_path, root), _relative(html_path, root)]
    artifacts.extend(relative_figures.values())
    pdf_path = out / f"domain-report-{task_id}.pdf"
    pdf_warning = ""
    try:
        from nonlinear_agent.reporting.html_pdf import html_to_pdf

        html_to_pdf(html_path, pdf_path)
        artifacts.append(_relative(pdf_path, root))
    except Exception as exc:  # HTML and JSON remain valid evidence without a browser.
        pdf_warning = f"PDF rendering unavailable: {exc}"

    return {
        "artifacts": artifacts,
        "html_path": _relative(html_path, root),
        "json_path": _relative(json_path, root),
        "pdf_path": _relative(pdf_path, root) if pdf_path.is_file() else "",
        "figures": relative_figures,
        "warning": pdf_warning,
        "context_summary": _context_summary(task_source, analysis),
    }


def _render_html(
    root: Path,
    out: Path,
    source: dict[str, Any],
    analysis: DomainReportAnalysis,
    figures: dict[str, str],
    narrative: dict[str, Any],
) -> str:
    best = analysis.best_search
    final = analysis.final_evaluation
    direction_label = "越低越好" if analysis.direction == "minimize" else "越高越好"
    figure_titles = {
        "candidate_comparison": "候选性能对比",
        "best_so_far": "Best-so-far 收敛轨迹",
        "round_best": "各轮最优结果",
    }
    figure_html = "".join(
        _figure(_html_relative(Path(path), out), figure_titles[name])
        for name, path in figures.items()
    )
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(source.get('domain_name', 'Experiment'))} 实验报告</title>
<style>{_styles()}</style></head><body><main>
<header class="report-header"><div><p class="eyebrow">NNAGENT / DOMAIN EXPERIMENT REPORT</p>
<h1>{_esc(source.get('domain_name', 'Experiment'))}</h1><p class="goal">{_esc(source.get('goal', ''))}</p></div>
<div class="run-meta"><span>Domain</span><b>{_esc(source.get('domain_id', ''))}</b><span>Task</span><b>{_esc(source.get('task_id', ''))}</b></div></header>
<section><h2>01 结论摘要</h2><div class="metrics">
{_card('搜索最优', _metric(best, analysis), best.run_id if best else '无有效实验', 'accent')}
{_card('最终评测', _metric(final, analysis), final.run_id if final else '未执行', 'final')}
{_card('目标', _value(analysis.target, analysis), '已达标' if best and best.target_hit else '未达标', 'target')}
{_card('成功 / 失败', f'{analysis.successful_count} / {analysis.failed_count}', f'达标实验 {analysis.target_hit_count} 个', '')}
{_card('总成本', _money(analysis.total_cost_usd), 'LLM 与任务记录成本', '')}</div>
<div class="objective"><b>{_esc(analysis.metric_name)}</b><span>{direction_label}</span><span>direction = {_esc(analysis.direction)}</span><span>unit = {_esc(analysis.unit or '无')}</span><span>baseline = {_value(analysis.baseline_value, analysis)}</span><span>相对基线提升 = {_plain(analysis.improvement_from_baseline)}</span><span>target gap = {_plain(analysis.target_gap)}</span></div>
{_narrative_section(narrative, 'executive_summary', '执行摘要')}</section>
<section><h2>02 性能证据</h2><div class="figure-grid">{figure_html}</div>{_narrative_section(narrative, 'performance_analysis', '性能分析')}</section>
<section><h2>03 搜索最优与最终评测</h2><div class="selection-grid">{_run_summary(best, analysis, '搜索最优候选')}{_run_summary(final, analysis, '独立最终评测')}</div>
<p class="note">搜索最优由程序按照 <code>{_esc(analysis.direction)}</code> 语义从成功实验中确定；WritingAgent 不参与数值排序。最终评测差值：<b>{_plain(analysis.final_generalization_gap)}</b>。</p></section>
<section><h2>04 全部实验</h2>{_execution_table(analysis)}</section>
<section><h2>05 轮次演进</h2>{_round_table(source, analysis)}{_narrative_section(narrative, 'round_journey', 'WritingAgent 轮次分析')}</section>
<section><h2>06 失败与风险</h2>{_failure_table(source)}{_narrative_section(narrative, 'failure_analysis', 'WritingAgent 失败分析')}</section>
{_domain_artifacts(root, out, analysis)}
<section><h2>08 计划、约束与复现</h2><div class="json-grid"><div><h3>计划与约束</h3><pre>{_esc(json.dumps({'plan': source.get('plan', {}), 'constraints': source.get('constraints', {})}, ensure_ascii=False, indent=2))}</pre></div>
<div><h3>复现命令</h3><code class="command">{_esc(source.get('reproduce_command', ''))}</code>{_narrative_section(narrative, 'limitations', '适用边界')}</div></div></section>
<footer>Generated from verified execution evidence. Numerical selection is deterministic; narrative claims are evidence-referenced.</footer>
</main></body></html>"""


def _execution_table(analysis: DomainReportAnalysis) -> str:
    rows = []
    best_id = analysis.best_search.run_id if analysis.best_search else ""
    for run in analysis.search_runs:
        mark = "BEST" if run.run_id == best_id else ""
        css = "best-row" if mark else "failed-row" if run.status != "completed" else ""
        rows.append(
            f'<tr class="{css}"><td><b>{_esc(run.run_id)}</b><small>{mark}</small></td>'
            f"<td>{_esc(run.round_index if run.round_index is not None else '-')}</td>"
            f"<td>{_status(run)}</td><td>{_metric(run, analysis)}</td>"
            f"<td>{'YES' if run.target_hit else 'NO'}</td>"
            f"<td><code>{_esc(json.dumps(run.config, ensure_ascii=False, sort_keys=True))}</code></td>"
            f"<td>{_money(run.cost_usd)}</td></tr>"
        )
    return _table(
        ["Run", "Round", "Status", analysis.metric_name, "Target", "Config", "Cost"],
        "".join(rows),
    )


def _round_table(source: dict[str, Any], analysis: DomainReportAnalysis) -> str:
    best_by_round = {run.round_index: run for run in analysis.round_best}
    rows = []
    for index, record in enumerate(source.get("round_records") or [], start=1):
        round_index = int(record.get("round_index", index))
        best = best_by_round.get(round_index)
        rows.append(
            f"<tr><td>{round_index}</td><td>{_esc(record.get('hypothesis', ''))}</td>"
            f"<td>{_esc(record.get('decision_rationale', ''))}</td>"
            f"<td>{_esc(best.run_id if best else '-')}</td><td>{_metric(best, analysis)}</td></tr>"
        )
    return _table(
        ["Round", "Hypothesis", "Decision rationale", "Round best", analysis.metric_name],
        "".join(rows) or '<tr><td colspan="5">没有轮次记录</td></tr>',
    )


def _failure_table(source: dict[str, Any]) -> str:
    failures = list(source.get("failure_cases") or [])
    rows = "".join(
        f"<tr><td>{_esc(item.get('id', ''))}</td><td>{_esc(item.get('status', 'failed'))}</td>"
        f"<td>{_esc(item.get('error', item.get('错误', '')))}</td></tr>"
        for item in failures
    )
    return _table(
        ["Experiment", "Classification", "Verified failure fact"],
        rows or '<tr><td colspan="3">当前任务没有记录失败案例</td></tr>',
    )


def _domain_artifacts(root: Path, out: Path, analysis: DomainReportAnalysis) -> str:
    image_paths: list[tuple[str, str]] = []
    runs = list(analysis.search_runs)
    if analysis.final_evaluation is not None:
        runs.append(analysis.final_evaluation)
    for run in runs:
        for value in run.artifacts:
            path = Path(value)
            resolved = path.resolve() if path.is_absolute() else (root / path).resolve()
            try:
                resolved.relative_to(root)
            except ValueError:
                continue
            if resolved.is_file() and resolved.suffix.lower() in {
                ".png", ".jpg", ".jpeg", ".webp"
            }:
                image_paths.append((run.run_id, _html_relative(resolved, out)))
    if not image_paths:
        return '<section><h2>07 Domain 专属产物</h2><p class="empty">该 Domain 未提供额外图片；通用性能图已由系统根据结构化指标生成。</p></section>'
    figures = "".join(
        _figure(path, f"{run_id} / Domain artifact")
        for run_id, path in image_paths
    )
    return f'<section><h2>07 Domain 专属产物</h2><div class="figure-grid">{figures}</div></section>'


def _run_summary(
    run: DomainRunEvidence | None, analysis: DomainReportAnalysis, title: str
) -> str:
    if run is None:
        return f'<article class="selection"><h3>{title}</h3><p class="empty">没有可用记录</p></article>'
    model = run.model_type or run.implementation_source or "domain config"
    return (
        f'<article class="selection"><h3>{title}</h3><strong>{_metric(run, analysis)}</strong>'
        f'<dl><dt>Run</dt><dd>{_esc(run.run_id)}</dd><dt>Status</dt><dd>{_status(run)}</dd>'
        f'<dt>Target</dt><dd>{"HIT" if run.target_hit else "MISS"}</dd>'
        f'<dt>Model</dt><dd>{_esc(model)}</dd></dl>'
        f'<pre>{_esc(json.dumps(run.config, ensure_ascii=False, indent=2, sort_keys=True))}</pre></article>'
    )


def _narrative_section(narrative: dict[str, Any], name: str, title: str) -> str:
    section = dict(dict(narrative.get("sections") or {}).get(name) or {})
    if not section.get("text"):
        return ""
    refs = ", ".join(str(item) for item in section.get("evidence_refs") or [])
    return (
        f'<article class="narrative"><h3>{_esc(title)}</h3><p>{_esc(section["text"])}</p>'
        f'<small>Evidence: {_esc(refs)}</small></article>'
    )


def _card(label: str, value: str, note: str, css: str) -> str:
    return f'<article class="metric {css}"><span>{_esc(label)}</span><strong>{value}</strong><small>{_esc(note)}</small></article>'


def _figure(path: str, caption: str) -> str:
    return f'<figure><img src="{_esc(path)}" alt="{_esc(caption)}"><figcaption>{_esc(caption)}</figcaption></figure>'


def _table(headers: list[str], rows: str) -> str:
    head = "".join(f"<th>{_esc(value)}</th>" for value in headers)
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'


def _metric(run: DomainRunEvidence | None, analysis: DomainReportAnalysis) -> str:
    return _value(run.metric_value if run else None, analysis)


def _value(value: float | None, analysis: DomainReportAnalysis) -> str:
    if value is None:
        return "-"
    return f"{value:.6g}{f' {html.escape(analysis.unit)}' if analysis.unit else ''}"


def _plain(value: float | None) -> str:
    return "-" if value is None else f"{value:.6g}"


def _money(value: float | None) -> str:
    return "-" if value is None else f"${value:.6f}"


def _status(run: DomainRunEvidence) -> str:
    css = "ok" if run.status == "completed" else "bad"
    return f'<span class="status {css}">{_esc(run.status)}</span>'


def _context_summary(source: dict[str, Any], analysis: DomainReportAnalysis) -> str:
    best = analysis.best_search
    value = best.metric_value if best and best.metric_value is not None else "unavailable"
    return (
        f"Domain report generated for {source.get('domain_id', 'unknown')}; "
        f"best {analysis.metric_name}={value}"
    )


def _styles() -> str:
    return """
@page{size:A4;margin:14mm}*{box-sizing:border-box}body{margin:0;background:#edf2f7;color:#172033;font-family:Arial,'Microsoft YaHei',sans-serif;line-height:1.55}main{max-width:1180px;margin:24px auto;background:#fff;padding:42px 48px;box-shadow:0 12px 36px rgba(23,32,51,.12)}.report-header{display:flex;justify-content:space-between;gap:28px;border-bottom:3px solid #2463a7;padding-bottom:24px}.eyebrow{font-family:Consolas,monospace;color:#2463a7;font-size:12px;font-weight:700}.report-header h1{font-size:32px;margin:5px 0}.goal{max-width:720px;color:#526174}.run-meta{display:grid;grid-template-columns:auto auto;gap:5px 14px;min-width:250px;font-size:12px}.run-meta span{color:#728096}.run-meta b{overflow-wrap:anywhere}section{margin-top:34px;break-inside:avoid}h2{font-size:19px;border-bottom:1px solid #d7dee8;padding-bottom:8px}h3{font-size:14px}.metrics{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}.metric{border:1px solid #ccd6e3;border-top:4px solid #66788a;padding:13px;min-height:105px}.metric.accent{border-top-color:#159d9a}.metric.final{border-top-color:#b94949}.metric.target{border-top-color:#d38a19}.metric span,.metric small{display:block;color:#68788b;font-size:11px}.metric strong{display:block;font-size:21px;margin:9px 0;overflow-wrap:anywhere}.objective{display:flex;gap:18px;flex-wrap:wrap;margin:14px 0;padding:10px 13px;background:#f2f6fa;font-family:Consolas,monospace;font-size:12px}.figure-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}figure{margin:0;border:1px solid #d7dee8;padding:10px;background:#fff}figure:first-child{grid-column:1/-1}figure img{display:block;width:100%;height:auto}figcaption{color:#617086;font-size:11px;padding-top:7px}.selection-grid,.json-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.selection{border:1px solid #ccd6e3;padding:16px}.selection strong{font-size:25px;color:#159d9a}.selection dl{display:grid;grid-template-columns:80px 1fr;font-size:12px}.selection dt{color:#718095}.selection dd{margin:0;font-weight:600}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:11px}th,td{border:1px solid #cbd5e1;padding:8px;text-align:left;vertical-align:top}th{background:#eaf0f6}.best-row{background:#e9f7f4}.failed-row{background:#fff1f1}td small{display:block;color:#159d9a;font-weight:700}.status{font-weight:700}.status.ok{color:#147d68}.status.bad{color:#b94949}pre,.command{display:block;white-space:pre-wrap;word-break:break-word;background:#f4f7fa;border:1px solid #d7dee8;padding:11px;font:11px/1.5 Consolas,monospace}.narrative{border-left:4px solid #2463a7;background:#f5f8fb;padding:11px 15px;margin-top:13px}.narrative p{margin:5px 0}.narrative small,.note,.empty{color:#64748b}.note{font-size:12px}footer{border-top:1px solid #d7dee8;margin-top:36px;padding-top:14px;color:#728096;font-size:10px}@media(max-width:850px){main{margin:0;padding:24px 18px}.report-header{display:block}.run-meta{margin-top:18px}.metrics{grid-template-columns:repeat(2,1fr)}.figure-grid,.selection-grid,.json-grid{grid-template-columns:1fr}figure:first-child{grid-column:auto}}@media print{body{background:#fff}main{margin:0;max-width:none;box-shadow:none;padding:0}.metrics{grid-template-columns:repeat(5,1fr)}figure{break-inside:avoid}}
"""


def _html_relative(path: Path, out: Path) -> str:
    return os.path.relpath(path.resolve(), out.resolve()).replace("\\", "/")


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root).as_posix()


def _esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""))
