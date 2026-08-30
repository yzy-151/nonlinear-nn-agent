"""Render the evidence-backed NNAgent interview handbook to HTML and PDF."""

from __future__ import annotations

from html import escape
from pathlib import Path
import re

import markdown
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
DOC_ROOT = ROOT / "docs" / "interview"
SOURCE = DOC_ROOT / "nnagent-agent-engineering-interview-handbook.md"
HTML_PATH = SOURCE.with_suffix(".html")
PDF_PATH = DOC_ROOT / "NNAgent-Agent开发岗位面试手册.pdf"
ASSET_ROOT = DOC_ROOT / "assets"
FONT_REGULAR = Path("C:/Windows/Fonts/msyh.ttc")
FONT_BOLD = Path("C:/Windows/Fonts/msyhbd.ttc")
NAVY, BLUE, TEAL, AMBER, SLATE, BG = "#17324D", "#2D6EA3", "#23836B", "#B77816", "#607080", "#F7F9FC"


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if bold and FONT_BOLD.exists() else FONT_REGULAR
    return ImageFont.truetype(str(path), size)


def wrap(draw: ImageDraw.ImageDraw, text: str, width: int, face: ImageFont.FreeTypeFont) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        current = ""
        for char in paragraph:
            candidate = current + char
            if current and draw.textlength(candidate, font=face) > width:
                lines.append(current.rstrip())
                current = char.lstrip()
            else:
                current = candidate
        lines.append(current.rstrip())
    return lines


def box(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], title: str, body: str, fill: str, stroke: str, title_size: int = 30, body_size: int = 23) -> None:
    x1, y1, x2, y2 = xy
    draw.rounded_rectangle(xy, radius=10, fill=fill, outline=stroke, width=3)
    draw.text((x1 + 24, y1 + 20), title, font=font(title_size, True), fill=NAVY)
    y = y1 + 70
    face = font(body_size)
    for line in wrap(draw, body, x2 - x1 - 48, face):
        draw.text((x1 + 24, y), line, font=face, fill="#42586A")
        y += body_size + 12


def arrow(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], color: str = BLUE, width: int = 5) -> None:
    draw.line((*start, *end), fill=color, width=width)
    x, y = end
    if abs(end[0] - start[0]) >= abs(end[1] - start[1]):
        d = 1 if end[0] > start[0] else -1
        points = [(x, y), (x - 18 * d, y - 11), (x - 18 * d, y + 11)]
    else:
        d = 1 if end[1] > start[1] else -1
        points = [(x, y), (x - 11, y - 18 * d), (x + 11, y - 18 * d)]
    draw.polygon(points, fill=color)


