"""SlideGraph IR → HTML 렌더러 (Phase 6).

객체 → 절대배치 div/네이티브 요소. 텍스트는 실텍스트(브라우저에서 선택/편집 가능),
그라디언트/그림자/라운드 완전 지원(CSS). SlideGraph 논리 px = CSS px (1:1).
의존성 없음(순수 문자열).
"""
from __future__ import annotations

import html as _html
import os
from dataclasses import dataclass, field
from typing import Optional

_PALETTE = ["#2563EB", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6"]


@dataclass
class HtmlRenderReport:
    output_path: str
    slides: int = 0
    objects: int = 0
    by_type: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _esc(s) -> str:
    return _html.escape(str(s), quote=True)


def _n(v) -> str:
    """정수면 .0 제거해 깔끔히 출력."""
    f = float(v)
    return str(int(f)) if f == int(f) else f"{f:g}"


def _color(c: Optional[str]) -> Optional[str]:
    return c if c else None


def _gradient_css(g: dict) -> str:
    stops = ", ".join(f"{_esc(s['color'])} {s['at']*100:.0f}%" for s in g.get("stops", []))
    if g.get("kind") == "radial":
        return f"radial-gradient({stops})"
    return f"linear-gradient({g.get('angle', 0)}deg, {stops})"


def render_html(doc: dict, output_path: str, *,
                assets_dir: Optional[str] = None,
                validate_first: bool = True) -> HtmlRenderReport:
    if validate_first:
        from ..validator import validate
        res = validate(doc)
        if not res.ok:
            raise ValueError("SlideGraph 검증 실패 — 렌더 거부:\n" + res.rewrite_hint())

    canvas = doc.get("canvas", {})
    cw = float(canvas.get("width", 1280))
    ch = float(canvas.get("height", 720))
    default_font = (doc.get("theme") or {}).get("font") or "Pretendard, sans-serif"

    report = HtmlRenderReport(output_path=output_path)
    slides_html = []
    for slide in doc.get("slides", []):
        body = []
        bg = _bg_style(slide.get("background"), assets_dir, report)
        objs = sorted(slide.get("objects", []), key=lambda o: o.get("z", 0))
        for obj in objs:
            body.append(_obj_html(obj, assets_dir, report))
        slides_html.append(
            f'<section class="slide" style="width:{_n(cw)}px;height:{_n(ch)}px;{bg}">\n'
            + "\n".join(body) + "\n</section>")
        report.slides += 1

    out = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SlideGraph</title>
<style>
  body {{ margin:0; background:#e5e7eb; font-family:{_esc(default_font)}; }}
  .slide {{ position:relative; margin:24px auto; overflow:hidden; background:#fff;
            box-shadow:0 4px 24px rgba(0,0,0,.15); }}
  .obj {{ position:absolute; box-sizing:border-box; }}
  .txt {{ white-space:pre-wrap; overflow:hidden; }}
</style></head>
<body>
{chr(10).join(slides_html)}
</body></html>
"""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(out)
    return report


def _bg_style(bg, assets_dir, report) -> str:
    if not bg:
        return "background:#fff"
    t = bg.get("type")
    if t == "solid":
        return f"background:{_esc(bg.get('color', '#fff'))}"
    if t == "gradient":
        return f"background:{_gradient_css(bg.get('gradient', {}))}"
    if t == "image":
        src = bg.get("source", "")
        fit = bg.get("fit", "cover")
        return (f"background-image:url('{_esc(src)}');background-size:{_esc(fit)};"
                "background-position:center;background-repeat:no-repeat")
    return "background:#fff"


def _pos(obj) -> str:
    return (f"left:{_n(obj.get('x',0))}px;top:{_n(obj.get('y',0))}px;"
            f"width:{_n(obj.get('w',0))}px;height:{_n(obj.get('h',0))}px;")


def _bump(report, kind):
    report.objects += 1
    report.by_type[kind] = report.by_type.get(kind, 0) + 1


def _obj_html(obj, assets_dir, report) -> str:
    kind = obj.get("type")
    if kind == "group":
        inner = "\n".join(_obj_html(c, assets_dir, report) for c in obj.get("children", []))
        return (f'<div class="obj" style="left:{obj.get("x",0)}px;top:{obj.get("y",0)}px;">'
                f'<div style="position:relative;">{inner}</div></div>')
    fn = _RENDERERS.get(kind)
    if not fn:
        report.warnings.append(f"미지원 객체 타입 건너뜀: {kind}")
        return ""
    out = fn(obj, assets_dir, report)
    _bump(report, kind)
    return out


def _text(obj, assets_dir, report):
    style = _pos(obj) + f"font-size:{obj.get('size',18)}px;"
    if obj.get("font"):
        style += f"font-family:{_esc(obj['font'])};"
    if obj.get("weight"):
        style += f"font-weight:{'700' if obj['weight']=='bold' else ('500' if obj['weight']=='medium' else '400')};"
    if obj.get("italic"):
        style += "font-style:italic;"
    if obj.get("underline"):
        style += "text-decoration:underline;"
    if obj.get("color"):
        style += f"color:{_esc(obj['color'])};"
    if obj.get("align"):
        style += f"text-align:{_esc(obj['align'])};"
    if obj.get("valign"):
        vmap = {"top": "flex-start", "middle": "center", "bottom": "flex-end"}
        style += f"display:flex;flex-direction:column;justify-content:{vmap.get(obj['valign'],'flex-start')};"
    if obj.get("lineHeight"):
        style += f"line-height:{obj['lineHeight']};"
    return f'<div class="obj txt" style="{style}">{_esc(obj.get("text",""))}</div>'


def _shape(obj, assets_dir, report):
    style = _pos(obj)
    if obj.get("fill"):
        style += f"background:{_esc(obj['fill'])};"
    elif obj.get("gradient"):
        style += f"background:{_gradient_css(obj['gradient'])};"
    if obj.get("stroke"):
        style += f"border:{obj.get('strokeWidth',1)}px solid {_esc(obj['stroke'])};"
    shp = obj.get("shape")
    if shp in ("rounded_rect", "pill"):
        r = obj.get("radius", 8) if shp == "rounded_rect" else min(obj.get("w",0), obj.get("h",0))/2
        style += f"border-radius:{r}px;"
    elif shp == "ellipse":
        style += "border-radius:50%;"
    elif shp == "triangle":
        style += "clip-path:polygon(50% 0,100% 100%,0 100%);"
    elif shp == "arrow":
        style += "clip-path:polygon(0 30%,60% 30%,60% 0,100% 50%,60% 100%,60% 70%,0 70%);"
    if obj.get("shadow"):
        style += "box-shadow:0 4px 16px rgba(0,0,0,.15);"
    return f'<div class="obj" style="{style}"></div>'


def _image(obj, assets_dir, report):
    src = obj.get("source", "")
    exists = _asset_exists(src, assets_dir)
    style = _pos(obj)
    if obj.get("radius"):
        style += f"border-radius:{obj['radius']}px;overflow:hidden;"
    if exists:
        fit = obj.get("crop", "contain")
        return (f'<img class="obj" style="{style}object-fit:{_esc(fit)};" '
                f'src="{_esc(src)}" alt="{_esc(obj.get("alt",""))}">')
    report.warnings.append(f"이미지 부재 → placeholder: {src}")
    return (f'<div class="obj" style="{style}background:#eee;border:1px solid #bbb;'
            'display:flex;align-items:center;justify-content:center;color:#888;font-size:12px;">'
            f'[이미지] {_esc(src)}</div>')


def _icon(obj, assets_dir, report):
    c = obj.get("color", "#2563EB")
    style = _pos(obj) + (f"border:1px solid {_esc(c)};border-radius:20%;color:{_esc(c)};"
                         "display:flex;align-items:center;justify-content:center;")
    return f'<div class="obj" style="{style}">◇</div>'


def _line(obj, assets_dir, report):
    x1, y1, x2, y2 = obj.get("x1",0), obj.get("y1",0), obj.get("x2",0), obj.get("y2",0)
    minx, miny = min(x1, x2), min(y1, y2)
    w, h = max(abs(x2-x1), 1), max(abs(y2-y1), 1)
    stroke = _esc(obj.get("stroke", "#333"))
    sw = obj.get("strokeWidth", 1)
    dash = {"dashed": "6,4", "dotted": "1,3"}.get(obj.get("dash"), None)
    da = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<svg class="obj" style="left:{minx}px;top:{miny}px;width:{w}px;height:{h}px;overflow:visible;">'
            f'<line x1="{x1-minx}" y1="{y1-miny}" x2="{x2-minx}" y2="{y2-miny}" '
            f'stroke="{stroke}" stroke-width="{sw}"{da}/></svg>')


def _table(obj, assets_dir, report):
    rows, cols = int(obj["rows"]), int(obj["cols"])
    grid = {(int(c["row"]), int(c["col"])): c for c in obj.get("cells", [])}
    trs = []
    for r in range(rows):
        tds = []
        for cc in range(cols):
            cell = grid.get((r, cc), {})
            tag = "th" if cell.get("header") else "td"
            al = cell.get("align", "left")
            tds.append(f'<{tag} style="border:1px solid #ccc;padding:4px 8px;text-align:{_esc(al)};">'
                       f'{_esc(cell.get("text",""))}</{tag}>')
        trs.append("<tr>" + "".join(tds) + "</tr>")
    style = _pos(obj) + "border-collapse:collapse;"
    return f'<table class="obj" style="{style}">{"".join(trs)}</table>'


def _chart(obj, assets_dir, report):
    """HTML은 네이티브 차트 없음 → 인라인 SVG 막대(bar)/placeholder(기타)."""
    style = _pos(obj) + "background:#fafafa;border:1px solid #e5e5e5;"
    w, h = obj.get("w", 300), obj.get("h", 200)
    inner = ""
    if obj.get("title"):
        inner += f'<div style="text-align:center;font-size:12px;color:#333;">{_esc(obj["title"])}</div>'
    if obj.get("chartType") == "bar":
        series = obj.get("series", [])
        vals = [v for s in series for v in s.get("data", [])] or [1]
        vmax = max(vals) or 1
        n = sum(len(s.get("data", [])) for s in series) or 1
        bw = 100.0 / (n * 1.5)
        bars, i = [], 0
        for si, s in enumerate(series):
            col = s.get("color") or _PALETTE[si % len(_PALETTE)]
            for v in s.get("data", []):
                bh = v / vmax * 80
                bx = i * bw * 1.5 + 5
                bars.append(f'<rect x="{bx}%" y="{90-bh}%" width="{bw}%" height="{bh}%" fill="{_esc(col)}"/>')
                i += 1
        inner += f'<svg width="100%" height="{h-24}" style="display:block;">{"".join(bars)}</svg>'
    else:
        report.warnings.append(f"chartType={obj.get('chartType')} → HTML placeholder")
        inner += f'<div style="color:#999;font-size:12px;padding:8px;">[{_esc(obj.get("chartType","chart"))} chart]</div>'
    return f'<div class="obj" style="{style}">{inner}</div>'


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
