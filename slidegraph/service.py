"""어댑터 공유 코어 (설계서 §8.5).

MCP 서버와 HTTP 서버가 동일하게 호출하는 validate→render 함수.
반환값은 JSON 직렬화 가능한 dict(어댑터는 입출력 껍데기만 담당).
"""
from __future__ import annotations

from typing import Optional

from .validator import validate, ValidatorConfig
from .guard import build_generation_contract, get_output_schema, SYSTEM_PROMPT


def contract(*, include_examples: bool = True, include_schema: bool = False) -> dict:
    """호스트 모델용 생성 계약 + 스키마."""
    return {
        "system_prompt": SYSTEM_PROMPT,
        "instructions": build_generation_contract(
            include_examples=include_examples, include_schema=include_schema),
        "schema": get_output_schema(),
    }


def validate_doc(doc: dict, config: Optional[ValidatorConfig] = None) -> dict:
    res = validate(doc, config)
    return {
        "status": res.status,
        "ok": res.ok,
        "violations": [
            {"code": v.code, "message": v.message, "severity": v.severity, "slide": v.slide}
            for v in res.violations
        ],
        "rewrite_hint": res.rewrite_hint(),
    }


def render_doc(doc: dict, output_path: str, *, assets_dir: Optional[str] = None,
               fmt: str = "pptx") -> dict:
    """검증 통과 후 렌더. 실패 시 status=reject + 위반 반환(예외 대신 구조화)."""
    v = validate_doc(doc)
    if not v["ok"]:
        return {"status": "reject", "output_path": None, "validation": v}

    if fmt == "pptx":
        from .render import render_pptx as _render
    elif fmt == "pdf":
        from .render import render_pdf as _render
    elif fmt == "html":
        from .render import render_html as _render
    elif fmt == "svg":
        from .render import render_svg as _render
    else:
        raise ValueError(f"미지원 포맷(pptx/pdf/html/svg): {fmt}")

    rep = _render(doc, output_path, assets_dir=assets_dir, validate_first=False)
    return {
        "status": "ok",
        "format": fmt,
        "output_path": rep.output_path,
        "report": {
            "slides": rep.slides,
            "objects": rep.objects,
            "by_type": rep.by_type,
            "warnings": rep.warnings,
        },
        "validation": v,
    }