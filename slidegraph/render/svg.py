"""SlideGraph IR → SVG 렌더러 (Phase 6).

객체 → SVG 네이티브 요소(<text>/<rect>/<image>/<line>). 다중 슬라이드는
세로로 쌓아 하나의 SVG(<g transform=translate>)로 출력. 의존성 없음.
텍스트는 실 <text>(선택/검색 가능) — 통이미지 아님.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional
from xml.sax.saxutils import escape as _xesc, quoteattr as _qa

_PALETTE = ["#2563EB", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6"]
_ANCHOR = {"left": "start", "center": "middle", "right": "end", "justify": "start"}


@dataclass
class SvgRenderReport:
    output_path: str
    slides: int = 0
    objects: int = 0
    by_type: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def render_svg(doc: dict, output_path: str, *,
               assets_dir: Optional[str] = None,
               validate_first: bool = True,
               gap: float = 24.0) -> SvgRenderReport:
    if validate_first:
        from ..validator import validate
        res = validate(doc)
        if not res.ok:
            raise ValueError("SlideGraph 검증 실패 — 렌더 거부:\n" + res.rewrite_hint())

    canvas = doc.get("canvas", {})
    cw = float(canvas.get("width", 1280))
    ch = float(canvas.get("height", 720))
    default_font = (doc.get("theme") or {}).get("font") or "Pretendard, sans-serif"

    report = SvgRenderReport(output_path=output_path)
    slides = doc.get("slides", [])
    total_h = ch * len(slides) + gap * max(0, len(slides) - 1)

    defs: list[str] = []
    groups: list[str] = []
    for i, slide in enumerate(slides):
        oy = i * (ch + gap)
        parts = [_bg_svg(slide.get("background"), cw, ch, i, defs, assets_dir, report)]
        for obj in sorted(slide.get("objects", []), key=lambda o: o.get("z", 0)):
            parts.append(_obj_svg(obj, 0.0, 0.0, assets_dir, report))
        groups.append(f'<g transform="translate(0,{oy})">\n' + "\n".join(p for p in parts if p) + "\n</g>")
        report.slides += 1

    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
           f'width="{cw}" height="{total_h}" viewBox="0 0 {cw} {total_h}" '
           f'font-family={_qa(default_font)}>\n'
           f'<defs>{"".join(defs)}</defs>\n'
           + "\n".join(groups) + "\n</svg>\n")

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(svg)
    return report


def _bg_svg(bg, cw, ch, idx, defs, assets_dir, report):
    if not bg:
        return f'<rect x="0" y="0" width="{cw}" height="{ch}" fill="#ffffff"/>'
    t = bg.get("type")
    if t == "solid":
        return f'<rect x="0" y="0" width="{cw}" height="{ch}" fill={_qa(bg.get("color","#fff"))}/>'
    if t == "gradient":
        gid = f"grad{idx}"
        g = bg.get("gradient", {})
        stops = "".join(f'<stop offset="{s["at"]*100:.0f}%" stop-color={_qa(s["color"])}/>'
                        for s in g.get("stops", []))
        angle = g.get("angle", 0)
        # 각도 → x1,y1,x2,y2 (간이 변환)
        import math
        rad = math.radians(angle)
        x2, y2 = 50 + 50*math.cos(rad), 50 + 50*math.sin(rad)
        x1, y1 = 100 - x2, 100 - y2
        defs.append(f'<linearGradient id="{gid}" x1="{x1:.0f}%" y1="{y1:.0f}%" x2="{x2:.0f}%" y2="{y2:.0f}%">{stops}</linearGradient>')
        return f'<rect x="0" y="0" width="{cw}" height="{ch}" fill="url(#{gid})"/>'
    if t == "image":
        src = bg.get("source", "")
        if _asset_exists(src, assets_dir):
            return f'<image x="0" y="0" width="{cw}" height="{ch}" preserveAspectRatio="xMidYMid slice" xlink:href={_qa(src)}/>'
        report.warnings.append(f"배경 이미지 부재: {src}")
        return f'<rect x="0" y="0" width="{cw}" height="{ch}" fill="#ffffff"/>'
    return f'<rect x="0" y="0" width="{cw}" height="{ch}" fill="#ffffff"/>'


def _bump(report, kind):
    report.objects += 1
    report.by_type[kind] = report.by_type.get(kind, 0) + 1


def _obj_svg(obj, ox, oy, assets_dir, report):
    kind = obj.get("type")
    if kind == "group":
        gx, gy = ox + obj.get("x", 0), oy + obj.get("y", 0)
        inner = "\n".join(_obj_svg(c, gx, gy, assets_dir, report) for c in obj.get("children", []))
        return inner
    fn = _RENDERERS.get(kind)
    if not fn:
        report.warnings.append(f"미지원 객체 타입 건너뜀: {kind}")
        return ""
    out = fn(obj, ox, oy, assets_dir, report)
    _bump(report, kind)
    return out


def _text(obj, ox, oy, assets_dir, report):
    x, y = ox + obj.get("x", 0), oy + obj.get("y", 0)
    size = obj.get("size", 18)
    anchor = _ANCHOR.get(obj.get("align"), "start")
    tx = x + (obj.get("w", 0) / 2 if anchor == "middle" else (obj.get("w", 0) if anchor == "end" else 0))
    fill = obj.get("color", "#000")
    weight = "700" if obj.get("weight") == "bold" else ("500" if obj.get("weight") == "medium" else "400")
    lh = (obj.get("lineHeight") or 1.2) * size
    lines = str(obj.get("text", "")).split("\n")
    tspans = "".join(
        f'<tspan x="{tx}" dy="{size if i==0 else lh}">{_xesc(ln)}</tspan>'
        for i, ln in enumerate(lines))
    extra = ' font-style="italic"' if obj.get("italic") else ""
    deco = ' text-decoration="underline"' if obj.get("underline") else ""
    ff = f' font-family={_qa(obj["font"])}' if obj.get("font") else ""
    return (f'<text y="{y}" font-size="{size}" font-weight="{weight}" '
            f'fill={_qa(fill)} text-anchor="{anchor}"{ff}{extra}{deco}>{tspans}</text>')


def _shape(obj, ox, oy, assets_dir, report):
    x, y, w, h = ox + obj.get("x",0), oy + obj.get("y",0), obj.get("w",0), obj.get("h",0)
    fill = obj.get("fill", "none")
    stroke = obj.get("stroke")
    sw = obj.get("strokeWidth", 1)
    sattr = f' stroke={_qa(stroke)} stroke-width="{sw}"' if stroke else ""
    shp = obj.get("shape")
    if shp == "ellipse":
        return f'<ellipse cx="{x+w/2}" cy="{y+h/2}" rx="{w/2}" ry="{h/2}" fill={_qa(fill)}{sattr}/>'
    if shp == "triangle":
        pts = f"{x},{y+h} {x+w/2},{y} {x+w},{y+h}"
        return f'<polygon points="{pts}" fill={_qa(fill)}{sattr}/>'
    if shp == "arrow":
        pts = (f"{x},{y+h*0.3} {x+w*0.6},{y+h*0.3} {x+w*0.6},{y} {x+w},{y+h/2} "
               f"{x+w*0.6},{y+h} {x+w*0.6},{y+h*0.7} {x},{y+h*0.7}")
        return f'<polygon points="{pts}" fill={_qa(fill)}{sattr}/>'
    rx = ""
    if shp in ("rounded_rect", "pill"):
        r = obj.get("radius", 8) if shp == "rounded_rect" else min(w, h)/2
        rx = f' rx="{r}"'
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill={_qa(fill)}{rx}{sattr}/>'


def _image(obj, ox, oy, assets_dir, report):
    x, y, w, h = ox + obj.get("x",0), oy + obj.get("y",0), obj.get("w",0), obj.get("h",0)
    src = obj.get("source", "")
    if _asset_exists(src, assets_dir):
        par = "xMidYMid meet" if obj.get("crop", "contain") == "contain" else "xMidYMid slice"
        return f'<image x="{x}" y="{y}" width="{w}" height="{h}" preserveAspectRatio="{par}" xlink:href={_qa(src)}/>'
    report.warnings.append(f"이미지 부재 → placeholder: {src}")
    return (f'<g><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#eee" stroke="#bbb"/>'
            f'<text x="{x+w/2}" y="{y+h/2}" font-size="12" fill="#888" text-anchor="middle">'
            f'[이미지] {_xesc(src)}</text></g>')


def _icon(obj, ox, oy, assets_dir, report):
    x, y, w, h = ox + obj.get("x",0), oy + obj.get("y",0), obj.get("w",0), obj.get("h",0)
    c = obj.get("color", "#2563EB")
    return (f'<g><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{min(w,h)*0.2}" '
            f'fill="none" stroke={_qa(c)}/>'
            f'<text x="{x+w/2}" y="{y+h*0.7}" font-size="{h*0.5}" fill={_qa(c)} text-anchor="middle">◇</text></g>')


def _line(obj, ox, oy, assets_dir, report):
    stroke = obj.get("stroke", "#333")
    sw = obj.get("strokeWidth", 1)
    dash = {"dashed": "6,4", "dotted": "1,3"}.get(obj.get("dash"))
    da = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{ox+obj.get("x1",0)}" y1="{oy+obj.get("y1",0)}" '
            f'x2="{ox+obj.get("x2",0)}" y2="{oy+obj.get("y2",0)}" '
            f'stroke={_qa(stroke)} stroke-width="{sw}"{da}/>')


def _table(obj, ox, oy, assets_dir, report):
    rows, cols = int(obj["rows"]), int(obj["cols"])
    x, y, w, h = ox+obj.get("x",0), oy+obj.get("y",0), obj.get("w",0), obj.get("h",0)
    cw, chh = w/cols, h/rows
    grid = {(int(c["row"]), int(c["col"])): c for c in obj.get("cells", [])}
    out = []
    for r in range(rows):
        for cc in range(cols):
            cx, cy = x + cc*cw, y + r*chh
            out.append(f'<rect x="{cx}" y="{cy}" width="{cw}" height="{chh}" fill="none" stroke="#ccc"/>')
            cell = grid.get((r, cc))
            if cell:
                weight = ' font-weight="700"' if cell.get("header") else ""
                out.append(f'<text x="{cx+6}" y="{cy+chh/2+4}" font-size="11" fill="#000"{weight}>'
                           f'{_xesc(cell.get("text",""))}</text>')
    return "<g>" + "".join(out) + "</g>"


def _chart(obj, ox, oy, assets_dir, report):
    x, y, w, h = ox+obj.get("x",0), oy+obj.get("y",0), obj.get("w",0), obj.get("h",0)
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fafafa" stroke="#e5e5e5"/>']
    if obj.get("title"):
        out.append(f'<text x="{x+w/2}" y="{y+16}" font-size="11" fill="#333" text-anchor="middle">{_xesc(obj["title"])}</text>')
    if obj.get("chartType") == "bar":
        series = obj.get("series", [])
        vals = [v for s in series for v in s.get("data", [])] or [1]
        vmax = max(vals) or 1
        n = sum(len(s.get("data", [])) for s in series) or 1
        py0, py1 = y + 24, y + h - 8
        ph = py1 - py0
        bw = (w - 16) / (n * 1.5)
        i = 0
        for si, s in enumerate(series):
            col = s.get("color") or _PALETTE[si % len(_PALETTE)]
            for v in s.get("data", []):
                bh = v / vmax * ph
                bx = x + 8 + i * bw * 1.5
                out.append(f'<rect x="{bx}" y="{py1-bh}" width="{bw}" height="{bh}" fill={_qa(col)}/>')
                i += 1
    else:
        report.warnings.append(f"chartType={obj.get('chartType')} → SVG placeholder")
    return "<g>" + "".join(out) + "</g>"


def _asset_exists(source, assets_dir):
    if not source:
        return False
    if os.path.isabs(source) and os.path.exists(source):
        return True
    if assets_dir and os.path.exists(os.path.join(assets_dir, source)):
        return True
    return os.path.exists(source)


_RENDERERS = {
    "text": _text, "shape": _shape, "image": _image, "icon": _icon,
    "line": _line, "table": _table, "chart": _chart,
}
