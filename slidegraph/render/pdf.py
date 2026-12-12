"""SlideGraph IR → 편집가능 PDF 렌더러 (Phase 5, 설계서 §5.3).

PDF Rules (§5.3):
  ✓ Text  → 실 Text Object(선택/복사/검색 가능)   ✓ Shape → Vector
  ✓ Image → Image XObject   ✓ Font → Embedded(CJK)   ✓ Vector 유지
  ✗ 페이지 전체 Raster flatten 금지

리빌더 recompiler 의 CJK 폰트 임베드 방식을 흡수하되, snapshot 오버레이가 아니라
객체를 실 PDF 객체로 직접 렌더한다(생성 프로파일).

단위: 논리 px(96/inch) → PDF point(72/inch), scale 0.75. canvas 1280×720 → 960×540 pt(16:9).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

import fitz  # PyMuPDF

PT_PER_PX = 0.75

# CJK 글리프 폰트 후보(리빌더와 동일 전략). env SLIDEGRAPH_CJK_FONT 로 override.
_CJK_FONT_CANDIDATES = [
    os.getenv("SLIDEGRAPH_CJK_FONT"),
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/System/Library/Fonts/Supplemental/NotoSansGothic-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
]
_ALIGN = {"left": fitz.TEXT_ALIGN_LEFT, "center": fitz.TEXT_ALIGN_CENTER,
          "right": fitz.TEXT_ALIGN_RIGHT, "justify": fitz.TEXT_ALIGN_JUSTIFY}


@dataclass
class PdfRenderReport:
    output_path: str
    slides: int = 0
    objects: int = 0
    by_type: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _find_cjk_font() -> Optional[str]:
    for f in _CJK_FONT_CANDIDATES:
        if f and os.path.exists(f):
            return f
    return None


def _rgb01(hex_color: Optional[str]):
    if not hex_color:
        return None
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) >= 6:
        return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255)
    return None


def _resolve_asset(source, assets_dir):
    if not source:
        return None
    if os.path.isabs(source) and os.path.exists(source):
        return source
    if assets_dir:
        p = os.path.join(assets_dir, source)
        if os.path.exists(p):
            return p
    return source if os.path.exists(source) else None


class _Ctx:
    def __init__(self, page, cjk_font, default_font, assets_dir, report):
        self.page = page
        self.cjk_font = cjk_font
        self.default_font = default_font
        self.assets_dir = assets_dir
        self.report = report


def render_pdf(doc: dict, output_path: str, *,
               assets_dir: Optional[str] = None,
               validate_first: bool = True) -> PdfRenderReport:
    """SlideGraph → 편집가능 PDF. 통이미지 문서는 렌더 거부(validate_first)."""
    if validate_first:
        from ..validator import validate
        res = validate(doc)
        if not res.ok:
            raise ValueError("SlideGraph 검증 실패 — 렌더 거부:\n" + res.rewrite_hint())

    canvas = doc.get("canvas", {})
    cw = float(canvas.get("width", 1280)) * PT_PER_PX
    ch = float(canvas.get("height", 720)) * PT_PER_PX
    default_font = (doc.get("theme") or {}).get("font")
    cjk_font = _find_cjk_font()

    out = fitz.open()
    report = PdfRenderReport(output_path=output_path)
    if not cjk_font:
        report.warnings.append("CJK 폰트 미발견 — 한글이 helv로 폴백될 수 있음")

    for slide in doc.get("slides", []):
        page = out.new_page(width=cw, height=ch)
        ctx = _Ctx(page, cjk_font, default_font, assets_dir, report)
        _bg(ctx, slide.get("background"), cw, ch)
        for obj in sorted(slide.get("objects", []), key=lambda o: o.get("z", 0)):
            _obj(ctx, obj, 0.0, 0.0)
        report.slides += 1

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    out.save(output_path, garbage=4, deflate=True)
    out.close()
    return report


def _pt(v):
    return v * PT_PER_PX


def _rect(x, y, w, h):
    return fitz.Rect(_pt(x), _pt(y), _pt(x + w), _pt(y + h))


def _bg(ctx: _Ctx, bg, cw, ch):
    if not bg:
        return
    t = bg.get("type")
    full = fitz.Rect(0, 0, cw, ch)
    if t == "solid":
        c = _rgb01(bg.get("color"))
        if c:
            ctx.page.draw_rect(full, color=c, fill=c)          # 벡터(not raster)
    elif t == "gradient":
        stops = bg.get("gradient", {}).get("stops", [])
        c = _rgb01(stops[0]["color"]) if stops else None
        if c:
            ctx.page.draw_rect(full, color=c, fill=c)
        ctx.report.warnings.append("gradient 배경 → 첫 stop 색 solid 근사(PDF)")
    elif t == "image":
        path = _resolve_asset(bg.get("source"), ctx.assets_dir)
        if path and os.path.exists(path):
            ctx.page.insert_image(full, filename=path, keep_proportion=False)
        else:
            ctx.report.warnings.append(f"배경 이미지 부재: {bg.get('source')} (건너뜀)")


def _bump(report, kind):
    report.objects += 1
    report.by_type[kind] = report.by_type.get(kind, 0) + 1


def _obj(ctx: _Ctx, obj, ox, oy):
    kind = obj.get("type")
    if kind == "group":
        gx, gy = ox + float(obj.get("x", 0)), oy + float(obj.get("y", 0))
        for ch in obj.get("children", []):
            _obj(ctx, ch, gx, gy)
        return
    fn = _RENDERERS.get(kind)
    if fn is None:
        ctx.report.warnings.append(f"미지원 객체 타입 건너뜀: {kind}")
        return
    fn(ctx, obj, ox, oy)
    _bump(ctx.report, kind)


def _insert_text(ctx: _Ctx, rect, text, size, color, align):
    """실텍스트 삽입(검색/복사 가능). CJK 포함 시 실 폰트 임베드, 아니면 helv.

    한글이 없어도 CJK 폰트가 있으면 그것을 쓰면 글리프 누락이 없으나, 영문 전용은
    표준 helv 로 파일 크기를 아낀다. helv 로 넣었다 실패하면 CJK 폰트로 재시도.
    """
    text = str(text)
    use_cjk = ctx.cjk_font and _has_cjk(text)
    if use_cjk:
        return ctx.page.insert_textbox(rect, text, fontsize=size, color=color, align=align,
                                       fontfile=ctx.cjk_font, fontname="cjk")
    rc = ctx.page.insert_textbox(rect, text, fontsize=size, color=color, align=align,
                                 fontname="helv")
    if rc < 0 and ctx.cjk_font:
        rc = ctx.page.insert_textbox(rect, text, fontsize=size, color=color, align=align,
                                     fontfile=ctx.cjk_font, fontname="cjk")
    return rc


def _text(ctx: _Ctx, obj, ox, oy):
    rect = _rect(ox + obj["x"], oy + obj["y"], obj["w"], obj["h"])
    color = _rgb01(obj.get("color")) or (0, 0, 0)
    size = float(obj.get("size", 18)) * PT_PER_PX
    align = _ALIGN.get(obj.get("align"), fitz.TEXT_ALIGN_LEFT)
    _insert_text(ctx, rect, obj.get("text", ""), size, color, align)


def _shape(ctx: _Ctx, obj, ox, oy):
    rect = _rect(ox + obj["x"], oy + obj["y"], obj["w"], obj["h"])
    fill = _rgb01(obj.get("fill"))
    stroke = _rgb01(obj.get("stroke"))
    width = float(obj.get("strokeWidth", 0)) * PT_PER_PX if stroke else 0
    shp = obj.get("shape")
    if shp == "ellipse":
        ctx.page.draw_oval(rect, color=stroke, fill=fill, width=width or 0)
    elif shp == "triangle":
        p = ctx.page.new_shape()
        p.draw_polyline([fitz.Point(rect.x0, rect.y1),
                         fitz.Point((rect.x0 + rect.x1) / 2, rect.y0),
                         fitz.Point(rect.x1, rect.y1),
                         fitz.Point(rect.x0, rect.y1)])
        p.finish(color=stroke, fill=fill, width=width or 0)
        p.commit()
    else:
        # rect / rounded_rect / pill / arrow → 사각형(라운드는 근사)
        radius = None
        if shp in ("rounded_rect", "pill"):
            r = float(obj.get("radius", 8)) * PT_PER_PX
            radius = min(r / max(rect.width, 1), r / max(rect.height, 1), 0.5)
        if radius:
            ctx.page.draw_rect(rect, color=stroke, fill=fill, width=width or 0, radius=radius)
        else:
            ctx.page.draw_rect(rect, color=stroke, fill=fill, width=width or 0)


def _image(ctx: _Ctx, obj, ox, oy):
    rect = _rect(ox + obj["x"], oy + obj["y"], obj["w"], obj["h"])
    path = _resolve_asset(obj.get("source"), ctx.assets_dir)
    if path and os.path.exists(path):
        ctx.page.insert_image(rect, filename=path, keep_proportion=False)
    else:
        ctx.page.draw_rect(rect, color=(0.73, 0.73, 0.73), fill=(0.93, 0.93, 0.93), width=0.5)
        _insert_text(ctx, rect, f"[이미지] {obj.get('source', '')}",
                     9, (0.53, 0.53, 0.53), fitz.TEXT_ALIGN_CENTER)
        ctx.report.warnings.append(f"이미지 부재 → placeholder: {obj.get('source')}")


def _icon(ctx: _Ctx, obj, ox, oy):
    rect = _rect(ox + obj["x"], oy + obj["y"], obj["w"], obj["h"])
    c = _rgb01(obj.get("color")) or (0.15, 0.39, 0.92)
    ctx.page.draw_rect(rect, color=c, width=1, radius=0.2)
    ctx.page.insert_textbox(rect, "◇", fontsize=float(obj.get("h", 24)) * PT_PER_PX * 0.5,
                            color=c, align=fitz.TEXT_ALIGN_CENTER, fontname="helv")


def _line(ctx: _Ctx, obj, ox, oy):
    c = _rgb01(obj.get("stroke")) or (0.2, 0.2, 0.2)
    ctx.page.draw_line(fitz.Point(_pt(ox + obj["x1"]), _pt(oy + obj["y1"])),
                       fitz.Point(_pt(ox + obj["x2"]), _pt(oy + obj["y2"])),
                       color=c, width=float(obj.get("strokeWidth", 1)) * PT_PER_PX)


def _table(ctx: _Ctx, obj, ox, oy):
    rows, cols = int(obj["rows"]), int(obj["cols"])
    x, y = ox + obj["x"], oy + obj["y"]
    cw, chh = obj["w"] / cols, obj["h"] / rows
    grid = {(int(c["row"]), int(c["col"])): c for c in obj.get("cells", [])}
    for r in range(rows):
        for cc in range(cols):
            cell_rect = _rect(x + cc * cw, y + r * chh, cw, chh)
            ctx.page.draw_rect(cell_rect, color=(0.8, 0.8, 0.8), width=0.5)  # 벡터 테두리
            cell = grid.get((r, cc))
            if not cell:
                continue
            txt = str(cell.get("text", ""))
            align = _ALIGN.get(cell.get("align"), fitz.TEXT_ALIGN_LEFT)
            pad = _rect(x + cc * cw + 2, y + r * chh + 2, cw - 4, chh - 4)
            _insert_text(ctx, pad, txt, 11, (0, 0, 0), align)


def _chart(ctx: _Ctx, obj, ox, oy):
    """PDF 네이티브 차트 없음 → bar 는 벡터 막대로 근사(래스터 금지), 그 외는 벡터 placeholder."""
    rect = _rect(ox + obj["x"], oy + obj["y"], obj["w"], obj["h"])
    ctx.page.draw_rect(rect, color=(0.85, 0.85, 0.85), width=0.5)
    if obj.get("title"):
        _insert_text(ctx, _rect(ox + obj["x"], oy + obj["y"], obj["w"], 24),
                     obj["title"], 11, (0.2, 0.2, 0.2), fitz.TEXT_ALIGN_CENTER)
    if obj.get("chartType") == "bar":
        series = obj.get("series", [])
        vals = [v for s in series for v in s.get("data", [])]
        vmax = max(vals) if vals else 1
        plot = fitz.Rect(rect.x0 + 8, rect.y0 + 28, rect.x1 - 8, rect.y1 - 8)
        n = sum(len(s.get("data", [])) for s in series) or 1
        bw = plot.width / (n * 1.5)
        i = 0
        palette = [(0.15, 0.39, 0.92), (0.06, 0.72, 0.51), (0.96, 0.62, 0.07)]
        for si, s in enumerate(series):
            col = _rgb01(s.get("color")) or palette[si % len(palette)]
            for v in s.get("data", []):
                bh = (v / vmax) * plot.height if vmax else 0
                bx = plot.x0 + i * bw * 1.5
                bar = fitz.Rect(bx, plot.y1 - bh, bx + bw, plot.y1)
                ctx.page.draw_rect(bar, color=col, fill=col, width=0)
                i += 1
    else:
        ctx.report.warnings.append(f"chartType={obj.get('chartType')} → PDF는 placeholder(벡터)")


_RENDERERS = {
    "text": _text, "shape": _shape, "image": _image, "icon": _icon,
    "line": _line, "table": _table, "chart": _chart,
}


def _has_cjk(s: str) -> bool:
    for c in s:
        if ("가" <= c <= "힣") or ("一" <= c <= "鿿") or ("ぁ" <= c <= "ヿ"):
            return True
    return False