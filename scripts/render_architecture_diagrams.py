"""Render editable draw.io sources and matching SVG/PNG architecture diagrams."""

from __future__ import annotations

from dataclasses import dataclass, field
from html import escape
from pathlib import Path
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
    points: tuple[tuple[int, int], ...] = field(default_factory=tuple)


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
    "blue": (239, 247, 255, 37, 99, 151),
    "green": (238, 250, 246, 32, 119, 95),
    "amber": (255, 249, 235, 171, 112, 18),
    "violet": (243, 247, 252, 70, 91, 112),
    "slate": (248, 250, 252, 99, 115, 129),
    "red": (255, 243, 244, 185, 59, 71),
}


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidate = Path("C:/Windows/Fonts/msyhbd.ttc") if bold else FONT_PATH
    return ImageFont.truetype(str(candidate if candidate.exists() else FONT_PATH), size)


def wrap(text: str, width: int, size: int = 16, bold: bool = False) -> list[str]:
    """Wrap mixed Chinese/English text by rendered pixel width."""
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    face = font(size, bold)
    lines: list[str] = []
    for paragraph in text.split("\n"):
        if not paragraph:
            lines.append("")
            continue
        current = ""
        for character in paragraph:
            candidate = current + character
            if current and probe.textlength(candidate, font=face) > width:
                lines.append(current.rstrip())
                current = character.lstrip()
            else:
                current = candidate
        lines.append(current.rstrip())
    return lines


def anchor(box: Box, target: Box) -> tuple[tuple[int, int], tuple[int, int]]:
    sx, sy = box.x + box.w // 2, box.y + box.h // 2
    tx, ty = target.x + target.w // 2, target.y + target.h // 2
    if abs(tx - sx) >= abs(ty - sy):
        return ((box.x + box.w if tx > sx else box.x, sy), (target.x if tx > sx else target.x + target.w, ty))
    return ((sx, box.y + box.h if ty > sy else box.y), (tx, target.y if ty > sy else target.y + target.h))


def anchor_to_point(box: Box, point: tuple[int, int]) -> tuple[int, int]:
    center_x, center_y = box.x + box.w // 2, box.y + box.h // 2
    if abs(point[0] - center_x) >= abs(point[1] - center_y):
        return (box.x + box.w if point[0] > center_x else box.x, center_y)
    return (center_x, box.y + box.h if point[1] > center_y else box.y)


def edge_path(edge: Edge, source: Box, target: Box) -> list[tuple[int, int]]:
    if not edge.points:
        start, end = anchor(source, target)
        return [start, end]
    return [anchor_to_point(source, edge.points[0]), *edge.points, anchor_to_point(target, edge.points[-1])]


def draw_arrow(draw: ImageDraw.ImageDraw, points: list[tuple[int, int]], color: tuple[int, int, int], dashed: bool) -> None:
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        if dashed:
            steps = max(8, int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5 / 14))
            for index in range(0, steps, 2):
                a, b = index / steps, min((index + 1) / steps, 1)
                draw.line((x1 + (x2 - x1) * a, y1 + (y2 - y1) * a, x1 + (x2 - x1) * b, y1 + (y2 - y1) * b), fill=color, width=4)
        else:
            draw.line((x1, y1, x2, y2), fill=color, width=4)
    import math

    x1, y1 = points[-2]
    x2, y2 = points[-1]
    angle = math.atan2(y2 - y1, x2 - x1)
    points = [(x2, y2)]
    for offset in (2.65, -2.65):
        points.append((x2 + 16 * math.cos(angle + offset), y2 + 16 * math.sin(angle + offset)))
    draw.polygon(points, fill=color)


