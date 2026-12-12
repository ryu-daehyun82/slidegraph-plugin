"""SlideGraph IR → 편집가능 PPTX 렌더러 (Phase 2).

원칙(§5.3 정신의 PPT판): 슬라이드는 이미지 한 장이 아니라 편집가능 객체의 조합.
- text  → TextBox(실텍스트)      shape → AutoShape(vector)
- image → Picture(없으면 명시적 placeholder)   line → Connector
- table → 네이티브 표            chart → 네이티브 차트(PowerPoint에서 편집 가능)
- group → 자식 좌표에 그룹 오프셋 적용

단위: SlideGraph 논리 px(CSS 96px/inch 관례) → EMU 9525/px, 폰트 px→pt ×0.75.
따라서 canvas 1280×720 → 표준 16:9 슬라이드(13.333"×7.5")에 정확히 대응.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

from pptx import Presentation
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.chart import XL_CHART_TYPE
from pptx.chart.data import CategoryChartData

EMU_PER_PX = 9525          # 914400 EMU/inch ÷ 96 px/inch
PT_PER_PX = 0.75           # 72 pt/inch ÷ 96 px/inch

_SHAPE_MAP = {
    "rect": MSO_SHAPE.RECTANGLE,
    "rounded_rect": MSO_SHAPE.ROUNDED_RECTANGLE,
    "pill": MSO_SHAPE.ROUNDED_RECTANGLE,
    "ellipse": MSO_SHAPE.OVAL,
    "triangle": MSO_SHAPE.ISOSCELES_TRIANGLE,
    "arrow": MSO_SHAPE.RIGHT_ARROW,
}
_ALIGN_MAP = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER,
              "right": PP_ALIGN.RIGHT, "justify": PP_ALIGN.JUSTIFY}
_VALIGN_MAP = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}
_CHART_MAP = {
    "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
    "line": XL_CHART_TYPE.LINE,
    "pie": XL_CHART_TYPE.PIE,
    "doughnut": XL_CHART_TYPE.DOUGHNUT,
    "area": XL_CHART_TYPE.AREA,
    "scatter": XL_CHART_TYPE.XY_SCATTER,
}


@dataclass
class RenderReport:
    output_path: str
    slides: int = 0
    objects: int = 0
    by_type: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _px(v) -> Emu:
    return Emu(int(round(float(v) * EMU_PER_PX)))


def _rgb(hex_color: Optional[str]) -> Optional[RGBColor]:
    """#RGB/#RRGGBB/#RRGGBBAA → RGBColor (알파는 무시)."""
    if not hex_color:
        return None
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) >= 6:
        return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    return None


def _resolve_asset(source: str, assets_dir: Optional[str]) -> Optional[str]:
    if not source:
        return None
    if os.path.isabs(source) and os.path.exists(source):
        return source
    if assets_dir:
        p = os.path.join(assets_dir, source)
        if os.path.exists(p):
            return p
    return source if os.path.exists(source) else None


def render_pptx(doc: dict, output_path: str, *,
                assets_dir: Optional[str] = None,
                validate_first: bool = True) -> RenderReport:
    """SlideGraph 문서 → .pptx.

    validate_first=True: 렌더 전 Validator 통과 필수(통이미지 등 reject 시 예외).
    assets_dir: image source 상대경로 기준 디렉토리(없거나 파일 부재 시 placeholder).
    """
    if validate_first:
        from ..validator import validate
        res = validate(doc)
        if not res.ok:
            raise ValueError("SlideGraph 검증 실패 — 렌더 거부:\n" + res.rewrite_hint())

    canvas = doc.get("canvas", {})
    cw = float(canvas.get("width", 1280))
    ch = float(canvas.get("height", 720))
    theme = doc.get("theme", {})
    default_font = theme.get("font")

    prs = Presentation()
    prs.slide_width = _px(cw)
    prs.slide_height = _px(ch)
    blank = prs.slide_layouts[6]  # 완전 빈 레이아웃

    report = RenderReport(output_path=output_path)
    for slide_spec in doc.get("slides", []):
        slide = prs.slides.add_slide(blank)
        _render_background(slide, prs, slide_spec.get("background"), cw, ch, report)
        objs = sorted(slide_spec.get("objects", []),
                      key=lambda o: o.get("z", 0))  # z 오름차순(뒤→앞)
        for obj in objs:
            _render_object(slide, obj, 0.0, 0.0, default_font, assets_dir, report)
        report.slides += 1

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    prs.save(output_path)
    return report


