"""SlideGraph 렌더러 계층 (설계서 §3, §7).

IR → 각 포맷. Phase 2: PPTX(편집가능). 후속: PDF/HTML/SVG.
"""
from .pptx import render_pptx, RenderReport
from .pdf import render_pdf, PdfRenderReport
from .html import render_html, HtmlRenderReport
from .svg import render_svg, SvgRenderReport

__all__ = ["render_pptx", "RenderReport", "render_pdf", "PdfRenderReport",
           "render_html", "HtmlRenderReport", "render_svg", "SvgRenderReport"]