# SlideGraph Plugin — 설치 & 강제 적용 가이드

생성형 AI(Claude/GPT)가 슬라이드·문서를 **PNG 통이미지 한 장**으로 뽑지 못하게 막고,
반드시 **편집 가능한 객체(SlideGraph JSON)** 로 생성한 뒤 PPTX/PDF/HTML/SVG 로 렌더한다.

> 철학: **AI가 디자인은 하되, 결과물은 사람이 수정할 수 있어야 한다.**

---

## 0. 요구사항
- Python **3.10+** (이번 로컬 검증: 3.11)
- macOS/Linux (한글 PDF는 CJK 폰트 필요 — macOS 기본 폰트 자동 사용, Linux는 Noto 권장)

## 1. 설치
```bash
cd "<저장소 경로>"
bash install.sh          # venv 생성 + 편집 가능 설치 + pytest
```
설치가 끝나면 `prompts/enforcement_instructions.md`(강제 지시문)와 `openapi.json`이 준비된다.

---

## 2. Claude 에 강제 적용

### 방법 A — Claude Code 플러그인(훅으로 자동 강제) ★권장
`.claude-plugin/plugin.json` 이 **MCP 서버 + UserPromptSubmit 훅**을 함께 등록한다.
슬라이드/문서 요청을 감지하면 훅이 생성계약을 자동 주입해 통이미지 생성을 막는다.

1. 이 폴더를 플러그인으로 추가(마켓플레이스/로컬 경로 등록). 예:
   ```
   /plugin marketplace add <저장소 경로>
   /plugin install slidegraph
   ```
2. 호스트가 플러그인과 훅을 로드하는지 확인한 뒤 슬라이드 요청에서 생성 계약을 적용한다.
   호스트 등록은 이번 로컬 pytest 검증에 포함되지 않았다.

> 훅만 수동 등록하려면 `~/.claude/settings.json` 의 `hooks.UserPromptSubmit` 에
> `python3 "<저장소 경로>/hooks/enforce_slidegraph.py"` 를 추가한다.

### 방법 B — MCP 서버만 등록 (Claude Desktop / claude.ai)
1. `.mcp.json.example` → 프로젝트에 `.mcp.json` 으로 복사, `<저장소 경로>` 를 절대경로로 치환.
   (Claude Desktop 은 `claude_desktop_config.json` 의 `mcpServers` 에 동일 내용 추가)
2. `prompts/enforcement_instructions.md` 내용을 **프로젝트 커스텀 지시**에 붙여넣는다(강제 지시).
3. 도구 `slidegraph_contract / slidegraph_validate / slidegraph_render(format)` 사용 가능.

---

## 3. GPT 에 강제 적용 (Custom GPT + Actions)
1. HTTP 서버 실행(외부 Actions 연결에는 호스팅한 서버의 공개 HTTPS URL 필요):
   ```bash
   ./venv/bin/uvicorn http_server:app --port 8080
   ```
2. **Create a GPT → Configure → Actions → Import** 에 `http(s)://<host>/openapi.json` 입력.
   (또는 동봉된 `openapi.json` 붙여넣기 — server url 만 실제 주소로 수정)
3. **Instructions** 칸에 `prompts/enforcement_instructions.md` 내용을 붙여넣는다.
4. 이제 GPT 가 문서 요청 시 SlideGraph 를 만들고 `renderSlideGraph` 를 호출한다.
   - 반환 `download_url` 로 .pptx/.pdf/.html/.svg 다운로드.

---

## 4. 동작 흐름 & 강제 지점
```
사용자 "슬라이드 만들어줘"
   └─(훅/Instructions가 생성계약 주입)→ 호스트 LLM 이 SlideGraph JSON 생성
        └→ slidegraph_validate  ── 통이미지/텍스트이미지화/빈슬라이드 = reject
             └(reject 시 rewrite_hint로 재생성 — 호스트가 재호출하거나 코드의 validate_until_valid 루프 사용)
        └→ slidegraph_render(format) → PPTX / PDF / HTML / SVG (편집가능)
```
**강제 3중장치:** ① 훅/Instructions(사전 규약) ② 출력 스키마 ③ Validator reject+재생성(사후 차단).

## 5. 확인
- 산출물의 텍스트를 드래그해보면 **선택/복사/수정** 된다(통이미지면 불가).
- 일부러 "슬라이드를 이미지 한 장으로" 요청해도 Validator 가 `FLATTEN_SINGLE_IMAGE` 로 거부.

## 6. 직접 호출(코드)
```python
from slidegraph import validate, render_pptx, render_pdf, render_html, render_svg
doc = {...}                       # SlideGraph JSON (schema="slidegraph.v0.1")
assert validate(doc).ok
render_pptx(doc, "deck.pptx")     # / render_pdf / render_html / render_svg
```

## 7. 문제 해결
- `mcp 모듈 없음`: Python 3.10+ 인지 확인(`python3 --version`). 3.9면 3.11+ 로 venv 재생성.
- PDF 한글 깨짐: 환경변수 `SLIDEGRAPH_CJK_FONT="<폰트 경로>/NotoSansCJK.ttc"` 지정.
- 자세한 설계: `docs/DESIGN.md`, 스키마: `schema/slidegraph.v0.1.json`.
