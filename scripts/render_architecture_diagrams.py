"""Render editable draw.io sources and matching SVG/PNG architecture diagrams."""

from __future__ import annotations

from dataclasses import dataclass, field
from html import escape
from pathlib import Path
import textwrap
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "assets" / "architecture"
FONT_PATH = Path("C:/Windows/Fonts/msyh.ttc")


@dataclass(frozen=True)
class Box:
    id: str
    title: str
    body: str
    x: int
    y: int
    w: int
    h: int
    tone: str = "blue"
    title_size: int = 23
    body_size: int = 16


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    label: str = ""
    dashed: bool = False
    tone: str = "blue"


@dataclass(frozen=True)
class Diagram:
    slug: str
    title: str
    subtitle: str
    width: int
    height: int
    boxes: tuple[Box, ...]
    edges: tuple[Edge, ...]
    sections: tuple[tuple[str, int, int, int, int, str], ...] = field(default_factory=tuple)


TONES = {
    "blue": (235, 246, 255, 45, 112, 166),
    "green": (235, 249, 242, 40, 132, 101),
    "amber": (255, 247, 225, 186, 125, 22),
    "violet": (246, 241, 255, 112, 82, 178),
    "slate": (246, 248, 250, 103, 119, 136),
    "red": (255, 239, 240, 190, 72, 84),
}


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidate = Path("C:/Windows/Fonts/msyhbd.ttc") if bold else FONT_PATH
    return ImageFont.truetype(str(candidate if candidate.exists() else FONT_PATH), size)


def wrap(text: str, width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        lines.extend(textwrap.wrap(paragraph, width=width, break_long_words=False) or [""])
    return lines


def anchor(box: Box, target: Box) -> tuple[tuple[int, int], tuple[int, int]]:
    sx, sy = box.x + box.w // 2, box.y + box.h // 2
    tx, ty = target.x + target.w // 2, target.y + target.h // 2
    if abs(tx - sx) >= abs(ty - sy):
        return ((box.x + box.w if tx > sx else box.x, sy), (target.x if tx > sx else target.x + target.w, ty))
    return ((sx, box.y + box.h if ty > sy else box.y), (tx, target.y if ty > sy else target.y + target.h))


def draw_arrow(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], color: tuple[int, int, int], dashed: bool) -> None:
    x1, y1 = start
    x2, y2 = end
    if dashed:
        steps = 24
        for index in range(0, steps, 2):
            a, b = index / steps, min((index + 1) / steps, 1)
            draw.line((x1 + (x2 - x1) * a, y1 + (y2 - y1) * a, x1 + (x2 - x1) * b, y1 + (y2 - y1) * b), fill=color, width=4)
    else:
        draw.line((x1, y1, x2, y2), fill=color, width=5)
    import math

    angle = math.atan2(y2 - y1, x2 - x1)
    points = [(x2, y2)]
    for offset in (2.65, -2.65):
        points.append((x2 + 16 * math.cos(angle + offset), y2 + 16 * math.sin(angle + offset)))
    draw.polygon(points, fill=color)


