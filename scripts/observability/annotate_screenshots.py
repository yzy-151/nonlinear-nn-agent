from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2] / "docs" / "assets" / "observability" / "v2"
RAW, OUT = ROOT / "raw", ROOT / "annotated"
OUT.mkdir(parents=True, exist_ok=True)
FONT = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 23)

SPECS = {
    "01-session-overview.png": [
        ((215, 150, 1190, 745), "① 输入契约：版本、3×4 搜索、目标与参数上限"),
        ((1210, 175, 1688, 385), "② Trace Scores：成功率、契约与目标达成"),
        ((215, 770, 1190, 1040), "③ 输出证据：终态、报告路径、Token 与成本"),
    ],
    "02-trace-overview.png": [
        ((195, 88, 590, 680), "① 调用树：Agent、LLM、Guardrail 与 Execution"),
        ((600, 140, 1688, 190), "② 端到端耗时与 69,936 Token 汇总"),
        ((600, 215, 1688, 1035), "③ 根输入/输出保留可复现配置和最终证据"),
    ],
    "03-plan-gate-guardrail.png": [
        ((205, 485, 590, 535), "① PlanGate 使用独立 Guardrail 类型"),
        ((600, 235, 1688, 470), "② 第 1 轮输入引用、状态与失败事实可核查"),
        ((600, 585, 1688, 1035), "③ 目标、预算、版本与轮次元数据完整"),
    ],
    "04-execution-candidate.png": [
        ((205, 380, 590, 485), "① 失败候选和失败阶段同时标红"),
        ((600, 205, 1688, 355), "② 具体失败链：超参数预算、代码错误、格式错误"),
        ((600, 365, 1688, 1015), "③ 候选假设、配置、引用和产物状态可追溯"),
    ],
    "05-execution-stage.png": [
        ((205, 130, 590, 455), "① Candidate 下展开预检、评测与产物验证"),
        ((600, 230, 1688, 425), "② Preflight 单独记录参数上限和契约判断"),
        ((600, 540, 1688, 1015), "③ 阶段继承 domain、目标、版本与轮次上下文"),
    ],
    "06-scores-and-summary.png": [
        ((195, 88, 590, 680), "① 调用树可直接回到产生评分的业务证据"),
        ((630, 270, 1688, 455), "② 五项 Trace Score 支持筛选失败与低质量运行"),
    ],
}

def annotate(source, boxes):
    image = Image.open(source).convert("RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    for (x1, y1, x2, y2), label in boxes:
        draw.rectangle((x1, y1, x2, y2), outline=(220, 38, 38, 255), width=5)
        bbox = draw.textbbox((0, 0), label, font=FONT)
        width, height = bbox[2] - bbox[0] + 24, bbox[3] - bbox[1] + 18
        label_y = max(5, y1 - height - 4)
        draw.rounded_rectangle((x1, label_y, min(image.width - 5, x1 + width), label_y + height), radius=6, fill=(150, 18, 18, 235))
        draw.text((x1 + 12, label_y + 5), label, fill="white", font=FONT)
    return image

for filename, boxes in SPECS.items():
    source = RAW / filename
    if not source.exists():
        raise FileNotFoundError(source)
    annotate(source, boxes).save(OUT / filename, optimize=True)
    print(f"ANNOTATED {filename}")
