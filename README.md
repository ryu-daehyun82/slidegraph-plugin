# SlideGraph Plugin

[![CI](https://github.com/ryu-daehyun82/slidegraph-plugin/actions/workflows/ci.yml/badge.svg)](https://github.com/ryu-daehyun82/slidegraph-plugin/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10+-blue.svg)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**한국어** | [English](README.en.md)

생성형 AI의 슬라이드·문서를 통이미지 대신 **편집 가능한 객체 단위의 SlideGraph JSON**으로
만들도록 안내하고 검증하는 Python 라이브러리와 플러그인이다. 생성 계약, JSON 스키마,
검증기, PPTX/PDF/HTML/SVG 렌더러와 Claude 플러그인(MCP)·Custom GPT Actions용 어댑터를 제공한다.

## 왜 필요한가

텍스트가 이미지에 박힌 슬라이드는 오탈자나 표를 고치기 어렵다. SlideGraph는 텍스트·도형·
표·차트를 분리한 원본을 보관하고, 통이미지나 빈 슬라이드 같은 규칙 위반을 렌더 전에 거부한다.
호스트 모델이 JSON을 생성하며 이 플러그인은 외부 LLM API를 호출하지 않는다.

```text
생성 계약 → 호스트 LLM → SlideGraph JSON → Validator → PPTX / PDF / HTML / SVG
```

## 설치

Python 3.10 이상이 필요하다. 이번 로컬 검증은 Python 3.11에서 수행했다. 저장소 루트에서:

```bash
python -m venv venv
. venv/bin/activate
pip install -e .
pip install -e ".[all,dev]"
```

기본 설치: jsonschema, python-pptx, PyMuPDF. 선택 설치: `.[mcp]`(mcp>=2.3.0),
`.[http]`(FastAPI/Uvicorn/python-multipart), `.[dev]`(pytest/httpx).
`requirements.txt`는 코어·MCP·HTTP 런타임 목록이다. 시험 의존성은 `dev`에 있다.
한글 PDF에는 CJK 폰트가 필요하며 `SLIDEGRAPH_CJK_FONT`로 폰트 파일을 지정할 수 있다.
Linux CI는 Noto CJK 폰트를 설치한다.

## 빠른 시작

```bash
python examples/demo_end_to_end.py
```

포함된 덱을 검증해 `out/demo/`에 PPTX/PDF/HTML/SVG를 만들고, 통이미지 거부와
피드백을 받는 재생성 루프를 시연한다. 데모 차트 수치는 설명용 가상 데이터이며 편집성 측정 결과가 아니다.

샘플 하나를 직접 렌더하려면 저장소 루트에서:

```python
import json
from pathlib import Path
from slidegraph import validate, render_pptx, render_pdf, render_html, render_svg

doc = json.loads(Path("samples/03_data_slide.json").read_text(encoding="utf-8"))
assert validate(doc).ok
render_pptx(doc, "out/deck.pptx", assets_dir="samples")
render_pdf(doc, "out/deck.pdf", assets_dir="samples")
render_html(doc, "out/deck.html")
render_svg(doc, "out/deck.svg")
```

## 기능과 API

- **스키마:** `schema`, `canvas{ratio,width,height,unit}`, `theme{font,palette}`, `slides[]`.
  객체는 text·shape·image·icon·line·table·chart·group이다. 좌상단 원점, 논리 px를 사용한다.
- **검증:** `validate(doc)`는 `ValidationResult`를 반환하고 `rewrite_hint()`로 교정 방향을 준다.
  `FLATTEN_SINGLE_IMAGE`, `IMAGE_DOMINATES`, `TEXT_AS_IMAGE`, `EMPTY_SLIDE`,
  `TOO_FEW_OBJECTS`, `SCHEMA_INVALID` 규칙을 제공한다.
  `validate_until_valid(generate_fn, max_retries=2)`는 피드백을 받는 생성 함수를 재호출한다.
- **PPTX:** 텍스트 상자·도형·네이티브 표/차트. 논리 px는 EMU로, 폰트는 pt로 변환한다.
  검증 실패 시 기본 렌더를 거부한다. 이미지 파일이 없으면 placeholder가 생길 수 있다.
- **PDF:** 실텍스트·벡터 도형·이미지 객체와 CJK 폰트 임베드. 표는 벡터 그리드와 실텍스트,
  bar 차트는 벡터 막대이며 미지원 차트는 placeholder다. 전체 페이지 래스터화를 하지 않는다.
  PyMuPDF 텍스트 추출에서 일부 공백이 U+00A0으로 나타날 수 있다.
- **HTML/SVG:** CSS 배치와 네이티브 SVG 요소로 텍스트를 보존한다. 문자열로 생성하므로
  렌더 함수 자체가 브라우저를 실행하지 않는다.
- **생성 계약:** `SYSTEM_PROMPT`, `get_output_schema()`,
  `build_generation_contract(include_examples=True)` 및 `openai_response_format()`,
  `anthropic_tool_schema()`를 제공한다. OpenAI 스키마 헬퍼는 `strict=False`다.
- **IR 브리지:** `slidegraph.ir_bridge`의 `box_to_bbox`, `bbox_to_box`,
  `to_manifest_text_blocks`, `to_document_ir`로 px/pt 기하·텍스트를 매핑한다.
  중립 IR은 `document.ir.v1-draft`이며 완전한 상호 변환이나 외부 엔진 통합은 아니다.

## MCP와 HTTP

```bash
slidegraph-mcp
```

MCP stdio 서버는 `slidegraph_contract`, `slidegraph_validate`, `slidegraph_render`를 제공한다.
`slidegraph_render`의 format은 `pptx`(기본)·`pdf`·`html`·`svg`이며, document,
선택 output_path와 assets_dir을 받는다. 검증 실패는 구조화된 reject 결과를 반환한다.
등록 경로는 [.mcp.json.example](.mcp.json.example)의 자리표시를 바꾼다.

HTTP 서버는 다음 명령으로 실행한다.

```bash
slidegraph-http
```

Actions operationId는 `getContract`, `validateSlideGraph`, `renderSlideGraph`, `downloadDeck`이다.
`/openapi.json`으로 계약을 제공하며 생성 파일은 file_id로 다운로드한다.
HTTP 서버의 외부 공개·Custom GPT 연결은 별도 설정이 필요하다. 자세한 설치·등록은 [USAGE.md](USAGE.md)를 따른다.

## 구조

| 경로 | 역할 |
|---|---|
| `slidegraph/` | IR·검증기·생성 계약·공유 서비스·렌더러 |
| `schema/`, `samples/` | JSON 스키마, 유효 샘플과 의도적 위반 샘플 |
| `mcp_server.py`, `http_server.py`, `openapi.json` | MCP/HTTP 경계와 Actions 스펙 |
| `hooks/`, `.claude-plugin/`, `prompts/` | 호스트 생성 계약 주입과 등록 |
| `examples/`, `scripts/` | 실행 데모와 계약 내보내기 |
| `tests/`, `docs/DESIGN.md` | 회귀 시험과 초기 설계 초안 |

설계서는 초기 구상과 향후 통합 계획도 포함한다. 현재 구현 기능과 검증 결과는 이 README와 코드를 따른다.

## 시험 방법과 결과

```bash
python -m pytest -q
```

2026-12-12, Python 3.11.17·MCP 2.3.0에서 **60 passed**.
HTTP 시험은 프로세스 내 TestClient로 수행했다.
CI는 Python 3.10~3.14를 대상으로 설정했으며 다른 버전과 GitHub Actions는 로컬 미검증이다.

## 한계

생성 계약과 구조 검사로 모든 시각적 오류·겹침·텍스트 이미지화를 탐지하지는 못한다.
검증은 OCR이나 디자인 품질 평가가 아니다. 포맷마다 그라디언트·그림자·아이콘·차트·회전 등의
표현이 다르며 일부는 근사·placeholder다. PDF의 실텍스트 보존이 PowerPoint와 같은 편집 UX를 뜻하지 않는다.
CJK 폰트 미설치 시 한글 출력이 누락될 수 있다. MCP의 파일 경로와 이미지 자산은 호스트 권한을 사용하며
HTTP 어댑터에는 사용자 인증·파일 정리 정책이 포함되어 있지 않다. 호스트 플러그인 설치와 외부 Actions 연결은
이번 로컬 시험으로 검증하지 않았다. 배포 전 호스트 설정을 별도로 확인해야 한다.

## 관련 프로젝트

| 저장소 | 설명 |
|---|---|
| [`upe-web-source-collector`](https://github.com/ryu-daehyun82/upe-web-source-collector) | 저작권/PII 재사용 위험을 차단하고 DocLayNet/PubLayNet 구조 패턴만 추출·보정하는 거버넌스 파이프라인 |
| [`storyseed`](https://github.com/ryu-daehyun82/storyseed) | 스토리·삽화·TTS·PDF 내보내기를 지원하는 AI 그림책 제작 풀스택 플랫폼 |
| [`aica-orchestrator`](https://github.com/ryu-daehyun82/aica-orchestrator) | 서명 허가·예산 예약·멱등 추론 기반 AI 실행 통제 및 하이브리드 라우팅 커널 |

## 라이선스

[MIT](LICENSE). Copyright (c) 2026 dany.