def render_png(diagram: Diagram) -> None:
    image = Image.new("RGB", (diagram.width, diagram.height), "#F7FAFC")
    draw = ImageDraw.Draw(image)
    draw.text((70, 42), diagram.title, fill="#162D3F", font=font(38, True))
    draw.text((70, 94), diagram.subtitle, fill="#536779", font=font(19))
    for title, x, y, w, h, tone in diagram.sections:
        fill, stroke = TONES[tone][:3], TONES[tone][3:]
        draw.rounded_rectangle((x, y, x + w, y + h), radius=10, fill=tuple(min(255, value + 9) for value in fill), outline=stroke, width=2)
        draw.text((x + 18, y + 10), title, fill=stroke, font=font(17, True))
    by_id = {box.id: box for box in diagram.boxes}
    for edge in diagram.edges:
        source, target = by_id[edge.source], by_id[edge.target]
        start, end = anchor(source, target)
        color = TONES[edge.tone][3:]
        draw_arrow(draw, start, end, color, edge.dashed)
        if edge.label:
            mx, my = (start[0] + end[0]) // 2, (start[1] + end[1]) // 2
            label_font = font(14, True)
            bbox = draw.textbbox((0, 0), edge.label, font=label_font)
            draw.rectangle((mx - (bbox[2] - bbox[0]) // 2 - 7, my - 15, mx + (bbox[2] - bbox[0]) // 2 + 7, my + 11), fill="#F7FAFC")
            draw.text((mx, my - 2), edge.label, fill=color, font=label_font, anchor="mm")
    for box in diagram.boxes:
        fill, stroke = TONES[box.tone][:3], TONES[box.tone][3:]
        draw.rounded_rectangle((box.x, box.y, box.x + box.w, box.y + box.h), radius=8, fill=fill, outline=stroke, width=3)
        draw.text((box.x + 18, box.y + 16), box.title, fill="#173247", font=font(box.title_size, True))
        body_y = box.y + 52
        for line in wrap(box.body, max(12, box.w // max(10, box.body_size))):
            draw.text((box.x + 18, body_y), line, fill="#42586A", font=font(box.body_size))
            body_y += box.body_size + 8
    image.save(OUTPUT / f"{diagram.slug}.png", optimize=True)


def render_svg(diagram: Diagram) -> None:
    marker = '<defs><marker id="arrow" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto"><path d="M0,0 L10,4 L0,8 Z" fill="context-stroke"/></marker></defs>'
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{diagram.width}" height="{diagram.height}" viewBox="0 0 {diagram.width} {diagram.height}">', marker, '<rect width="100%" height="100%" fill="#F7FAFC"/>']
    parts.append(f'<text x="70" y="78" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="38" font-weight="700" fill="#162D3F">{escape(diagram.title)}</text>')
    parts.append(f'<text x="70" y="116" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="19" fill="#536779">{escape(diagram.subtitle)}</text>')
    for title, x, y, w, h, tone in diagram.sections:
        fill, stroke = TONES[tone][:3], TONES[tone][3:]
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="rgb{fill}" fill-opacity=".42" stroke="rgb{stroke}" stroke-width="2"/>')
        parts.append(f'<text x="{x + 18}" y="{y + 31}" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="17" font-weight="700" fill="rgb{stroke}">{escape(title)}</text>')
    by_id = {box.id: box for box in diagram.boxes}
    for edge in diagram.edges:
        start, end = anchor(by_id[edge.source], by_id[edge.target])
        stroke = TONES[edge.tone][3:]
        dash = ' stroke-dasharray="10 8"' if edge.dashed else ""
        parts.append(f'<line x1="{start[0]}" y1="{start[1]}" x2="{end[0]}" y2="{end[1]}" stroke="rgb{stroke}" stroke-width="4" marker-end="url(#arrow)"{dash}/>')
        if edge.label:
            mx, my = (start[0] + end[0]) // 2, (start[1] + end[1]) // 2
            parts.append(f'<text x="{mx}" y="{my - 8}" text-anchor="middle" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="14" font-weight="700" fill="rgb{stroke}" paint-order="stroke" stroke="#F7FAFC" stroke-width="7">{escape(edge.label)}</text>')
    for box in diagram.boxes:
        fill, stroke = TONES[box.tone][:3], TONES[box.tone][3:]
        parts.append(f'<g id="{box.id}"><rect x="{box.x}" y="{box.y}" width="{box.w}" height="{box.h}" rx="8" fill="rgb{fill}" stroke="rgb{stroke}" stroke-width="3"/>')
        parts.append(f'<text x="{box.x + 18}" y="{box.y + 39}" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="{box.title_size}" font-weight="700" fill="#173247">{escape(box.title)}</text>')
        y = box.y + 70
        for line in wrap(box.body, max(12, box.w // max(10, box.body_size))):
            parts.append(f'<text x="{box.x + 18}" y="{y}" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="{box.body_size}" fill="#42586A">{escape(line)}</text>')
            y += box.body_size + 8
        parts.append("</g>")
    parts.append("</svg>")
    (OUTPUT / f"{diagram.slug}.svg").write_text("\n".join(parts), encoding="utf-8")


def render_drawio(diagram: Diagram) -> None:
    mxfile = ET.Element("mxfile", host="app.diagrams.net", agent="Codex", version="24.7.17", type="device")
    page = ET.SubElement(mxfile, "diagram", id=diagram.slug, name=diagram.title)
    model = ET.SubElement(page, "mxGraphModel", dx=str(diagram.width), dy=str(diagram.height), grid="1", gridSize="10", guides="1", tooltips="1", connect="1", arrows="1", fold="1", page="1", pageScale="1", pageWidth=str(diagram.width), pageHeight=str(diagram.height), math="0", shadow="0")
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", id="0")
    ET.SubElement(root, "mxCell", id="1", parent="0")
    title = ET.SubElement(root, "mxCell", id="title", value=f"<b>{diagram.title}</b><br><font style='font-size:18px'>{diagram.subtitle}</font>", style="rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeColor=none;fontFamily=Segoe UI;fontSize=36;fontColor=#162D3F;align=left;", vertex="1", parent="1")
    ET.SubElement(title, "mxGeometry", x="70", y="35", width=str(diagram.width - 140), height="95", **{"as": "geometry"})
    for index, (section_title, x, y, w, h, tone) in enumerate(diagram.sections):
        fill, stroke = TONES[tone][:3], TONES[tone][3:]
        cell = ET.SubElement(root, "mxCell", id=f"section_{index}", value=f"<b>{section_title}</b>", style=f"rounded=1;arcSize=4;whiteSpace=wrap;html=1;fillColor=#{''.join(f'{v:02X}' for v in fill)};opacity=45;strokeColor=#{''.join(f'{v:02X}' for v in stroke)};strokeWidth=2;fontFamily=Segoe UI;fontSize=17;fontColor=#{''.join(f'{v:02X}' for v in stroke)};align=left;verticalAlign=top;spacing=14;", vertex="1", parent="1")
        ET.SubElement(cell, "mxGeometry", x=str(x), y=str(y), width=str(w), height=str(h), **{"as": "geometry"})
    for box in diagram.boxes:
        fill, stroke = TONES[box.tone][:3], TONES[box.tone][3:]
        value = f"<b>{box.title}</b><br><br><font style='font-size:{box.body_size}px'>{box.body.replace(chr(10), '<br>')}</font>"
        style = f"rounded=1;arcSize=5;whiteSpace=wrap;html=1;fillColor=#{''.join(f'{v:02X}' for v in fill)};strokeColor=#{''.join(f'{v:02X}' for v in stroke)};strokeWidth=3;fontColor=#173247;fontFamily=Segoe UI;fontSize={box.title_size};align=left;verticalAlign=top;spacing=16;"
        cell = ET.SubElement(root, "mxCell", id=box.id, value=value, style=style, vertex="1", parent="1")
        ET.SubElement(cell, "mxGeometry", x=str(box.x), y=str(box.y), width=str(box.w), height=str(box.h), **{"as": "geometry"})
    for index, edge in enumerate(diagram.edges):
        stroke = TONES[edge.tone][3:]
        dashed = "dashed=1;dashPattern=10 8;" if edge.dashed else ""
        style = f"edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;strokeColor=#{''.join(f'{v:02X}' for v in stroke)};strokeWidth=4;{dashed}endArrow=block;endFill=1;fontSize=14;fontColor=#{''.join(f'{v:02X}' for v in stroke)};labelBackgroundColor=#F7FAFC;"
        cell = ET.SubElement(root, "mxCell", id=f"edge_{index}", value=edge.label, style=style, edge="1", parent="1", source=edge.source, target=edge.target)
        ET.SubElement(cell, "mxGeometry", relative="1", **{"as": "geometry"})
    ET.indent(mxfile, space="  ")
    ET.ElementTree(mxfile).write(OUTPUT / f"{diagram.slug}.drawio", encoding="utf-8", xml_declaration=True)


def diagrams() -> tuple[Diagram, ...]:
    executive = Diagram(
        "nonlinear-agent-executive", "NONLINEAR NN AGENT", "从用户 Baseline 到可注册 Domain，再到可审计的 Agent 实验闭环", 2200, 1200,
        (
            Box("need", "实验需求", "目标 · 指标 · 预算\n用户 Baseline 代码", 70, 220, 310, 210, "slate"),
            Box("builder", "Domain Builder", "静态 AST 分析\n字段 / 工具 / 产物推断\n人工确认 + 可选验证", 450, 220, 350, 210, "blue"),
            Box("registry", "DomainRegistry", "统一 DomainContract\n能力与自由度声明\n内容寻址版本", 870, 220, 320, 210, "green"),
            Box("agents", "Agent Runtime", "Plan · Coding · Execution · Writing\nLangGraph 循环与失败回滚\n知识库 + Typed Memory", 1260, 220, 430, 210, "violet"),
            Box("delivery", "Evidence Delivery", "Metrics / PSD / Trace\nHTML / PDF / Dashboard\n可复现 Benchmark", 1760, 220, 360, 210, "green"),
            Box("govern", "治理与安全", "PlanGate · ToolRegistry · 容器沙箱\n预算 / 超时 / 强制取消 / 路径边界", 100, 650, 590, 210, "amber"),
            Box("durable", "持久运行", "LangGraph checkpoint · 进程所有权\n持久 HITL · 恢复后唯一终态", 805, 650, 590, 210, "blue"),
            Box("truth", "证据可信", "固定 Train / Eval / NMSE 口径\nEvidenceBundle 约束 WritingAgent", 1510, 650, 590, 210, "green"),
            Box("position", "系统定位", "面向真实机器学习实验的 Agent Harness：让 LLM 保留研究自由度，同时把执行、评测、恢复和报告约束为可验证工程流程。", 100, 970, 2000, 140, "slate", 26, 19),
        ),
        (Edge("need", "builder"), Edge("builder", "registry"), Edge("registry", "agents"), Edge("agents", "delivery")),
    )
    system = Diagram(
        "nonlinear-agent-system", "NONLINEAR NN AGENT · END-TO-END ARCHITECTURE", "Domain 驱动的 Multi-Agent 实验平台：接口、编排、运行时、证据与数据平面", 2600, 1780,
        (
            Box("web", "Web Operations UI", "五种工作流节点图\nSSE / Inspector / HITL\nDomain Builder 可视化", 100, 210, 350, 190, "blue"),
            Box("api", "FastAPI Runtime", "REST + SSE\nrun ownership / cancel\nhealth / artifacts", 540, 210, 330, 190, "blue"),
            Box("mcp", "MCP / CLI", "工具协议入口\n自动化与本地操作", 960, 210, 300, 190, "slate"),
            Box("baseline", "User Baseline", "train.py / config / data\n只读静态预览", 100, 570, 300, 190, "slate"),
            Box("analyzer", "Static Analyzer", "AST / argparse / writes\n不 import、不执行", 480, 570, 320, 190, "blue"),
            Box("review", "Contract Review", "metric / direction / target\ntools / artifacts / warnings", 880, 570, 340, 190, "amber"),
            Box("package", "Immutable Domain Package", "domain.json\nconfig / tool / artifact contracts\nSHA-256 revision", 1300, 570, 380, 190, "green"),
            Box("registry2", "DomainRegistry", "capabilities / freedom level\nplugin + dataset fingerprint", 1760, 570, 360, 190, "green"),
            Box("supervisor", "LangGraph Supervisor", "checkpoint + resume\n唯一终态 · replanning\n持久 HITL", 100, 980, 360, 210, "violet"),
            Box("plan", "PlanAgent", "knowledge + priors + memory\nhypothesis / plan.json", 550, 940, 310, 190, "violet"),
            Box("code", "CodingAgent", "candidate package\nmodel plugin + manifest\nAST + smoke", 940, 940, 320, 190, "violet"),
            Box("execute", "ExecutionAgent", "tool dispatch / train / eval\ncontract & target gates", 1340, 940, 340, 190, "violet"),
            Box("write", "WritingAgent", "EvidenceBundle only\nHTML / PDF / figures", 1760, 940, 330, 190, "violet"),
            Box("context", "Knowledge + Typed Memory", "可追溯片段 / 历史最优\n失败事实 / namespace 隔离", 100, 1350, 380, 190, "blue"),
            Box("tools", "ToolRegistry + CandidateRegistry", "结构化 Tool Call\nentrypoint / schema / provenance", 550, 1350, 380, 190, "amber"),
            Box("sandbox", "Container Execution Sandbox", "network / CPU / memory limits\nread-only mounts · timeout · kill", 1000, 1350, 430, 190, "amber"),
            Box("evidence", "Evidence & Artifact Store", "metrics.json / PSD / trace\ncheckpoint / report / benchmark", 1500, 1350, 430, 190, "green"),
            Box("ci", "Reproducible CI", "offline tests · Docker smoke\nbenchmark release gate", 2180, 1350, 320, 190, "green"),
        ),
        (
            Edge("web", "api", "REST / SSE"), Edge("mcp", "api"), Edge("baseline", "analyzer"), Edge("analyzer", "review", "analysis.json"), Edge("review", "package", "confirm"), Edge("package", "registry2"),
            Edge("api", "supervisor", "create / resume"), Edge("supervisor", "plan"), Edge("plan", "code", "validated plan"), Edge("code", "execute", "candidate package"), Edge("execute", "write", "EvidenceBundle"),
            Edge("execute", "plan", "failure facts / metrics", True, "violet"), Edge("code", "tools", "register"), Edge("execute", "sandbox", "tool call"), Edge("sandbox", "evidence"), Edge("evidence", "write"), Edge("evidence", "ci", "benchmark evidence"),
        ),
        (("Interface Plane", 60, 165, 1240, 285, "blue"), ("Domain Onboarding Plane", 60, 515, 2110, 300, "green"), ("Agent Orchestration Plane", 60, 875, 2080, 315, "violet"), ("Runtime & Evidence Plane", 60, 1285, 2480, 315, "amber")),
    )
    sequence = Diagram(
        "nonlinear-agent-async-sequence", "ASYNC RUNTIME SEQUENCE", "Baseline onboarding 与 Multi-Agent 长任务的异步时序、持久审核和失败恢复", 2600, 1500,
        (
            Box("a1", "1 · User / Web", "提交 Baseline 路径、命令、metric 与 direction", 90, 260, 350, 150, "blue", 21, 16),
            Box("a2", "2 · FastAPI", "校验 workspace 路径边界\nPOST /domains/drafts", 500, 260, 350, 150, "blue", 21, 16),
            Box("a3", "3 · Static Analyzer", "AST / argparse / writes\n不 import、不执行", 910, 260, 350, 150, "green", 21, 16),
            Box("a4", "4 · Human Review", "检查字段、工具、产物、警告\n确认 confirmed_by", 1320, 260, 350, 150, "amber", 21, 16),
            Box("a5", "5 · Domain Package", "内容寻址生成 immutable contracts\n可选 trusted-local verify", 1730, 260, 390, 150, "green", 21, 16),
            Box("a6", "6 · DomainRegistry", "注册 capabilities / freedom level\n供运行时解析", 2180, 260, 330, 150, "green", 21, 16),
            Box("b1", "7 · POST run + SSE", "创建 run owner\n客户端持续接收事件", 90, 800, 350, 150, "blue", 21, 16),
            Box("b2", "8 · Checkpoint / HITL", "role 前保存 round、budget、owner\n审核可跨进程恢复", 500, 800, 370, 150, "amber", 21, 16),
            Box("b3", "9 · Plan + Code", "消费知识、memory 与失败事实\n输出 plan / candidate package", 930, 800, 390, 150, "violet", 21, 16),
            Box("b4", "10 · Sandbox Execute", "ToolRegistry 派发\n容器限额、timeout、强制 kill", 1380, 800, 390, 150, "amber", 21, 16),
            Box("b5", "11 · Evidence", "Evaluator 固定口径复核\nmetrics / PSD / trace", 1830, 800, 350, 150, "green", 21, 16),
            Box("b6", "12 · Writing / Terminal", "EvidenceBundle 约束报告\nSSE 返回唯一终态", 2240, 800, 300, 150, "violet", 21, 16),
            Box("feedback", "Failure recovery", "失败仅提取事实 → checkpoint → 下一轮 Plan；不让 Reflection 替 LLM 写策略", 930, 1110, 800, 130, "violet", 22, 17),
            Box("cancel", "Cancellation path", "用户取消 → FastAPI 校验 run owner → 终止容器进程树 → checkpoint 写入 cancelled 终态", 90, 1300, 1050, 120, "red", 22, 17),
        ),
        (
            Edge("a1", "a2"), Edge("a2", "a3"), Edge("a3", "a4", "draft"), Edge("a4", "a5", "confirm"), Edge("a5", "a6"),
            Edge("b1", "b2"), Edge("b2", "b3"), Edge("b3", "b4", "tool call"), Edge("b4", "b5", "artifacts"), Edge("b5", "b6", "EvidenceBundle"),
            Edge("b5", "feedback", "failed / below target", True, "violet"), Edge("feedback", "b3", "replan", True, "violet"), Edge("b1", "cancel", "cancel", True, "red"),
        ),
        (("A · Domain Onboarding", 50, 190, 2500, 310, "green"), ("B · Durable Multi-Agent Run", 50, 700, 2500, 570, "violet")),
    )
    return executive, system, sequence


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for diagram in diagrams():
        render_drawio(diagram)
        render_svg(diagram)
        render_png(diagram)
        print(f"rendered {diagram.slug}")


if __name__ == "__main__":
    main()
