"""SlideGraph Plugin — end-to-end 데모.

호스트 LLM(GPT/Claude)이 생성했다고 가정한 3슬라이드 덱을
검증 → 4포맷(pptx/pdf/html/svg) 렌더까지 돌리고,
통이미지 차단 + 재생성 루프를 시연한다.

실행: PYTHONPATH=. ./venv/bin/python examples/demo_end_to_end.py
"""
import os

from slidegraph import (
    validate, validate_until_valid, render_pptx, render_pdf, render_html, render_svg,
)

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "demo")
os.makedirs(OUT, exist_ok=True)

# ── 호스트 LLM이 생성했다고 가정한 SlideGraph 덱 ──────────────
DECK = {
    "schema": "slidegraph.v0.1",
    "canvas": {"ratio": "16:9", "width": 1280, "height": 720, "unit": "px"},
    "theme": {"font": "Pretendard", "palette": ["#111827", "#2563EB", "#10B981"]},
    "meta": {"title": "SlideGraph 데모 덱"},
    "slides": [
        # 1) 표지
        {"id": "cover",
         "background": {"type": "gradient", "gradient": {
             "kind": "linear", "angle": 120,
             "stops": [{"color": "#2563EB", "at": 0}, {"color": "#0F172A", "at": 1}]}},
         "objects": [
             {"type": "text", "text": "SlideGraph Plugin", "x": 96, "y": 250, "w": 1088, "h": 90,
              "size": 56, "weight": "bold", "color": "#FFFFFF", "z": 10},
             {"type": "text", "text": "AI가 만든 슬라이드, 사람이 수정할 수 있게",
              "x": 96, "y": 356, "w": 1000, "h": 48, "size": 26, "color": "#BFDBFE", "z": 10},
             {"type": "line", "x1": 100, "y1": 236, "x2": 300, "y2": 236,
              "stroke": "#60A5FA", "strokeWidth": 5, "z": 9}]},
        # 2) 문제 vs 해법 (도형 + 텍스트 + 아이콘)
        {"id": "concept",
         "background": {"type": "solid", "color": "#F8FAFC"},
         "objects": [
             {"type": "text", "text": "예쁜데 수정 안 됨  →  구조적으로 해결",
              "x": 80, "y": 56, "w": 1120, "h": 60, "size": 32, "weight": "bold",
              "color": "#111827", "z": 10},
             {"type": "shape", "shape": "rounded_rect", "x": 80, "y": 160, "w": 520, "h": 360,
              "fill": "#FEE2E2", "radius": 20, "z": 1},
             {"type": "text", "text": "기존 (복원 방식)\n\n통이미지 → OCR → 추정 → 복원\n부정확 · 사후 · 어려움",
              "x": 112, "y": 200, "w": 456, "h": 280, "size": 22, "color": "#991B1B",
              "lineHeight": 1.5, "z": 2},
             {"type": "shape", "shape": "rounded_rect", "x": 680, "y": 160, "w": 520, "h": 360,
              "fill": "#DCFCE7", "radius": 20, "shadow": True, "z": 1},
             {"type": "text", "text": "SlideGraph (생성 규약)\n\n객체 생성 → 검증 → 렌더\n정확 · 사전 · 쉬움",
              "x": 712, "y": 200, "w": 456, "h": 280, "size": 22, "color": "#065F46",
              "lineHeight": 1.5, "z": 2},
             {"type": "icon", "icon": "arrow-right", "x": 610, "y": 320, "w": 60, "h": 60,
              "color": "#2563EB", "z": 3}]},
        # 3) 결과 (표 + 차트)
        {"id": "result",
         "background": {"type": "solid", "color": "#FFFFFF"},
         "objects": [
             {"type": "text", "text": "지원 출력 포맷 & 편집성", "x": 80, "y": 56, "w": 1120, "h": 60,
              "size": 32, "weight": "bold", "color": "#111827", "z": 10},
             {"type": "chart", "chartType": "bar", "x": 80, "y": 150, "w": 560, "h": 420,
              "categories": ["PPTX", "PDF", "HTML", "SVG"],
              "series": [{"name": "편집성 점수", "data": [95, 90, 98, 92], "color": "#2563EB"}],
              "legend": True, "title": "포맷별 편집성", "z": 5},
             {"type": "table", "x": 680, "y": 150, "w": 520, "h": 260, "rows": 5, "cols": 2,
              "border": True, "cells": [
                  {"row": 0, "col": 0, "text": "포맷", "header": True},
                  {"row": 0, "col": 1, "text": "편집 요소", "header": True},
                  {"row": 1, "col": 0, "text": "PPTX"}, {"row": 1, "col": 1, "text": "텍스트/표/차트"},
                  {"row": 2, "col": 0, "text": "PDF"}, {"row": 2, "col": 1, "text": "실텍스트/벡터"},
                  {"row": 3, "col": 0, "text": "HTML"}, {"row": 3, "col": 1, "text": "div/CSS"},
                  {"row": 4, "col": 0, "text": "SVG"}, {"row": 4, "col": 1, "text": "text/rect"}]},
             {"type": "text", "text": "* 모든 포맷에서 통이미지 flatten 금지",
              "x": 680, "y": 430, "w": 520, "h": 40, "size": 16, "color": "#6B7280", "z": 5}]},
    ],
}


def main():
    print("=" * 60)
    print("1) 검증")
    res = validate(DECK)
    print(f"   status={res.status}  슬라이드={len(DECK['slides'])}  위반={len(res.violations)}")
    assert res.ok

    print("\n2) 4포맷 렌더")
    for fmt, fn in [("pptx", render_pptx), ("pdf", render_pdf),
                    ("html", render_html), ("svg", render_svg)]:
        out = os.path.join(OUT, f"slidegraph_demo.{fmt}")
        rep = fn(DECK, out, assets_dir=None)
        size = os.path.getsize(out)
        print(f"   [{fmt:4}] {out}  ({size:,} bytes, objects={rep.objects})")

    print("\n3) 통이미지 차단 시연")
    flat = {"schema": "slidegraph.v0.1",
            "canvas": {"width": 1280, "height": 720},
            "slides": [{"id": "x", "objects": [
                {"type": "image", "source": "whole.png", "x": 0, "y": 0, "w": 1280, "h": 720}]}]}
    fr = validate(flat)
    print(f"   통이미지 문서 → status={fr.status}, 사유={[v.code for v in fr.violations]}")

    print("\n4) 재생성 루프(자가교정) 시연")
    calls = {"n": 0}
    def generate(feedback):
        calls["n"] += 1
        if feedback is None:
            return flat                       # 1차: 통이미지(위반)
        return DECK                           # 피드백 받고 교정
    loop = validate_until_valid(generate, max_retries=2)
    print(f"   생성 {calls['n']}회 → 최종 {'통과' if loop.success else '실패'} (attempts={loop.attempts})")

    print("\n" + "=" * 60)
    print(f"완료. 산출물 폴더: {OUT}")


if __name__ == "__main__":
    main()
