"""Generic evidence report for domains without nonlinear PSD semantics."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


def write_domain_report(
    workspace: Path | str,
    task_source: dict[str, Any],
    output_dir: str | None = None,
) -> dict[str, Any]:
    root = Path(workspace).resolve()
    out = (root / (output_dir or "reports/domain-report")).resolve()
    try:
        out.relative_to(root)
    except ValueError as exc:
        raise ValueError("report output_dir must remain inside workspace") from exc
    out.mkdir(parents=True, exist_ok=True)

    task_id = str(task_source.get("task_id") or "run")
    json_path = out / f"domain-report-{task_id}.json"
    html_path = out / f"domain-report-{task_id}.html"
    json_path.write_text(
        json.dumps(task_source, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    html_path.write_text(_render_html(task_source), encoding="utf-8")

    artifacts = [_relative(json_path, root), _relative(html_path, root)]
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
        "warning": pdf_warning,
        "context_summary": (
            f"Domain report generated for {task_source.get('domain_id', 'unknown')}"
        ),
    }


def _render_html(source: dict[str, Any]) -> str:
    executions = list(source.get("executions") or [])
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('run_id', '')))}</td>"
        f"<td>{html.escape(str(item.get('status', '')))}</td>"
        f"<td>{html.escape(str(item.get('primary_metric_value', '')))}</td>"
        f"<td><code>{html.escape(json.dumps(item.get('config', {}), ensure_ascii=False, sort_keys=True))}</code></td>"
        f"<td>{html.escape(', '.join(str(value) for value in item.get('artifacts', [])))}</td>"
        "</tr>"
        for item in executions
    )
    objective = dict(source.get("objective") or {})
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>Domain Experiment Report</title>
<style>body{{font-family:Arial,'Microsoft YaHei',sans-serif;margin:36px;color:#172033}}h1{{font-size:24px}}.meta{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}.meta div{{border:1px solid #ccd5e1;padding:12px}}table{{width:100%;border-collapse:collapse}}th,td{{border:1px solid #aeb9c8;padding:9px;text-align:left;vertical-align:top}}th{{background:#edf2f7}}code{{white-space:pre-wrap;word-break:break-word}}</style></head>
<body><h1>{html.escape(str(source.get('domain_name', 'Experiment')))} 实验报告</h1>
<p>{html.escape(str(source.get('goal', '')))}</p>
<div class="meta"><div><b>Domain</b><br>{html.escape(str(source.get('domain_id', '')))}</div><div><b>Objective</b><br>{html.escape(str(objective.get('metric', '')))} / {html.escape(str(objective.get('direction', '')))}</div><div><b>Cost</b><br>${html.escape(str(source.get('cost_usd', 0)))}</div></div>
<h2>执行证据</h2><table><thead><tr><th>Run</th><th>Status</th><th>Primary metric</th><th>Config</th><th>Artifacts</th></tr></thead><tbody>{rows}</tbody></table>
<h2>计划与约束</h2><pre>{html.escape(json.dumps({'plan': source.get('plan', {}), 'constraints': source.get('constraints', {})}, ensure_ascii=False, indent=2))}</pre>
<h2>复现</h2><code>{html.escape(str(source.get('reproduce_command', '')))}</code>
</body></html>"""


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root).as_posix()
