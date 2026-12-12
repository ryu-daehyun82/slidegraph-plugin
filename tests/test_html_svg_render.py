"""Phase 6 HTML/SVG 렌더러 + IR 브리지 테스트.

핵심: HTML/SVG도 통이미지가 아니라 실텍스트/네이티브 요소로 구성.
"""
import json
import os
import tempfile
from xml.dom import minidom

from slidegraph import render_html, render_svg
from slidegraph.ir_bridge import box_to_bbox, bbox_to_box, to_manifest_text_blocks, to_document_ir

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")


def _doc(name):
    return json.load(open(os.path.join(SAMPLES, name)))


def _render(fn, name, ext):
    out = os.path.join(tempfile.mkdtemp(), name.replace(".json", ext))
    rep = fn(_doc(name), out, assets_dir=SAMPLES)
    return out, rep, open(out, encoding="utf-8").read()


# ── HTML ───────────────────────────────────────────────────

def test_html_has_real_text_and_gradient():
    out, rep, src = _render(render_html, "01_title_slide.json", ".html")
    assert "AI 기반 학습 분석 시스템" in src          # 실텍스트
    assert "linear-gradient(" in src                  # 그라디언트 완전 지원
    assert "<section" in src and 'width:1280px' in src


def test_html_table_and_image_placeholder():
    out, rep, src = _render(render_html, "02_dashboard_slide.json", ".html")
    assert "학생 대시보드" in src
    assert "[이미지]" in src                            # 부재 이미지 정직 표기
    assert rep.by_type.get("shape", 0) >= 2


def test_html_data_native_table():
    out, rep, src = _render(render_html, "03_data_slide.json", ".html")
    assert "<table" in src and "과목" in src
    assert "<svg" in src                               # bar chart 인라인 svg


def test_html_reject_flatten():
    try:
        render_html(_doc("99_invalid_flatten.json"), os.path.join(tempfile.mkdtemp(), "f.html"))
        assert False
    except ValueError as e:
        assert "FLATTEN_SINGLE_IMAGE" in str(e)


# ── SVG ────────────────────────────────────────────────────

def test_svg_is_wellformed_xml_with_text():
    out, rep, src = _render(render_svg, "01_title_slide.json", ".svg")
    minidom.parseString(src)                           # 잘 구성된 XML
    assert "<text" in src and "AI 기반 학습 분석 시스템" in src
    assert src.strip().startswith("<svg")


def test_svg_data_slide_wellformed():
    out, rep, src = _render(render_svg, "03_data_slide.json", ".svg")
    minidom.parseString(src)
    assert "<rect" in src and "과목별 성취도 분석" in src
    assert rep.by_type.get("table") == 1 and rep.by_type.get("chart") == 1


def test_svg_reject_flatten():
    try:
        render_svg(_doc("99_invalid_flatten.json"), os.path.join(tempfile.mkdtemp(), "f.svg"))
        assert False
    except ValueError as e:
        assert "FLATTEN_SINGLE_IMAGE" in str(e)


# ── IR 브리지 (§4.5) ───────────────────────────────────────

def test_geometry_roundtrip():
    obj = {"x": 80, "y": 60, "w": 900, "h": 70}
    bbox = box_to_bbox(obj)
    assert bbox == [60.0, 45.0, 735.0, 97.5]           # ×0.75
    back = bbox_to_box(bbox)
    for k in ("x", "y", "w", "h"):
        assert abs(back[k] - obj[k]) < 1e-6            # 무손실 왕복


def test_to_manifest_text_blocks():
    blocks = to_manifest_text_blocks(_doc("01_title_slide.json"))
    assert len(blocks) == 2
    b = blocks[0]
    assert b["source"] == "generated" and b["editable"] is True and b["confidence"] == 1.0
    assert len(b["bbox"]) == 4


def test_to_document_ir():
    ir = to_document_ir(_doc("02_dashboard_slide.json"))
    assert ir["schema"] == "document.ir.v1-draft" and ir["unit"] == "pt"
    assert ir["pages"][0]["width"] == 1280 * 0.75
    types = {o["type"] for o in ir["pages"][0]["objects"]}
    assert {"text", "shape", "image"} <= types
    assert all(o["source"] == "generated" for o in ir["pages"][0]["objects"])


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
