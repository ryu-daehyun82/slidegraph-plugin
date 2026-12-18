"""SlideGraph 렌더러 계층 (설계서 §3, §7).

IR → 각 포맷. Phase 2: PPTX(편집가능). 후속: PDF/HTML/SVG.
"""
from .pptx import render_pptx, RenderReport
from .html import render_html, HtmlRenderReport
from .svg import render_svg, SvgRenderReport

__all__ = ["render_pptx", "RenderReport", "render_pdf", "PdfRenderReport",
           "render_html", "HtmlRenderReport", "render_svg", "SvgRenderReport"]


def __getattr__(name: str):
    if name in ("render_pdf", "PdfRenderReport"):
        from . import pdf
        return getattr(pdf, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
