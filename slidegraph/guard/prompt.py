"""생성 계약: system prompt + 출력 schema + few-shot (설계서 §6).

핵심 제약(호스트 LLM에 주입):
  1. 슬라이드를 하나의 이미지로 만들지 마라.
  2. 텍스트는 반드시 text 객체로 생성(이미지 안에 글자 넣지 마라).
  3. 도형은 shape, 배경은 background, 이미지는 image placeholder 로 분리.
  4. 출력은 SlideGraph JSON 하나만. 설명·마크다운·코드펜스 금지.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

from ..ir import load_schema, SCHEMA_ID

_SAMPLES_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "samples",
)

# 호스트 모델(GPT/Claude)에 주입할 생성 계약 본문.
SYSTEM_PROMPT = f"""\
당신은 프레젠테이션/문서 생성기입니다. 결과를 '이미지'로 그리지 말고,
편집 가능한 객체들의 설계도인 **SlideGraph JSON**(schema="{SCHEMA_ID}")으로만 출력하세요.

[절대 규칙]
1. 슬라이드를 하나의 이미지로 만들지 마세요. 슬라이드는 객체들의 조합입니다.
2. 모든 텍스트는 반드시 type:"text" 객체로 생성하세요. 텍스트를 이미지 안에 넣지 마세요.
3. 도형은 type:"shape", 배경은 slide.background, 그림은 type:"image"(source 참조)로 분리하세요.
   - image 는 실제 그림 파일 자리표시자입니다. 슬라이드 전체를 덮는 단일 image 금지.
4. 표는 type:"table", 차트는 type:"chart" 로 생성하세요(래스터 이미지로 만들지 마세요).

[좌표계]
- 좌상단 원점, 단위 px. 기준 캔버스 16:9 = 1280 x 720.
- 각 객체는 x,y,w,h(px). text 는 text/size(px)/weight/color 를 명시하세요.

[객체 타입] text · shape · image · icon · line · table · chart · group

[출력 형식]
- 오직 SlideGraph JSON 하나만 출력하세요. 설명 문장, 마크다운, ```json 코드펜스 모두 금지.
- 최상위 필드: schema, canvas, (선택 theme/meta), slides[].
- 반드시 schema="{SCHEMA_ID}" 로 시작하세요.

이 규약을 위반하면(예: 통이미지 슬라이드) 검증기가 거부하고 재생성을 요구합니다.
"""


@lru_cache(maxsize=1)
def _sample(name: str) -> dict:
    with open(os.path.join(_SAMPLES_DIR, name), encoding="utf-8") as f:
        return json.load(f)


def get_output_schema() -> dict:
    """SlideGraph JSON Schema(structured-output 계약용)."""
    return load_schema()


def get_fewshot_examples() -> list[dict]:
    """few-shot 예시(유효 SlideGraph 문서)."""
    return [_sample("01_title_slide.json"),
            _sample("02_dashboard_slide.json"),
            _sample("03_data_slide.json")]


def build_generation_contract(*, include_examples: bool = True,
                              include_schema: bool = False) -> str:
    """호스트 모델에 주입할 전체 지시문(system prompt + 예시[+schema])."""
    parts = [SYSTEM_PROMPT]
    if include_schema:
        parts.append("[JSON Schema]\n" + json.dumps(get_output_schema(), ensure_ascii=False))
    if include_examples:
        parts.append("[예시]")
        for ex in get_fewshot_examples():
            parts.append(json.dumps(ex, ensure_ascii=False))
    return "\n\n".join(parts)


def openai_response_format() -> dict:
    """OpenAI structured-output(response_format) 형태.

    주의: OpenAI strict json_schema 모드는 oneOf/allOf·부분 required 를 제한하므로,
    본 스키마는 strict=False(가이드)로 전달하고 서버측 validate+재생성 루프(Phase 1)로
    강건성을 확보한다. strict 필요 시 별도 단순화 스키마 필요.
    """
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "slidegraph",
            "schema": get_output_schema(),
            "strict": False,
        },
    }


def anthropic_tool_schema() -> dict:
    """Anthropic tool-use input_schema(=JSON Schema) 형태."""
    return {
        "name": "emit_slidegraph",
        "description": "편집가능 SlideGraph 문서를 제출한다. 통이미지 슬라이드 금지.",
        "input_schema": get_output_schema(),
    }