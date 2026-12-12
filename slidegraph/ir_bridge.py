"""IR 수렴 브리지 (설계서 §4.5, §9).

SlideGraph(authoring 프로파일: px 좌표 x,y,w,h + 리치 스타일)와
pdf-layer-rebuilder manifest(reconstruction 프로파일: PDF-point bbox + snapshot/confidence)를
하나의 IR 가족으로 잇는다. 여기서는 그 수렴의 결정적 조각 = 기하 변환과
authoring→reconstruction 매핑(source=generated/editable=true)을 제공한다.

전체 document.ir.v1 병합(리빌더 Manifest dataclass 흡수)은 후속.
"""
from __future__ import annotations

from typing import Optional

# 논리 px(96/inch) → PDF point(72/inch)
PT_PER_PX = 0.75


def box_to_bbox(obj: dict, scale: float = PT_PER_PX) -> list[float]:
    """SlideGraph x,y,w,h(px) → manifest bbox [x0,y0,x1,y1](pt)."""
    x, y = float(obj["x"]), float(obj["y"])
    w, h = float(obj["w"]), float(obj["h"])
    return [x * scale, y * scale, (x + w) * scale, (y + h) * scale]


def bbox_to_box(bbox: list[float], scale: float = PT_PER_PX) -> dict:
    """manifest bbox [x0,y0,x1,y1](pt) → SlideGraph x,y,w,h(px)."""
    x0, y0, x1, y1 = (float(v) for v in bbox)
    inv = 1.0 / scale
    return {"x": x0 * inv, "y": y0 * inv, "w": (x1 - x0) * inv, "h": (y1 - y0) * inv}


def to_manifest_text_blocks(doc: dict) -> list[dict]:
    """SlideGraph text 객체 → manifest TextBlock dict(reconstruction 프로파일).

    생성 문서이므로 confidence=1.0, source="generated", editable=True.
    리빌더 exporter(export_pptx/rebuild_pdf)에 그대로 태울 수 있는 형태.
    """
    blocks = []
    for slide in doc.get("slides", []):
        for obj in _iter_objects(slide.get("objects", [])):
            if obj.get("type") != "text":
                continue
            blocks.append({
                "text": obj.get("text", ""),
                "bbox": box_to_bbox(obj),
                "confidence": 1.0,
                "source": "generated",
                "font_candidate": obj.get("font"),
                "font_size": (obj.get("size") * PT_PER_PX) if obj.get("size") else None,
                "editable": True,
            })
    return blocks


def to_document_ir(doc: dict) -> dict:
    """SlideGraph → 중립 document.ir(v1 초안) — 수렴 대상 형태.

    페이지 단위 + pt 좌표 + 객체 유형 보존. rebuilder manifest 와 필드 정렬.
    """
    canvas = doc.get("canvas", {})
    cw = float(canvas.get("width", 1280)) * PT_PER_PX
    ch = float(canvas.get("height", 720)) * PT_PER_PX
    pages = []
    for i, slide in enumerate(doc.get("slides", [])):
        objects = []
        for obj in _iter_objects(slide.get("objects", [])):
            t = obj.get("type")
            entry = {"type": t, "editable": True, "source": "generated"}
            if t == "line":
                entry["bbox"] = [obj.get("x1", 0) * PT_PER_PX, obj.get("y1", 0) * PT_PER_PX,
                                 obj.get("x2", 0) * PT_PER_PX, obj.get("y2", 0) * PT_PER_PX]
            elif all(k in obj for k in ("x", "y", "w", "h")):
                entry["bbox"] = box_to_bbox(obj)
            if t == "text":
                entry["text"] = obj.get("text", "")
            objects.append(entry)
        pages.append({"page_number": i + 1, "width": cw, "height": ch, "objects": objects})
    return {
        "schema": "document.ir.v1-draft",
        "profile": "authoring",
        "unit": "pt",
        "origin": doc.get("schema"),
        "pages": pages,
    }


def _iter_objects(objects):
    for o in objects or []:
        if o.get("type") == "group":
            # 그룹 오프셋 적용해 전개
            gx, gy = float(o.get("x", 0)), float(o.get("y", 0))
            for c in _iter_objects(o.get("children", [])):
                c = dict(c)
                for kx, ky in (("x", "y"), ("x1", "y1"), ("x2", "y2")):
                    if kx in c:
                        c[kx] = c[kx] + gx
                    if ky in c:
                        c[ky] = c[ky] + gy
                yield c
        else:
            yield o
