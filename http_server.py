"""SlideGraph Plugin — GPT Actions HTTP 서버 (Phase 4b, 설계서 §8.5).

FastAPI + OpenAPI. Custom GPT Actions 가 /openapi.json 을 임포트해 호출.
동일 코어(validate→render)를 REST 로 노출한다.

엔드포인트:
  GET  /contract          생성 계약(system prompt + 스키마 + 예시)
  POST /validate          SlideGraph 검증
  POST /render            검증 통과 → .pptx 생성, file_id 반환
  GET  /download/{id}     생성된 .pptx 다운로드
  GET  /openapi.json      OpenAPI 스펙(FastAPI 자동)

실행: ./venv/bin/uvicorn http_server:app --host 0.0.0.0 --port 8080
"""
from __future__ import annotations

import os
import tempfile
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from slidegraph.service import contract as build_contract, validate_doc, render_doc

app = FastAPI(
    title="SlideGraph Plugin",
    version="0.1.0",
    description="생성형 AI가 슬라이드를 통이미지가 아닌 편집가능 객체로 생성하도록 강제하는 플러그인. "
                "SlideGraph JSON → 검증 → 편집가능 PPTX.",
)

_OUT_DIR = os.path.join(tempfile.gettempdir(), "slidegraph_out")
os.makedirs(_OUT_DIR, exist_ok=True)


class DocRequest(BaseModel):
    document: dict = Field(..., description="SlideGraph 문서(schema=slidegraph.v0.1)")


class RenderRequest(DocRequest):
    format: str = Field("pptx", description="출력 포맷: pptx | pdf | html | svg")
    assets_dir: str | None = Field(None, description="image source 상대경로 기준 디렉토리")


_MIME = {
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "pdf": "application/pdf",
    "html": "text/html; charset=utf-8",
    "svg": "image/svg+xml",
}


@app.get("/contract", operation_id="getContract",
         summary="SlideGraph 생성 계약 반환")
def get_contract(include_examples: bool = True, include_schema: bool = False):
    """슬라이드를 편집가능 객체로 생성하는 규약 + JSON 스키마 + 예시. 문서 생성 전 참조."""
    return build_contract(include_examples=include_examples, include_schema=include_schema)


@app.post("/validate", operation_id="validateSlideGraph",
          summary="SlideGraph 문서 검증(통이미지 등 reject)")
def post_validate(req: DocRequest):
    """통이미지·텍스트 이미지화·빈 슬라이드·스키마 위반을 검증하고 교정 힌트를 반환."""
    return validate_doc(req.document)


@app.post("/render", operation_id="renderSlideGraph",
          summary="검증 통과 문서를 편집가능 PPTX로 렌더")
def post_render(req: RenderRequest):
    """검증 후 pptx/pdf 생성. 성공 시 file_id·download_url·report, 실패 시 status=reject."""
    fmt = req.format if req.format in _MIME else "pptx"
    file_id = uuid.uuid4().hex
    out = os.path.join(_OUT_DIR, f"{file_id}.{fmt}")
    result = render_doc(req.document, out, assets_dir=req.assets_dir, fmt=fmt)
    if result["status"] != "ok":
        return result
    result["file_id"] = file_id
    result["download_url"] = f"/download/{file_id}"
    return result


@app.get("/download/{file_id}", operation_id="downloadDeck",
         summary="생성된 문서(.pptx/.pdf) 다운로드")
def download(file_id: str):
    # 경로 조작 방지: hex id 만 허용
    if not file_id.isalnum():
        raise HTTPException(status_code=400, detail="invalid file_id")
    for fmt, mime in _MIME.items():
        path = os.path.join(_OUT_DIR, f"{file_id}.{fmt}")
        if os.path.exists(path):
            return FileResponse(path, media_type=mime,
                                filename=f"slidegraph_{file_id}.{fmt}")
    raise HTTPException(status_code=404, detail="not found")


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}


def _run():
    """콘솔 엔트리포인트(slidegraph-http). env SLIDEGRAPH_HOST/PORT 로 override."""
    import uvicorn
    uvicorn.run(app, host=os.getenv("SLIDEGRAPH_HOST", "0.0.0.0"),
                port=int(os.getenv("SLIDEGRAPH_PORT", "8080")))


if __name__ == "__main__":
    _run()