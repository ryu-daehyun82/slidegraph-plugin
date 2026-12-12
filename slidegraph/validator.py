"""SlideGraph Validator — flatten 차단이 존재 이유 (설계서 §5).

통과한 IR만 렌더링된다. 아래 규칙 위반 시 reject → 재생성 요구.

규칙(§5.1):
  ① FLATTEN_SINGLE_IMAGE  슬라이드가 image 객체 1개뿐 = 통이미지
  ② IMAGE_DOMINATES        단일 이미지가 캔버스 대부분을 덮음(1큰이미지+작은로고 우회 차단)
  ② TEXT_AS_IMAGE          이미지가 슬라이드를 지배하는데 네이티브 텍스트/표/차트 0 = 텍스트 이미지화 의심
  ③ EMPTY_SLIDE / TOO_FEW_OBJECTS  유의미 객체 부족
  ④ SCHEMA_INVALID         JSON Schema 위반
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from .ir import validate_schema

# 텍스트를 담을 수 있는(=편집 가능한 콘텐츠) 네이티브 객체
_TEXT_BEARING = {"text", "table", "chart"}


@dataclass
class Violation:
    code: str                       # 규칙 코드
    message: str                    # 사람이 읽는 사유
    severity: str = "error"         # error(reject) | warning
    slide: Optional[int] = None     # 슬라이드 인덱스(문서 레벨이면 None)


@dataclass
class ValidatorConfig:
    min_objects: int = 1                       # 슬라이드당 최소 유의미 객체 수
    single_image_coverage_reject: float = 0.85  # 단일 이미지 커버리지 ≥ → flatten
    slide_image_coverage_reject: float = 0.90   # 슬라이드 총 이미지 커버리지 ≥ & 텍스트류 0 → flatten


@dataclass
class ValidationResult:
    status: str                                 # "pass" | "reject"
    violations: list[Violation] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status == "pass"

    @property
    def errors(self) -> list[Violation]:
        return [v for v in self.violations if v.severity == "error"]

    def rewrite_hint(self) -> str:
        """재생성 시 LLM에 재주입할 위반 요약 + 교정 지시."""
        if not self.errors:
            return ""
        lines = ["이전 SlideGraph 출력이 규약을 위반했습니다. 아래를 고쳐 다시 생성하세요:"]
        for v in self.errors:
            where = f"슬라이드 #{v.slide}" if v.slide is not None else "문서"
            lines.append(f"- [{v.code}] {where}: {v.message}")
        lines.append("규칙: 슬라이드는 이미지 한 장이 아니라 편집가능 객체(text/shape/image/…)의 조합이어야 하고, "
                     "텍스트는 반드시 text 객체로 생성하세요(이미지 안에 글자를 넣지 마세요).")
        return "\n".join(lines)


def _clip_area(obj: dict, cw: float, ch: float) -> float:
    """객체 박스를 캔버스로 클립한 면적."""
    x = float(obj.get("x", 0)); y = float(obj.get("y", 0))
    w = float(obj.get("w", 0)); h = float(obj.get("h", 0))
    x0, y0 = max(0.0, x), max(0.0, y)
    x1, y1 = min(cw, x + w), min(ch, y + h)
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def _flatten_objects(objects: list[dict]) -> list[dict]:
    """group 재귀 전개(유의미 객체 카운트용)."""
    out = []
    for o in objects or []:
        if o.get("type") == "group":
            out.extend(_flatten_objects(o.get("children", [])))
        else:
            out.append(o)
    return out


def validate(doc: dict, config: Optional[ValidatorConfig] = None) -> ValidationResult:
    """SlideGraph 문서 검증. 스키마 → 의미 규칙 순."""
    cfg = config or ValidatorConfig()
    violations: list[Violation] = []

    # ④ 스키마 검증 먼저 — 실패 시 구조 신뢰 불가라 조기 reject
    schema_errs = validate_schema(doc)
    if schema_errs:
        for m in schema_errs[:10]:
            violations.append(Violation("SCHEMA_INVALID", m, "error"))
        return ValidationResult("reject", violations)

    canvas = doc.get("canvas", {})
    cw = float(canvas.get("width", 1280)) or 1280.0
    ch = float(canvas.get("height", 720)) or 720.0
    canvas_area = cw * ch

    for idx, slide in enumerate(doc.get("slides", [])):
        raw_objs = slide.get("objects", []) or []
        objs = _flatten_objects(raw_objs)

        # ③ 빈 슬라이드 / 최소 객체 수
        if len(objs) == 0:
            violations.append(Violation("EMPTY_SLIDE", "객체가 없는 빈 슬라이드", "error", idx))
            continue
        if len(objs) < cfg.min_objects:
            violations.append(Violation(
                "TOO_FEW_OBJECTS",
                f"유의미 객체 {len(objs)}개 < 최소 {cfg.min_objects}개", "error", idx))

        images = [o for o in objs if o.get("type") == "image"]
        text_bearing = [o for o in objs if o.get("type") in _TEXT_BEARING]

        # ① 통이미지: image 객체 하나뿐
        if len(objs) == 1 and objs[0].get("type") == "image":
            violations.append(Violation(
                "FLATTEN_SINGLE_IMAGE",
                "슬라이드가 image 객체 1개뿐(통이미지). 편집가능 객체로 분해 필요", "error", idx))
            continue

        # ② 단일 이미지 지배(작은 로고로 규칙① 우회 차단)
        for im in images:
            cov = _clip_area(im, cw, ch) / canvas_area if canvas_area else 0.0
            if cov >= cfg.single_image_coverage_reject:
                violations.append(Violation(
                    "IMAGE_DOMINATES",
                    f"이미지 하나가 캔버스의 {cov*100:.0f}%를 덮음(통이미지 우회 의심)",
                    "error", idx))
                break

        # ② 텍스트 이미지화: 이미지가 슬라이드를 덮는데 네이티브 텍스트/표/차트 0
        if images and not text_bearing:
            total_img_cov = sum(_clip_area(im, cw, ch) for im in images) / canvas_area if canvas_area else 0.0
            if total_img_cov >= cfg.slide_image_coverage_reject:
                violations.append(Violation(
                    "TEXT_AS_IMAGE",
                    "이미지가 슬라이드 대부분을 덮는데 편집가능 텍스트가 전무(텍스트 이미지화 의심)",
                    "error", idx))

    status = "reject" if any(v.severity == "error" for v in violations) else "pass"
    return ValidationResult(status, violations)


# ── 재생성 루프 (§5.2) ────────────────────────────────────────

@dataclass
class LoopResult:
    doc: dict
    result: ValidationResult
    attempts: int          # 총 생성 횟수(1=첫 시도만)
    success: bool


def validate_until_valid(
    generate: Callable[[Optional[str]], dict],
    config: Optional[ValidatorConfig] = None,
    max_retries: int = 2,
) -> LoopResult:
    """생성→검증→(실패 시 위반 피드백 재주입)→재생성 루프.

    generate(feedback): feedback(str|None)를 받아 SlideGraph 문서(dict)를 반환하는 콜러블.
                        첫 호출은 feedback=None. 이후엔 직전 위반 요약을 전달.
    max_retries: 재시도 횟수(총 시도 = max_retries+1). 초과 시 마지막 결과를 실패로 반환(무단 통과 금지).
    """
    feedback: Optional[str] = None
    doc: dict = {}
    result = ValidationResult("reject", [])
    for attempt in range(max_retries + 1):
        doc = generate(feedback)
        result = validate(doc, config)
        if result.ok:
            return LoopResult(doc, result, attempt + 1, True)
        feedback = result.rewrite_hint()
    return LoopResult(doc, result, max_retries + 1, False)