def render_deterministic_boundary(path: Path) -> None:
    image = Image.new("RGB", (2400, 1280), BG)
    draw = ImageDraw.Draw(image)
    draw.text((80, 55), "AGENT FREEDOM × DETERMINISTIC BOUNDARY", font=font(46, True), fill=NAVY)
    draw.text((80, 120), "LLM 提议研究动作；运行时验证权限、执行和证据", font=font(25), fill=SLATE)
    draw.rounded_rectangle((55, 190, 2345, 470), radius=12, fill="#EDF5FC", outline=BLUE, width=3)
    draw.text((80, 210), "INTELLIGENT DECISION PLANE", font=font(23, True), fill=BLUE)
    box(draw, (100, 280, 620, 430), "PlanAgent", "假设 · 候选计划 · 引用", "#FFFFFF", BLUE)
    box(draw, (940, 280, 1460, 430), "CodingAgent", "model plugin · manifest · rationale", "#FFFFFF", BLUE)
    box(draw, (1780, 280, 2300, 430), "WritingAgent", "证据解释 · 报告叙事", "#FFFFFF", BLUE)
    draw.rounded_rectangle((55, 520, 2345, 875), radius=12, fill="#FFF8EA", outline=AMBER, width=3)
    draw.text((80, 540), "DETERMINISTIC CONTRACT & GATES", font=font(23, True), fill=AMBER)
    gates = [("DomainContract", "metric · direction\ncapability · artifact"), ("PlanGate", "schema · budget\ncitation · duplicate"), ("Candidate Gate", "path · AST · entrypoint\ncapability · smoke"), ("Execution Gate", "tool · timeout · numeric\nartifact consistency"), ("Fidelity Gate", "final evaluation\nEvidenceBundle refs")]
    for index, (title, body) in enumerate(gates):
        x = 85 + index * 455
        box(draw, (x, 625, x + 400, 830), title, body, "#FFFFFF", AMBER, 27, 21)
        if index < len(gates) - 1:
            arrow(draw, (x + 400, 728), (x + 455, 728), AMBER, 4)
    draw.rounded_rectangle((55, 925, 2345, 1215), radius=12, fill="#ECF8F3", outline=TEAL, width=3)
    draw.text((80, 945), "PROTECTED EXECUTION & EVIDENCE", font=font(23, True), fill=TEAL)
    box(draw, (100, 1020, 620, 1170), "Sandbox / Tools", "禁网 · 限额 · owner · cancel", "#FFFFFF", TEAL)
    box(draw, (940, 1020, 1460, 1170), "Fixed Train / Eval", "统一数据、指标、参数量和图", "#FFFFFF", TEAL)
    box(draw, (1780, 1020, 2300, 1170), "Evidence Delivery", "metrics · artifacts · final report", "#FFFFFF", TEAL)
    arrow(draw, (620, 1095), (940, 1095), TEAL)
    arrow(draw, (1460, 1095), (1780, 1095), TEAL)
    image.save(path, optimize=True)


def render_troubleshooting_tree(path: Path) -> None:
    image = Image.new("RGB", (2400, 1500), BG)
    draw = ImageDraw.Draw(image)
    draw.text((80, 55), "AGENT RUN TROUBLESHOOTING TREE", font=font(46, True), fill=NAVY)
    draw.text((80, 120), "先定义症状，再定位首次异常层；不要先换模型或增加重试", font=font(25), fill=SLATE)
    box(draw, (760, 205, 1640, 360), "RUN 症状", "失败率高 · 指标差 · 卡住 · 报告不一致", "#FFFFFF", NAVY, 32, 24)
    columns = [(80, "PLAN", "非法 JSON / schema\n未知工具 / 引用\nDomain context 缺失", "raw response\nprompt/schema hash\nPlanGate errors", BLUE), (540, "CANDIDATE", "manifest / entrypoint\nAST / capability\ninterface / smoke", "coding trace\nfailure stage\nworktree smoke", BLUE), (1000, "EXECUTION", "timeout / OOM / NaN\nowner / cancel\nmissing artifact", "ToolResult / stderr\nprocess owner\nartifact paths", AMBER), (1460, "METRIC", "data / split / seed\n方向 / 预算\nsearch vs final", "repro manifest\npaired baseline\nindependent eval", TEAL), (1920, "STATE & REPORT", "checkpoint / HITL\nevent / terminal\nEvidence refs", "checkpoint snapshot\nevent replay\nfidelity result", TEAL)]
    for x, title, body, evidence, tone in columns:
        center = x + 200
        arrow(draw, (1200, 360), (center, 510), tone, 4)
        box(draw, (x, 510, x + 400, 760), title, body, "#FFFFFF", tone, 28, 21)
        box(draw, (x, 865, x + 400, 1115), "定位证据", evidence, "#F8FAFC", tone, 25, 21)
        arrow(draw, (center, 760), (center, 865), tone, 4)
        arrow(draw, (center, 1115), (center, 1200), tone, 3)
        draw.line((center, 1200, 1200, 1200), fill=tone, width=3)
    arrow(draw, (1200, 1200), (1200, 1260), NAVY, 5)
    box(draw, (260, 1260, 2140, 1415), "闭环", "最小复现 → 修复 contract/runtime → 增加同层 bad-case → 回归成功率、成本、延迟与副作用", "#FFFFFF", NAVY, 31, 24)
    image.save(path, optimize=True)


