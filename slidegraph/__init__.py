"""SlideGraph Plugin — 생성규약형 편집가능 문서 엔진 코어.

Phase 1 공개 API:
    validate(doc, config=None) -> ValidationResult
    validate_until_valid(generate, config=None, max_retries=2) -> LoopResult
"""
from .ir import load_schema, validate_schema, SCHEMA_ID
from .validator import (
    validate,
    validate_until_valid,
    ValidatorConfig,
    ValidationResult,
    Violation,
    LoopResult,
)


from .guard import (
    SYSTEM_PROMPT,
    build_generation_contract,
    get_output_schema,
    get_fewshot_examples,
)


def render_pptx(*args, **kwargs):
    """SlideGraph → 편집가능 PPTX (lazy import; python-pptx 필요)."""
    from .render import render_pptx as _r
    return _r(*args, **kwargs)


def render_pdf(*args, **kwargs):
    """SlideGraph → 편집가능 PDF (lazy import; pymupdf 필요)."""
    from .render import render_pdf as _r
    return _r(*args, **kwargs)


def render_html(*args, **kwargs):
    """SlideGraph → HTML (의존성 없음)."""
    from .render import render_html as _r
    return _r(*args, **kwargs)


def render_svg(*args, **kwargs):
    """SlideGraph → SVG (의존성 없음)."""
    from .render import render_svg as _r
    return _r(*args, **kwargs)


__all__ = [
    "load_schema", "validate_schema", "SCHEMA_ID",
    "validate", "validate_until_valid",
    "ValidatorConfig", "ValidationResult", "Violation", "LoopResult",
    "render_pptx", "render_pdf", "render_html", "render_svg",
    "SYSTEM_PROMPT", "build_generation_contract",
    "get_output_schema", "get_fewshot_examples",
]