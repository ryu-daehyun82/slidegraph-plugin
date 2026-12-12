"""Phase 2 PPTX 렌더러 테스트.

핵심 검증: 산출 .pptx가 '통이미지'가 아니라 편집가능 객체로 구성되는가.
- 산출물을 python-pptx로 되읽어 실텍스트/표/차트 존재 확인
- flatten 문서는 렌더 거부(validate_first)
- 이미지 부재 시 placeholder(빈 화면 방지)
"""
import json
import os
import tempfile

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from slidegraph import render_pptx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")


def _render(name):
    doc = json.load(open(os.path.join(SAMPLES, name)))
    out = os.path.join(tempfile.mkdtemp(), name.replace(".json", ".pptx"))
    report = render_pptx(doc, out, assets_dir=SAMPLES)
    return out, report


def _all_text(prs):
    txt = []
    for slide in prs.slides:
        for sh in slide.shapes:
            if sh.has_text_frame:
                txt.append(sh.text_frame.text)
    return "\n".join(txt)


def test_title_slide_has_editable_text():
    out, rep = _render("01_title_slide.json")
    prs = Presentation(out)
    assert len(prs.slides) == 1
    body = _all_text(prs)
    assert "AI 기반 학습 분석 시스템" in body      # 실텍스트로 편집가능
    assert rep.by_type.get("text", 0) >= 2


def test_dashboard_slide_shapes_and_image_placeholder():
    out, rep = _render("02_dashboard_slide.json")
    prs = Presentation(out)
    slide = prs.slides[0]
    kinds = [sh.shape_type for sh in slide.shapes]
    # 카드(AutoShape) + 이미지 placeholder(파일 부재) 존재
    assert any(k == MSO_SHAPE_TYPE.AUTO_SHAPE for k in kinds)
    assert "학생 대시보드" in _all_text(prs)
    assert rep.by_type.get("shape", 0) >= 2
    assert rep.by_type.get("image", 0) >= 1
    assert any("placeholder" in w for w in rep.warnings)   # 부재 이미지 정직 표기


def test_data_slide_native_table_and_chart():
    out, rep = _render("03_data_slide.json")
    prs = Presentation(out)
    slide = prs.slides[0]
    has_table = any(sh.has_table for sh in slide.shapes)
    has_chart = any(sh.has_chart for sh in slide.shapes)
    assert has_table, "네이티브 표 없음"
    assert has_chart, "네이티브 차트 없음"
    # 표 셀이 실텍스트인지
    tbl = next(sh.table for sh in slide.shapes if sh.has_table)
    assert tbl.cell(0, 0).text == "과목"
    assert rep.by_type.get("chart", 0) == 1


def test_flatten_is_rejected_before_render():
    doc = json.load(open(os.path.join(SAMPLES, "99_invalid_flatten.json")))
    out = os.path.join(tempfile.mkdtemp(), "flat.pptx")
    try:
        render_pptx(doc, out)
        assert False, "통이미지 문서가 렌더됨(거부 기대)"
    except ValueError as e:
        assert "FLATTEN_SINGLE_IMAGE" in str(e)
    assert not os.path.exists(out)


def test_group_offset_applied():
    doc = {
        "schema": "slidegraph.v0.1",
        "canvas": {"ratio": "16:9", "width": 1280, "height": 720, "unit": "px"},
        "slides": [{"id": "s1", "objects": [
            {"type": "group", "x": 100, "y": 50, "children": [
                {"type": "text", "text": "그룹 자식", "x": 0, "y": 0, "w": 300, "h": 40},
            ]},
            {"type": "shape", "shape": "rect", "x": 0, "y": 0, "w": 50, "h": 50, "fill": "#000000"},
        ]}],
    }
    out = os.path.join(tempfile.mkdtemp(), "grp.pptx")
    rep = render_pptx(doc, out)
    prs = Presentation(out)
    # 그룹 자식 텍스트박스가 오프셋(100px≈952500EMU) 반영됐는지
    tb = next(sh for sh in prs.slides[0].shapes if sh.has_text_frame and "그룹 자식" in sh.text_frame.text)
    assert abs(int(tb.left) - 100 * 9525) < 9525    # ~100px 오프셋
    assert rep.by_type.get("text") == 1 and rep.by_type.get("shape") == 1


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