def toc(body: str) -> str:
    items = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body)
    links = "".join(f'<li><a href="#{escape(anchor)}">{title}</a></li>' for anchor, title in items)
    return f'<section class="toc"><h1>目录</h1><ol>{links}</ol></section>'


def decorate(body: str) -> str:
    body = re.sub(r"^<h1[^>]*>.*?</h1>\s*<blockquote>.*?</blockquote>", "", body, count=1, flags=re.DOTALL)
    body = re.sub(r"\[证据:\s*([^\]]+)\]", r'<span class="evidence">证据 · \1</span>', body)
    body = re.sub(r"\[Evidence:\s*([^\]]+)\]", r'<span class="evidence">Evidence · \1</span>', body)
    starts = list(re.finditer(r'<h3 id="q\d{2}[^>]*">', body))
    if not starts:
        return body
    pieces: list[str] = []
    cursor = 0
    for index, match in enumerate(starts):
        pieces.append(body[cursor:match.start()])
        end = starts[index + 1].start() if index + 1 < len(starts) else len(body)
        pieces.append(f'<section class="question">{body[match.start():end]}</section>')
        cursor = end
    pieces.append(body[cursor:])
    return "".join(pieces)


CSS = r"""
@page {
  size: A4;
  margin: 17mm 16mm 18mm;
  @top-right { content: "NNAgent · Agent Engineering Interview Handbook"; color: #718096; font: 8pt "Microsoft YaHei"; }
  @bottom-center { content: "Evidence-backed interview handbook · " counter(page); color: #718096; font: 8pt "Microsoft YaHei"; }
}
* { box-sizing: border-box; }
html { background: #e9eef3; }
body { margin: 0 auto; background: white; color: #263746; font-family: "Microsoft YaHei", "Segoe UI", sans-serif; font-size: 10.2pt; line-height: 1.62; }
.cover { height: 255mm; padding: 34mm 22mm; background: #f7f9fc; border-top: 15mm solid #17324d; break-after: page; position: relative; }
.cover .kicker { color: #23836b; font-size: 11pt; font-weight: 700; letter-spacing: 1.4px; }
.cover h1 { color: #17324d; font-size: 34pt; line-height: 1.18; margin: 20mm 0 8mm; letter-spacing: 0; }
.cover .subtitle { color: #4f6475; font-size: 16pt; line-height: 1.7; max-width: 145mm; }
.cover .rule { width: 32mm; height: 2mm; background: #23836b; margin: 13mm 0; }
.cover .meta { position: absolute; bottom: 28mm; color: #607080; font-size: 10pt; }
.toc { padding-top: 8mm; }
.toc h1 { color: #17324d; font-size: 25pt; border-bottom: 2px solid #23836b; padding-bottom: 5mm; }
.toc ol { columns: 2; column-gap: 15mm; padding-left: 7mm; }
.toc li { margin: 0 0 4mm; break-inside: avoid; }
.toc a { color: #2d6ea3; text-decoration: none; }
h2 { color: #17324d; font-size: 20pt; line-height: 1.3; margin: 0 0 8mm; padding: 0 0 3mm; border-bottom: 2px solid #23836b; break-before: page; }
h3 { color: #214d70; font-size: 13.2pt; line-height: 1.38; margin: 7mm 0 3mm; break-after: avoid; }
h4 { color: #17324d; font-size: 11.5pt; margin: 6mm 0 2mm; break-after: avoid; }
p { margin: 0 0 3.2mm; orphans: 3; widows: 3; }
ul, ol { margin: 1.5mm 0 4mm; padding-left: 7mm; }
li { margin-bottom: 1.5mm; }
blockquote { margin: 4mm 0; padding: 4mm 5mm; border-left: 3px solid #2d6ea3; background: #f1f6fa; color: #334e62; }
code { font-family: Consolas, "Microsoft YaHei", monospace; font-size: .9em; color: #244862; background: #edf2f6; padding: .2mm 1mm; border-radius: 2px; overflow-wrap: anywhere; }
pre { background: #172b3a; color: #eef7fb; padding: 4mm; border-radius: 4px; white-space: pre-wrap; overflow-wrap: anywhere; break-inside: avoid; }
pre code { background: none; color: inherit; padding: 0; }
table { width: 100%; border-collapse: collapse; margin: 4mm 0 6mm; font-size: 8.7pt; line-height: 1.48; }
thead { display: table-header-group; }
th { background: #eaf2f7; color: #17324d; text-align: left; font-weight: 700; }
th, td { border: 1px solid #b9c8d3; padding: 2.4mm 2.6mm; vertical-align: top; }
tr { break-inside: avoid; }
img { display: block; max-width: 100%; max-height: 205mm; width: auto; height: auto; margin: 6mm auto; object-fit: contain; break-inside: avoid; }
.question { border-left: 2px solid #9fb8ca; padding-left: 4mm; margin: 0 0 7mm; }
.question h3 { margin-top: 4mm; }
.evidence { display: inline-block; margin: 0 .8mm; padding: .3mm 1.6mm; border: 1px solid #8fc7b5; border-radius: 3px; background: #edf8f4; color: #176a55; font-size: 8pt; white-space: nowrap; }
strong { color: #17324d; }
hr { border: 0; border-top: 1px solid #ccd7df; margin: 7mm 0; }
a { color: #2d6ea3; }
"""