def render_png(diagram: Diagram) -> None:
    image = Image.new("RGB", (diagram.width, diagram.height), "#FBFCFE")
    draw = ImageDraw.Draw(image)
    draw.text((70, 42), diagram.title, fill="#162D3F", font=font(38, True))
    draw.text((70, 94), diagram.subtitle, fill="#536779", font=font(19))
    for title, x, y, w, h, tone in diagram.sections:
        fill, stroke = TONES[tone][:3], TONES[tone][3:]
        draw.rounded_rectangle((x, y, x + w, y + h), radius=8, fill=tuple(min(255, value + 7) for value in fill), outline=stroke, width=2)
        draw.text((x + 18, y + 10), title, fill=stroke, font=font(17, True))
    by_id = {box.id: box for box in diagram.boxes}
    for edge in diagram.edges:
        source, target = by_id[edge.source], by_id[edge.target]
        points = edge_path(edge, source, target)
        color = TONES[edge.tone][3:]
        draw_arrow(draw, points, color, edge.dashed)
        if edge.label:
            longest = max(zip(points, points[1:]), key=lambda pair: abs(pair[1][0] - pair[0][0]) + abs(pair[1][1] - pair[0][1]))
            mx, my = (longest[0][0] + longest[1][0]) // 2, (longest[0][1] + longest[1][1]) // 2
            label_font = font(14, True)
            bbox = draw.textbbox((0, 0), edge.label, font=label_font)
            draw.rectangle((mx - (bbox[2] - bbox[0]) // 2 - 7, my - 15, mx + (bbox[2] - bbox[0]) // 2 + 7, my + 11), fill="#FBFCFE")
            draw.text((mx, my - 2), edge.label, fill=color, font=label_font, anchor="mm")
    for box in diagram.boxes:
        fill, stroke = TONES[box.tone][:3], TONES[box.tone][3:]
        draw.rounded_rectangle((box.x, box.y, box.x + box.w, box.y + box.h), radius=7, fill=fill, outline=stroke, width=2)
        draw.text((box.x + 18, box.y + 16), box.title, fill="#173247", font=font(box.title_size, True))
        body_y = box.y + 52
        for line in wrap(box.body, box.w - 36, box.body_size):
            draw.text((box.x + 18, body_y), line, fill="#42586A", font=font(box.body_size))
            body_y += box.body_size + 8
    image.save(OUTPUT / f"{diagram.slug}.png", optimize=True)


def render_svg(diagram: Diagram) -> None:
    marker = '<defs><marker id="arrow" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto"><path d="M0,0 L10,4 L0,8 Z" fill="context-stroke"/></marker></defs>'
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{diagram.width}" height="{diagram.height}" viewBox="0 0 {diagram.width} {diagram.height}">', marker, '<rect width="100%" height="100%" fill="#FBFCFE"/>']
    parts.append(f'<text x="70" y="78" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="38" font-weight="700" fill="#162D3F">{escape(diagram.title)}</text>')
    parts.append(f'<text x="70" y="116" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="19" fill="#536779">{escape(diagram.subtitle)}</text>')
    for title, x, y, w, h, tone in diagram.sections:
        fill, stroke = TONES[tone][:3], TONES[tone][3:]
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="rgb{fill}" fill-opacity=".42" stroke="rgb{stroke}" stroke-width="2"/>')
        parts.append(f'<text x="{x + 18}" y="{y + 31}" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="17" font-weight="700" fill="rgb{stroke}">{escape(title)}</text>')
    by_id = {box.id: box for box in diagram.boxes}
    for edge in diagram.edges:
        points = edge_path(edge, by_id[edge.source], by_id[edge.target])
        stroke = TONES[edge.tone][3:]
        dash = ' stroke-dasharray="10 8"' if edge.dashed else ""
        point_text = " ".join(f"{x},{y}" for x, y in points)
        parts.append(f'<polyline points="{point_text}" fill="none" stroke="rgb{stroke}" stroke-width="4" marker-end="url(#arrow)"{dash}/>')
        if edge.label:
            longest = max(zip(points, points[1:]), key=lambda pair: abs(pair[1][0] - pair[0][0]) + abs(pair[1][1] - pair[0][1]))
            mx, my = (longest[0][0] + longest[1][0]) // 2, (longest[0][1] + longest[1][1]) // 2
            parts.append(f'<text x="{mx}" y="{my - 8}" text-anchor="middle" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="14" font-weight="700" fill="rgb{stroke}" paint-order="stroke" stroke="#FBFCFE" stroke-width="7">{escape(edge.label)}</text>')
    for box in diagram.boxes:
        fill, stroke = TONES[box.tone][:3], TONES[box.tone][3:]
        parts.append(f'<g id="{box.id}"><rect x="{box.x}" y="{box.y}" width="{box.w}" height="{box.h}" rx="8" fill="rgb{fill}" stroke="rgb{stroke}" stroke-width="3"/>')
        parts.append(f'<text x="{box.x + 18}" y="{box.y + 39}" font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="{box.title_size}" font-weight="700" fill="#173247">{escape(box.title)}</text>')
        y = box.y + 70
        for line in wrap(box.body, box.w - 36, box.body_size):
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
        geometry = ET.SubElement(cell, "mxGeometry", relative="1", **{"as": "geometry"})
        if edge.points:
            array = ET.SubElement(geometry, "Array", **{"as": "points"})
            for x, y in edge.points:
                ET.SubElement(array, "mxPoint", x=str(x), y=str(y))
    ET.indent(mxfile, space="  ")
    ET.ElementTree(mxfile).write(OUTPUT / f"{diagram.slug}.drawio", encoding="utf-8", xml_declaration=True)


def diagrams() -> tuple[Diagram, ...]:
    executive = Diagram(
        "nonlinear-agent-executive", "NONLINEAR NN AGENT", "把任意可复现实验接入受治理的 Agent 研究闭环", 2200, 1120,
        (
            Box("input", "01  Baseline 输入契约", "一个可独立运行的工程目录\n可复现命令\n主指标 + 优化方向", 80, 245, 430, 245, "slate", 25, 18),
            Box("onboard", "02  Domain 接入", "静态分解代码与参数\n人工确认 DomainContract\n可选验证后内容寻址注册", 590, 245, 450, 245, "blue", 25, 18),
            Box("loop", "03  Agent 实验闭环", "Plan → 候选策略 → Execution\n失败事实驱动有界重规划\n知识、Memory 与持久 HITL", 1120, 245, 470, 245, "violet", 25, 18),
            Box("evidence", "04  证据交付", "统一 Evaluator 与最终复评\nMetrics / Artifacts / Trace\nHTML / PDF / Benchmark", 1670, 245, 450, 245, "green", 25, 18),
            Box("guard", "确定性治理边界", "PlanGate · ToolRegistry · CandidateRegistry · 容器沙箱 · 预算 / 超时 / 强制取消", 80, 620, 980, 150, "amber", 24, 18),
            Box("durable", "可恢复运行边界", "LangGraph checkpoint · 进程所有权 · 持久 HITL · 唯一终态", 1140, 620, 980, 150, "blue", 24, 18),
            Box("position", "系统价值", "LLM 负责提出实验假设和模型候选；运行时负责把输入、执行、评测和报告变成可审查、可恢复、可复现的工程证据。", 80, 875, 2040, 135, "slate", 27, 20),
        ),
        (Edge("input", "onboard", "分解"), Edge("onboard", "loop", "注册"), Edge("loop", "evidence", "复评")),
    )
    system = Diagram(
        "nonlinear-agent-system", "END-TO-END ARCHITECTURE", "Domain 驱动的 Multi-Agent 实验平台 · 从 Baseline 契约到可复现实验证据", 2500, 1510,
        (
            Box("baseline", "Baseline 工程 + 实验目标", "目录 · 非交互命令 · 主指标\n方向 · 可选 target / entrypoint", 90, 245, 360, 180, "slate", 22, 17),
            Box("analyze", "静态分析", "AST / argparse / 写入点\n不 import、不执行", 500, 245, 330, 180, "blue", 22, 17),
            Box("confirm", "契约确认", "metric / direction / target\ntunable fields / artifacts / warnings", 880, 245, 350, 180, "amber", 22, 17),
            Box("package", "Immutable Domain Package", "DomainContract\n工具 / 配置 / 产物契约\nSHA-256 revision", 1280, 245, 420, 180, "green", 22, 17),
            Box("registry", "DomainRegistry", "GeneratedBaselineDomain\ncapabilities + freedom level", 1750, 245, 340, 180, "green", 22, 17),
            Box("select", "Web / API / MCP", "选择 Domain\n提交 goal / budget / HITL", 2140, 245, 280, 180, "blue", 21, 16),
            Box("supervisor", "LangGraph Supervisor", "checkpoint / resume / owner / cancel\n控制 round 与唯一终态", 90, 670, 360, 190, "blue", 22, 17),
            Box("plan", "PlanAgent + PlanGate", "知识、Memory、历史最优与失败事实\n输出受 DomainContract 约束的 plan", 500, 670, 390, 190, "violet", 22, 17),
            Box("candidate", "双轨候选策略", "开放：CodingAgent → model plugin\n受控：注册模型 → 白名单 config", 940, 670, 400, 190, "violet", 22, 17),
            Box("execute", "ExecutionAgent", "schema / path / AST / smoke / budget gates\nToolRegistry 结构化派发", 1390, 670, 390, 190, "amber", 22, 17),
            Box("evaluate", "Evaluator + Reflection", "复核动态主指标与 artifacts\n只提取失败事实，不代替 LLM 写策略", 1830, 670, 400, 190, "green", 22, 17),
            Box("memory", "Knowledge + Typed Memory", "白名单引用 · priors · 历史候选\nnamespace 隔离", 90, 1120, 390, 190, "blue", 22, 17),
            Box("state", "持久化 Checkpoint / HITL", "SQLite approval · 跨进程恢复\n审核输入输出与风险", 530, 1120, 390, 190, "blue", 22, 17),
            Box("runtime", "Registries + Sandbox", "Tool / Candidate registry\nDocker 禁网、限额、timeout、kill", 970, 1120, 390, 190, "amber", 22, 17),
            Box("store", "Artifact Store + CI", "metrics / figures / logs / reproducibility\nbenchmark release gate", 1410, 1120, 390, 190, "green", 22, 17),
            Box("report", "Evidence + Writing", "搜索最优 / 独立终评 / 成本 / trace\n通用图 + Domain 图 + HTML / PDF", 1815, 1120, 430, 190, "green", 22, 17),
        ),
        (
            Edge("baseline", "analyze"), Edge("analyze", "confirm"), Edge("confirm", "package"), Edge("package", "registry"), Edge("registry", "select"),
            Edge("supervisor", "plan"), Edge("plan", "candidate"), Edge("candidate", "execute"), Edge("execute", "evaluate"),
            Edge("evaluate", "plan", "失败事实 → 下一轮", True, "blue", ((2030, 620), (695, 620))),
            Edge("evaluate", "report", "达标 / 预算结束", False, "green"),
        ),
        (("01 · Domain 接入流水线", 55, 180, 2390, 305, "green"), ("02 · Agent 实验循环", 55, 605, 2220, 315, "blue"), ("03 · 运行时与证据基础设施", 55, 1055, 2280, 315, "slate")),
    )
    sequence = Diagram(
        "nonlinear-agent-async-sequence", "ASYNC RUNTIME SEQUENCE", "六泳道展示 Domain 接入、持久化运行、失败重规划与报告交付", 2500, 1640,
        (
            Box("phase_a", "A · DOMAIN ONBOARDING", "", 75, 205, 340, 52, "green", 17, 14),
            Box("user_a", "01  Baseline 输入", "工程目录 + 可复现命令\nmetric + direction", 85, 285, 330, 135, "slate", 20, 16),
            Box("builder_a", "02  静态生成 draft", "路径校验 + AST 分析\n字段、工具、产物与 warning", 485, 285, 330, 135, "blue", 20, 16),
            Box("user_b", "03  人工确认契约", "修正目标、观察指标、可调字段\n选择是否 trusted-local verify", 85, 465, 330, 145, "amber", 20, 16),
            Box("builder_b", "04  确认并打包", "DomainContract + manifests\n内容寻址 revision", 485, 465, 330, 145, "green", 20, 16),
            Box("registry_a", "05  注册 Generated Domain", "GeneratedBaselineDomain\n立即进入 Domain catalog", 885, 465, 330, 145, "green", 20, 16),
            Box("phase_b", "B · DURABLE AGENT RUN", "", 75, 745, 340, 52, "blue", 17, 14),
            Box("user_run", "06  创建运行", "选择 domain / goal / budget\n订阅 SSE", 85, 835, 330, 140, "blue", 20, 16),
            Box("api_run", "07  创建 run owner", "校验请求并解析 DomainContract", 485, 835, 330, 140, "blue", 20, 16),
            Box("registry_run", "08  返回 DomainPlugin", "capabilities / metric / direction\ntool + artifact contracts", 885, 835, 330, 140, "green", 20, 16),
            Box("agent_plan", "09  持久化 Checkpoint / HITL", "恢复 round、budget 与审核状态\nPlan → Gate → 候选策略", 1285, 835, 330, 140, "violet", 20, 16),
            Box("execution", "10  受治理执行", "ToolRegistry → Sandbox\n训练、评测、强制取消", 1685, 835, 330, 140, "amber", 20, 16),
            Box("evidence", "11  证据复核", "结构化指标与 artifacts\nEvaluator / cost / trace", 2085, 835, 330, 140, "green", 20, 16),
            Box("agent_replan", "12a  事实回传与有界重规划", "Reflection 只提取失败事实\n未达标且有预算 → 下一轮 Plan", 1285, 1065, 330, 145, "blue", 20, 16),
            Box("agent_final", "12b  收口", "达标或预算结束\n独立 final evaluation", 1285, 1285, 330, 135, "green", 20, 16),
            Box("report", "13  Writing + Report", "EvidenceBundle → 通用图 / Domain 图\nHTML / PDF / reproducibility", 2085, 1285, 330, 135, "green", 20, 16),
            Box("user_done", "14  唯一终态", "SSE 返回状态、最优结果\n报告查看与下载路径", 85, 1465, 330, 125, "slate", 20, 16),
        ),
        (
            Edge("user_a", "builder_a"), Edge("builder_a", "user_b", "", False, "blue", ((650, 445), (250, 445))),
            Edge("user_b", "builder_b"), Edge("builder_b", "registry_a"),
            Edge("user_run", "api_run"), Edge("api_run", "registry_run"), Edge("registry_run", "agent_plan"), Edge("agent_plan", "execution"), Edge("execution", "evidence"),
            Edge("evidence", "agent_replan", "", True, "blue", ((2250, 1030), (1450, 1030))), Edge("agent_replan", "agent_plan", "", True, "blue"),
            Edge("evidence", "agent_final", "达标 / 预算结束", False, "green", ((2250, 1250), (1450, 1250))), Edge("agent_final", "report", "EvidenceBundle"), Edge("report", "user_done", "terminal + report links", False, "green", ((2250, 1445), (250, 1445))),
        ),
        (("USER / WEB", 55, 175, 390, 1425, "slate"), ("FASTAPI / DOMAIN BUILDER", 455, 175, 390, 1425, "blue"), ("DOMAIN REGISTRY", 855, 175, 390, 1425, "green"), ("SUPERVISOR / AGENTS", 1255, 175, 390, 1425, "blue"), ("EXECUTION BACKEND", 1655, 175, 390, 1425, "amber"), ("EVIDENCE / REPORT", 2055, 175, 390, 1425, "green")),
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
