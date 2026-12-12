"""Phase 5 PDF 렌더러 테스트 (설계서 §5.3).

핵심: 산출 PDF가 '통이미지'가 아니라 실텍스트/벡터로 구성되는가.
- 되읽어 실텍스트(검색 가능) 확인 — 한글 포함
- 페이지 전체 단일 raster image 가 아님(flatten 금지)
- flatten 문서 렌더 거부, 이미지 부재 placeholder
"""
import json
import os
import tempfile

import fitz

from slidegraph import render_pdf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")


def _render(name):
    doc = json.load(open(os.path.join(SAMPLES, name)))
    out = os.path.join(tempfile.mkdtemp(), name.replace(".json", ".pdf"))
    rep = render_pdf(doc, out, assets_dir=SAMPLES)
    return out, rep


def _text_of(pdf_path):
    """PyMuPDF는 공백을 U+00A0(nbsp)로 추출 — 정규화해서 비교."""
    d = fitz.open(pdf_path)
    return "\n".join(pg.get_text() for pg in d).replace("\xa0", " ")


def test_title_pdf_has_searchable_korean_text():
    out, rep = _render("01_title_slide.json")
    assert fitz.open(out).page_count == 1
    text = _text_of(out)
    assert "AI 기반 학습 분석 시스템" in text        # 실텍스트(검색/복사 가능) = §5.3
    assert rep.by_type.get("text", 0) >= 2


def test_pdf_is_not_flattened_single_image():
    # 페이지가 통이미지(=단일 풀페이지 raster)가 아니어야 한다.
    out, _ = _render("02_dashboard_slide.json")
    text = _text_of(out).strip()
    assert "학생 대시보드" in text                   # 텍스트가 살아있음
    assert len(text) > 10                            # 실텍스트 존재 = flatten 아님


def test_data_pdf_table_and_chart_text_preserved():
    out, rep = _render("03_data_slide.json")
    text = _text_of(out)
    assert "과목별 성취도 분석" in text
    assert "수학" in text and "향상폭" in text        # 표 셀이 실텍스트
    assert rep.by_type.get("table", 0) == 1 and rep.by_type.get("chart", 0) == 1


def test_flatten_rejected_before_pdf_render():
    doc = json.load(open(os.path.join(SAMPLES, "99_invalid_flatten.json")))
    out = os.path.join(tempfile.mkdtemp(), "flat.pdf")
    try:
        render_pdf(doc, out)
        assert False, "통이미지 문서가 렌더됨(거부 기대)"
    except ValueError as e:
        assert "FLATTEN_SINGLE_IMAGE" in str(e)
    assert not os.path.exists(out)


def test_missing_image_placeholder_text():
    out, rep = _render("02_dashboard_slide.json")   # student_dashboard.png 부재
    assert "[이미지]" in _text_of(out)
    assert any("placeholder" in w for w in rep.warnings)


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