def build_html(source: Path) -> str:
    md = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists", "toc"])
    body = decorate(md.convert(source.read_text(encoding="utf-8")))
    cover = """
<section class="cover">
  <div class="kicker">EVIDENCE-BACKED INTERVIEW HANDBOOK</div>
  <h1>NNAgent<br>Agent 开发岗位面试手册</h1>
  <div class="rule"></div>
  <div class="subtitle">项目介绍 · 简历 Bullet · Bad Case · STAR<br>Agent Harness / Runtime / Multi-Agent 深挖<br>40 道系统设计与故障定位问答</div>
  <div class="meta">项目版本 v4.10.0<br>事实来源：当前代码、版本化 benchmark 与运行产物<br>生成日期：2026-08-30</div>
</section>
"""
    return f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>NNAgent Agent 开发岗位面试手册</title><style>{CSS}</style></head><body>{cover}{toc(body)}<main>{body}</main></body></html>'


def main() -> None:
    from nonlinear_agent.reporting.html_pdf import html_to_pdf

    ASSET_ROOT.mkdir(parents=True, exist_ok=True)
    render_deterministic_boundary(ASSET_ROOT / "agent-deterministic-boundary.png")
    render_troubleshooting_tree(ASSET_ROOT / "agent-troubleshooting-tree.png")
    source_text = SOURCE.read_text(encoding="utf-8")
    first_figure = "![Agent 自由度与确定性边界](assets/agent-deterministic-boundary.png)"
    second_figure = "![Agent 故障定位树](assets/agent-troubleshooting-tree.png)"
    if first_figure not in source_text:
        source_text = source_text.replace("### 5.1 端到端架构", first_figure + "\n\n### 5.1 端到端架构")
    if second_figure not in source_text:
        source_text = source_text.replace("## 第八章 面试题库", second_figure + "\n\n## 第八章 面试题库")
    rendered_source = DOC_ROOT / ".handbook-render-source.md"
    rendered_source.write_text(source_text, encoding="utf-8")
    try:
        HTML_PATH.write_text(build_html(rendered_source), encoding="utf-8")
    finally:
        rendered_source.unlink(missing_ok=True)
    html_to_pdf(HTML_PATH.resolve(), PDF_PATH.resolve(), timeout_seconds=180)
    print(f"rendered {HTML_PATH}")
    print(f"rendered {PDF_PATH}")


if __name__ == "__main__":
    main()