def _render_background(slide, prs, bg, cw, ch, report: RenderReport):
    if not bg:
        return
    t = bg.get("type")
    if t == "solid":
        c = _rgb(bg.get("color"))
        if c is not None:
            fill = slide.background.fill
            fill.solid()
            fill.fore_color.rgb = c
    elif t == "gradient":
        # python-pptx 임의 그라디언트 API 제한 → 첫 stop 색 solid 근사(문서화된 한계)
        stops = bg.get("gradient", {}).get("stops", [])
        c = _rgb(stops[0]["color"]) if stops else None
        if c is not None:
            fill = slide.background.fill
            fill.solid()
            fill.fore_color.rgb = c
        report.warnings.append("gradient 배경 → 첫 stop 색 solid 근사(python-pptx 한계)")
    elif t == "image":
        src = bg.get("source")
        path = _resolve_asset(src, None)
        if path and os.path.exists(path):
            slide.shapes.add_picture(path, _px(0), _px(0), _px(cw), _px(ch))
        else:
            report.warnings.append(f"배경 이미지 부재: {src} (건너뜀)")


def _bump(report: RenderReport, kind: str):
    report.objects += 1
    report.by_type[kind] = report.by_type.get(kind, 0) + 1


def _render_object(slide, obj, ox, oy, default_font, assets_dir, report: RenderReport):
    kind = obj.get("type")
    if kind == "group":
        gx = ox + float(obj.get("x", 0)); gy = oy + float(obj.get("y", 0))
        for child in obj.get("children", []):
            _render_object(slide, child, gx, gy, default_font, assets_dir, report)
        return

    if kind == "text":
        _render_text(slide, obj, ox, oy, default_font); _bump(report, "text")
    elif kind == "shape":
        _render_shape(slide, obj, ox, oy); _bump(report, "shape")
    elif kind == "image":
        _render_image(slide, obj, ox, oy, assets_dir, report); _bump(report, "image")
    elif kind == "icon":
        _render_icon(slide, obj, ox, oy); _bump(report, "icon")
    elif kind == "line":
        _render_line(slide, obj, ox, oy); _bump(report, "line")
    elif kind == "table":
        _render_table(slide, obj, ox, oy, default_font); _bump(report, "table")
    elif kind == "chart":
        _render_chart(slide, obj, ox, oy); _bump(report, "chart")
    else:
        report.warnings.append(f"미지원 객체 타입 건너뜀: {kind}")


def _apply_text(tf_para, obj, default_font):
    run = tf_para.add_run()
    run.text = obj.get("text", "")
    f = run.font
    f.name = obj.get("font") or default_font or "Calibri"
    f.size = Pt(float(obj.get("size", 18)) * PT_PER_PX)
    f.bold = obj.get("weight") == "bold"
    f.italic = bool(obj.get("italic"))
    f.underline = bool(obj.get("underline"))
    c = _rgb(obj.get("color"))
    if c is not None:
        f.color.rgb = c


def _render_text(slide, obj, ox, oy, default_font):
    box = slide.shapes.add_textbox(_px(ox + obj["x"]), _px(oy + obj["y"]),
                                   _px(obj["w"]), _px(obj["h"]))
    tf = box.text_frame
    tf.word_wrap = True
    va = _VALIGN_MAP.get(obj.get("valign"))
    if va is not None:
        tf.vertical_anchor = va
    lines = str(obj.get("text", "")).split("\n")
    align = _ALIGN_MAP.get(obj.get("align"))
    lh = obj.get("lineHeight")
    for i, line in enumerate(lines):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        if align is not None:
            para.alignment = align
        if lh:
            para.line_spacing = float(lh)
        _apply_text(para, {**obj, "text": line}, default_font)


def _render_shape(slide, obj, ox, oy):
    mso = _SHAPE_MAP.get(obj.get("shape"), MSO_SHAPE.RECTANGLE)
    sp = slide.shapes.add_shape(mso, _px(ox + obj["x"]), _px(oy + obj["y"]),
                                _px(obj["w"]), _px(obj["h"]))
    fill_c = _rgb(obj.get("fill"))
    if fill_c is not None:
        sp.fill.solid(); sp.fill.fore_color.rgb = fill_c
    else:
        sp.fill.background()
    stroke_c = _rgb(obj.get("stroke"))
    if stroke_c is not None:
        sp.line.color.rgb = stroke_c
        sp.line.width = Pt(float(obj.get("strokeWidth", 1)) * PT_PER_PX)
    else:
        sp.line.fill.background()
    sp.shadow.inherit = bool(obj.get("shadow", False))


