"""Generation Guard (Phase 3, 설계서 §6).

호스트 LLM(GPT/Claude)이 SlideGraph JSON만 생성하도록 강제하는 '생성 계약'.
외부 LLM API를 호출하지 않는다 — 플러그인이 GPT/Claude 안에서 도구로 동작하므로
생성 주체는 호스트 모델 자신이다. 이 모듈은 그 호스트 모델에 주입할
system prompt · 출력 JSON schema · few-shot 예시를 제공한다.

두 배포 어댑터가 공유:
  - Claude 플러그인(MCP): 도구 description + input_schema 로 사용
  - GPT 플러그인(Actions): Custom GPT instructions + OpenAPI requestBody schema 로 사용
"""
from .prompt import (
    SYSTEM_PROMPT,
    build_generation_contract,
    get_output_schema,
    get_fewshot_examples,
    openai_response_format,
    anthropic_tool_schema,
)

__all__ = [
    "SYSTEM_PROMPT",
    "build_generation_contract",
    "get_output_schema",
    "get_fewshot_examples",
    "openai_response_format",
    "anthropic_tool_schema",
]