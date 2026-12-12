"""SlideGraph 스키마 v0.1 회귀 테스트.

- 스키마 자체가 draft 2020-12 메타스키마에 유효
- samples/ 유효 문서는 스키마 통과
- 의도적 오류 문서는 스키마에서 거부(스키마 teeth 확인)

실행: ./venv/bin/python -m pytest tests/ -q   (jsonschema 필요)
     또는  ./venv/bin/python tests/test_schema_v0_1.py
"""
import json
import os
import glob

from jsonschema import Draft202012Validator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = json.load(open(os.path.join(ROOT, "schema", "slidegraph.v0.1.json")))
V = Draft202012Validator(SCHEMA)


def _base():
    return {
        "schema": "slidegraph.v0.1",
        "canvas": {"ratio": "16:9", "width": 1280, "height": 720, "unit": "px"},
        "slides": [{"id": "s1", "objects": []}],
    }


def _with_obj(obj):
    d = _base()
    d["slides"][0]["objects"] = [obj]
    return d


def test_schema_is_valid_metaschema():
    Draft202012Validator.check_schema(SCHEMA)


def test_valid_samples_pass():
    for path in sorted(glob.glob(os.path.join(ROOT, "samples", "*.json"))):
        doc = json.load(open(path))
        errors = list(V.iter_errors(doc))
        assert not errors, f"{path} 예상외 스키마 오류: {[e.message for e in errors]}"


# ── 스키마 teeth: 아래는 전부 거부되어야 함 ──────────────────────

def _invalid(doc, why):
    errors = list(V.iter_errors(doc))
    assert errors, f"거부 기대했으나 통과함: {why}"


def test_reject_wrong_schema_const():
    d = _base(); d["schema"] = "slidegraph.v9"
    _invalid(d, "schema const 불일치")


def test_reject_unknown_object_type():
    _invalid(_with_obj({"type": "video", "x": 0, "y": 0, "w": 10, "h": 10, "src": "x"}),
             "미지원 객체 타입")


def test_reject_text_without_text():
    _invalid(_with_obj({"type": "text", "x": 0, "y": 0, "w": 10, "h": 10}),
             "text 객체에 text 필드 없음")


def test_reject_shape_without_shape():
    _invalid(_with_obj({"type": "shape", "x": 0, "y": 0, "w": 10, "h": 10}),
             "shape 객체에 shape 필드 없음")


def test_reject_box_missing_dims():
    _invalid(_with_obj({"type": "image", "source": "a.png", "x": 0, "y": 0}),
             "box 객체에 w/h 없음")


def test_reject_bad_color():
    _invalid(_with_obj({"type": "text", "text": "x", "x": 0, "y": 0, "w": 10, "h": 10,
                        "color": "#xyz"}),
             "잘못된 헥사 색상")


def test_reject_unknown_property():
    _invalid(_with_obj({"type": "text", "text": "x", "x": 0, "y": 0, "w": 10, "h": 10,
                        "bogus": 1}),
             "정의되지 않은 속성(additionalProperties:false)")


def test_reject_no_slides():
    d = _base(); d["slides"] = []
    _invalid(d, "슬라이드 0개(minItems:1)")


def test_reject_negative_size():
    _invalid(_with_obj({"type": "image", "source": "a.png", "x": 0, "y": 0, "w": -5, "h": 10}),
             "폭 음수(exclusiveMinimum:0)")


if __name__ == "__main__":
    fns = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    passed = 0
    for fn in fns:
        try:
            fn(); passed += 1; print(f"[PASS] {fn.__name__}")
        except AssertionError as e:
            print(f"[FAIL] {fn.__name__}: {e}")
    print(f"\n{passed}/{len(fns)} passed")