def _render_image(slide, obj, ox, oy, assets_dir, report: RenderReport):
    x, y = _px(ox + obj["x"]), _px(oy + obj["y"])
    w, h = _px(obj["w"]), _px(obj["h"])
    path = _resolve_asset(obj.get("source"), assets_dir)
    if path and os.path.exists(path):
        slide.shapes.add_picture(path, x, y, w, h)
    else:
        # 명시적 placeholder(빈 화면 대신 부재를 정직하게 표기)
        ph = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
        ph.fill.solid(); ph.fill.fore_color.rgb = RGBColor(0xEE, 0xEE, 0xEE)
        ph.line.color.rgb = RGBColor(0xBB, 0xBB, 0xBB)
        tf = ph.text_frame; tf.word_wrap = True
        tf.paragraphs[0].alignment = PP_ALIGN.CENTER
        r = tf.paragraphs[0].add_run()
        r.text = f"[이미지] {obj.get('source', '')}"
        r.font.size = Pt(12); r.font.color.rgb = RGBColor(0x88, 0x88, 0x88)
        report.warnings.append(f"이미지 부재 → placeholder: {obj.get('source')}")


def _render_icon(slide, obj, ox, oy):
    # 아이콘 폰트/SVG 미도입(MVP) → 라벨 placeholder(라운드 사각 + 아이콘명)
    sp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,
                                _px(ox + obj["x"]), _px(oy + obj["y"]),
                                _px(obj["w"]), _px(obj["h"]))
    c = _rgb(obj.get("color")) or RGBColor(0x25, 0x63, 0xEB)
    sp.fill.background(); sp.line.color.rgb = c
    tf = sp.text_frame; tf.word_wrap = True
    tf.paragraphs[0].alignment = PP_ALIGN.CENTER
    run = tf.paragraphs[0].add_run(); run.text = "◇"
    run.font.size = Pt(float(obj.get("h", 24)) * PT_PER_PX * 0.6); run.font.color.rgb = c


def _render_line(slide, obj, ox, oy):
    conn = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT,
        _px(ox + obj["x1"]), _px(oy + obj["y1"]),
        _px(ox + obj["x2"]), _px(oy + obj["y2"]))
    c = _rgb(obj.get("stroke")) or RGBColor(0x33, 0x33, 0x33)
    conn.line.color.rgb = c
    conn.line.width = Pt(float(obj.get("strokeWidth", 1)) * PT_PER_PX)


def _render_table(slide, obj, ox, oy, default_font):
    rows, cols = int(obj["rows"]), int(obj["cols"])
    gf = slide.shapes.add_table(rows, cols, _px(ox + obj["x"]), _px(oy + obj["y"]),
                                _px(obj["w"]), _px(obj["h"]))
    table = gf.table
    for cell in obj.get("cells", []):
        r, c = int(cell["row"]), int(cell["col"])
        if r >= rows or c >= cols:
            continue
        tcell = table.cell(r, c)
        rs, cs = int(cell.get("rowSpan", 1)), int(cell.get("colSpan", 1))
        if rs > 1 or cs > 1:
            try:
                tcell.merge(table.cell(min(r + rs - 1, rows - 1), min(c + cs - 1, cols - 1)))
            except Exception:
                pass
        tcell.text = str(cell.get("text", ""))
        para = tcell.text_frame.paragraphs[0]
        al = _ALIGN_MAP.get(cell.get("align"))
        if al is not None:
            para.alignment = al
        if para.runs:
            para.runs[0].font.bold = bool(cell.get("header"))
            if default_font:
                para.runs[0].font.name = default_font


def _render_chart(slide, obj, ox, oy):
    ctype = _CHART_MAP.get(obj.get("chartType"), XL_CHART_TYPE.COLUMN_CLUSTERED)
    data = CategoryChartData()
    cats = obj.get("categories")
    series = obj.get("series", [])
    if cats:
        data.categories = cats
    else:
        n = max((len(s.get("data", [])) for s in series), default=0)
        data.categories = [str(i + 1) for i in range(n)]
    for s in series:
        data.add_series(s.get("name", ""), tuple(s.get("data", [])))
    gf = slide.shapes.add_chart(ctype, _px(ox + obj["x"]), _px(oy + obj["y"]),
                                _px(obj["w"]), _px(obj["h"]), data)
    chart = gf.chart
    chart.has_legend = bool(obj.get("legend"))
    if obj.get("title"):
        chart.has_title = True
        chart.chart_title.text_frame.text = obj["title"]
    else:
        chart.has_title = False