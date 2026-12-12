"""Phase 3 Generation Guard 테스트 (설계서 §6).

생성 계약이 (a) 핵심 규칙을 담고 (b) 스스로 모순 없는지(few-shot 예시가
Validator를 통과) (c) 어댑터용 schema 형태가 온전한지 확인.
"""
from slidegraph import (
    SYSTEM_PROMPT, build_generation_contract,
    get_output_schema, get_fewshot_examples, validate,
)
from slidegraph.guard import openai_response_format, anthropic_tool_schema


def test_system_prompt_encodes_core_rules():
    p = SYSTEM_PROMPT
    assert "slidegraph.v0.1" in p
    assert "하나의 이미지로 만들지" in p          # 통이미지 금지
    assert 'type:"text"' in p                     # 텍스트는 text 객체
    assert "1280 x 720" in p                      # 좌표계
    assert "코드펜스" in p or "```" in p           # JSON만 출력


def test_output_schema_is_slidegraph():
    s = get_output_schema()
    assert s["properties"]["schema"]["const"] == "slidegraph.v0.1"
    assert "slides" in s["required"]


def test_fewshot_examples_are_self_consistent():
    # 계약이 제시하는 예시는 반드시 Validator를 통과해야 한다(자기모순 금지).
    examples = get_fewshot_examples()
    assert len(examples) == 3
    for ex in examples:
        res = validate(ex)
        assert res.ok, f"few-shot 예시가 Validator 위반: {[v.code for v in res.violations]}"


def test_contract_includes_examples_and_schema():
    c = build_generation_contract(include_examples=True, include_schema=True)
    assert "[예시]" in c and "[JSON Schema]" in c
    assert "AI 기반 학습 분석 시스템" in c          # 예시 본문 포함
    # 기본은 스키마 제외(토큰 절약)
    assert "[JSON Schema]" not in build_generation_contract()


def test_adapter_schema_shapes():
    rf = openai_response_format()
    assert rf["type"] == "json_schema"
    assert rf["json_schema"]["schema"]["properties"]["schema"]["const"] == "slidegraph.v0.1"
    ts = anthropic_tool_schema()
    assert ts["name"] == "emit_slidegraph"
    assert ts["input_schema"]["required"] == ["schema", "canvas", "slides"]


if __name__ == "__main__":
    fns = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    passed = 0
    for fn in fns:
        try:
            fn(); passed += 1; print(f"[PASS] {fn.__name__}")
        except AssertionError as e:
            print(f"[FAIL] {fn.__name__}: {e}")
        except Exception as e:  # noqa
            import traceback; traceback.print_exc()
            print(f"[ERROR] {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{passed}/{len(fns)} passed")