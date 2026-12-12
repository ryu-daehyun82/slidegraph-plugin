# SlideGraph Plugin — 생성규약형 편집가능 문서 엔진 프로덕션 설계서

> **작성일:** 2026-07-02
> **상태:** 설계 초안 v0.1 (MVP 착수 전)
> **한 줄 정의:** 생성형 AI가 슬라이드/문서를 **PNG 통이미지 한 장**으로 뽑지 못하게 막고, **반드시 편집 가능한 객체(Object) 단위**로 생성하도록 강제하는 출력 추상화 계층(Output Abstraction Layer) + 검증 훅.
> **핵심 철학:** *AI가 디자인은 하되, 결과물은 사람이 수정할 수 있어야 한다.*

---

## 0. 요약 (TL;DR)

- 문제: Gamma / Canva AI / Beautiful.ai / ChatGPT 이미지형 슬라이드는 **예쁘지만 수정 불가**. 텍스트가 픽셀에 박혀 있어 오탈자 하나도 못 고친다.
- 기존 접근(복원): 통이미지 생성 → OCR → 객체 추정 → 복원. **어렵고 부정확.** (이 방식은 이미 `pdf-layer-rebuilder-mcp`로 구현돼 있음 — 필요하지만 근본 해결은 아님.)
- 이 설계(생성 규약): **처음부터 객체 단위로 생성 → 검증 훅 → 렌더링.** 복원 기술이 아니라 *생성 규약 + 스키마 검증 + 렌더러* 문제라서 난이도가 훨씬 낮고 정확하다.
- 구조: `LLM → SlideGraph(JSON IR) → Validator → Renderer(PPTX/PDF/HTML/SVG/…)`
- LLM은 **항상 SlideGraph만 생성**한다. 출력 포맷이 늘어나도 LLM 프롬프트는 바꿀 필요가 없다 → 확장성.
- **결정적 재사용:** 이미 있는 `pdf-layer-rebuilder-mcp`의 `manifest`(중간표현)와 `exporter`(manifest→PPTX/PDF/DOCX/XLSX 렌더러)를 렌더러 백엔드로 그대로 흡수한다. 새로 만드는 것은 **순방향 입구(LLM→IR) + 검증 훅**뿐이다.

---

## 1. 문제 정의

### 1.1 시장의 약점
| 제품 | 강점 | 치명적 약점 |
|------|------|-------------|
| Gamma | 빠른 자동 디자인 | 자체 포맷 lock-in, PPT export 시 편집성 붕괴 |
| Canva AI | 디자인 품질 | 텍스트/레이아웃이 이미지화되는 경향 |
| Beautiful.ai | 템플릿 정합 | 자유 편집 제약 |
| ChatGPT 이미지형 슬라이드 | 즉시 시각화 | **완전 래스터** — 한 글자도 수정 불가 |

공통 약점 = **"예쁜데 수정 안 됨."** 실무자는 결국 PPT를 처음부터 다시 만든다.

### 1.2 근본 원인
생성형 모델이 슬라이드를 **의미 구조(제목/본문/도형/이미지)** 가 아니라 **픽셀 한 장**으로 출력하기 때문. 편집 정보(텍스트 문자열, 폰트, 좌표, 색)가 생성 순간에 소실된다.

### 1.3 두 가지 해법과 이 설계의 선택
```
[복원 방식]  통이미지 → OCR → 객체 추정 → 복원        (어렵다, 부정확, 사후)
[생성 방식]  객체 단위 생성 → 검증 → 렌더링           (쉽다, 정확, 사전)   ← 본 설계
```
> 복원 방식은 "이미 이미지로 만들어진 남의 문서"를 다룰 때 여전히 필요하다(→ `pdf-layer-rebuilder-mcp`가 담당). 본 설계는 **우리가 생성하는 문서**에 대해 애초에 소실이 일어나지 않게 하는 것이 목적이다. 둘은 경쟁이 아니라 **같은 IR을 공유하는 양방향 입구**다(§4.3, §9).

---

## 2. 핵심 철학 & 패러다임 전환

1. **슬라이드는 이미지가 아니다. 슬라이드는 객체들의 조합이다.**
2. LLM의 역할은 "그림 그리기"가 아니라 **"설계도(SlideGraph) 작성하기"**.
3. 출력 포맷(PPT/PDF/HTML/…)은 **렌더러의 책임**이지 LLM의 책임이 아니다.
4. 검증 훅이 **flatten(통이미지)을 원천 차단**한다 — 통과한 IR만 렌더링된다.

---

## 3. 아키텍처

### 3.1 전체 파이프라인
```
Prompt
  ↓
[Generation Guard]  생성 전 제약 주입 (system prompt + schema 강제)
  ↓
LLM
  ↓
SlideGraph JSON (IR / 중간 설계도)        ← 사실상 원본 설계도(Single Source of Truth)
  ↓
[Validator]  스키마 + 규칙 검증 (통이미지 reject, 재생성 요구)
  ↓
[Output Hook / Renderer 선택]
  ├── PPTX Renderer   (MVP)
  ├── PDF  Renderer
  ├── HTML Renderer
  ├── SVG  Renderer
  ├── DOCX Renderer
  └── PNG  Renderer   (필요 시, 미리보기 전용)
  ↓
편집 가능한 산출물
```

### 3.2 계층 책임 분리
| 계층 | 책임 | 바뀌는 빈도 |
|------|------|------------|
| Generation Guard | LLM에 "객체로 생성하라" 제약 주입 | 드묾 |
| SlideGraph IR | 포맷 독립 문서 객체 모델 (SSOT) | 스키마 버전 단위 |
| Validator | flatten 차단·구조 검증·재생성 트리거 | 규칙 추가 시 |
| Renderer(N개) | IR → 각 포맷 변환 | 포맷 추가 시(LLM 무관) |

> **확장성의 핵심:** 새 포맷을 추가해도 **LLM/Guard/IR/Validator는 그대로**. Renderer만 하나 늘린다.

### 3.3 하나의 객체가 포맷별로 변환되는 예
`type: text` 객체 하나가:
| 포맷 | 변환 대상 |
|------|-----------|
| PPTX | TextBox (`add_textbox`) |
| PDF | Text Object (실텍스트, 폰트 임베드) |
| HTML | `<div>` / `<p>` |
| SVG | `<text>` |
| DOCX | Run / Paragraph |

`type: background`(linear-gradient):
- PPT → 슬라이드 배경 / PDF → 사각형 벡터 객체 / HTML → CSS background / SVG → `<rect>`

`type: image`(crop: contain):
- PPT → Picture / PDF → Image XObject / HTML → `<img>`

### 3.4 기존 자산 재사용 (결정적)
`pdf-layer-rebuilder-mcp`에 **이미 존재하고 테스트된** 자산:
- `pdf_rebuilder/manifest.py` — 레이어 IR 데이터모델(schema v1). SlideGraph IR의 **선조**.
- `pdf_rebuilder/exporter.py` — manifest → **PPTX/DOCX/XLSX** 렌더러.
- `pdf_rebuilder/recompiler.py` — 레이어 → **검색가능 PDF**(CJK 폰트 임베드) 렌더러.

→ 본 플러그인의 **Renderer 계층은 위 exporter/recompiler를 어댑터로 흡수**한다. 신규 구현은 **순방향 입구(LLM→IR) + Validator**로 최소화한다.

---

## 4. SlideGraph IR (스키마 v0.1)

### 4.1 좌표계 & 단위 규약
- 원점 좌상단, 단위 **px @ 기준 캔버스**. 기본 캔버스 `16:9 = 1280×720`(논리 px). 렌더러가 EMU/pt로 스케일.
- 이유: 저작 친화(디자이너·LLM 모두 직관적). 리빌더 IR의 `bbox`(PDF point, `[x0,y0,x1,y1]`)와는 **프로파일이 다름** → §4.3 변환 규약으로 흡수.

### 4.2 객체 타입 (최소 셋)
`background · text · shape · image · icon · chart · table · line · group`

### 4.3 문서 루트 예시
```json
{
  "schema": "slidegraph.v0.1",
  "canvas": { "ratio": "16:9", "width": 1280, "height": 720, "unit": "px" },
  "theme":  { "font": "Pretendard", "palette": ["#111111", "#2563EB", "#F7F8FA"] },
  "slides": [
    {
      "id": "s1",
      "background": { "type": "solid", "color": "#F7F8FA" },
      "objects": [
        { "type": "text", "id": "t1", "text": "AI 기반 학습 분석 시스템",
          "x": 80, "y": 60, "w": 900, "h": 70,
          "font": "Pretendard", "size": 34, "weight": "bold", "color": "#111111",
          "align": "left", "z": 10 },
        { "type": "shape", "id": "c1", "shape": "rounded_rect",
          "x": 80, "y": 160, "w": 420, "h": 180,
          "fill": "#FFFFFF", "radius": 18, "shadow": true, "z": 5 },
        { "type": "image", "id": "i1", "source": "student_dashboard.png",
          "x": 540, "y": 150, "w": 520, "h": 300, "crop": "contain", "z": 5 }
      ]
    }
  ]
}
```

### 4.4 객체별 필드(요지)
| type | 필수 | 주요 옵션 |
|------|------|-----------|
| text | x,y,w,h,text | font,size,weight,color,align,lineHeight,link |
| shape | x,y,w,h,shape | fill,stroke,radius,shadow,opacity (shape∈rect/rounded_rect/ellipse/triangle/arrow) |
| image | x,y,w,h,source | crop(contain/cover),alt,radius |
| icon | x,y,w,h,name | color,set(lucide/…) |
| line | x1,y1,x2,y2 | stroke,width,dash |
| table | x,y,w,h,rows,cols,cells[] | headerStyle,border |
| chart | x,y,w,h,chartType,data | series,axis,legend |
| group | children[] | x,y (상대좌표 기준) |
| background(slide) | type | color / gradient / image |

공통 필드: `id, z(층위), rotation, opacity, name`.

### 4.5 IR 통합 전략 (SlideGraph ↔ rebuilder manifest)
- **두 프로파일, 한 가족.**
  - *Authoring profile(SlideGraph):* px 좌표, 리치 스타일(font/color/weight), snapshot 없음.
  - *Reconstruction profile(manifest v1):* PDF-point `bbox`, confidence/source, snapshot 보존.
- **수렴 규칙:** `x,y,w,h ↔ bbox[x0,y0,x1,y1]` 는 순수 기하 변환. Authoring→Render 시 `editable=true`, `source="generated"`, `confidence=1.0`로 매핑하면 리빌더 exporter를 **그대로** 태울 수 있다.
- 목표(후속): 두 스키마를 `document.ir.v1` 하나로 병합, 필드는 프로파일별 optional.

---

## 5. Validator (검증 훅) — flatten 차단이 존재 이유

### 5.1 필수 reject 규칙 (MVP)
1. **통이미지 슬라이드 금지** — 슬라이드가 image 객체 1개로만 구성되면 reject.
   ```python
   if len(slide["objects"]) == 1 and slide["objects"][0]["type"] == "image":
       raise ValidationError("통이미지 슬라이드는 허용하지 않음")
   ```
2. **텍스트의 이미지화 금지** — 제목/본문 텍스트를 image로 우회 표현 금지(텍스트는 `type:text`만).
3. **최소 객체 수** — 슬라이드당 유의미 객체 < N(기본 2) 이면 재생성 요구.
4. **스키마 검증** — 필수 필드 누락/타입 오류/좌표 캔버스 이탈 시 reject.
5. **수정 불가 요소 감지** — 편집 불가 표현이 있으면 재생성 트리거(최대 재시도 K=2, 이후 사용자 보고).

### 5.2 재생성 루프
```
Validate → (fail) → 위반 사유 + 수정 지시를 LLM에 재주입 → 재생성  (최대 K회)
                 → (K 초과) → 사용자에게 실패 보고(무단 완화 금지)
```

### 5.3 PDF 렌더러 전용 규약 (flatten 방지 핵심)
```
PDF Rules
✓ Text  → Text Object (실텍스트, 선택/복사/검색 가능)
✓ Shape → Vector Object
✓ Image → Image Object (XObject)
✓ Font  → Embedded (CJK 포함)
✓ Layer → 유지
✓ Vector→ 유지
✗ 페이지 전체를 Raster Image 로 flatten 금지
```
> 일반 생성형 AI가 PDF를 "한 장짜리 이미지"로 flatten 하는 실패를, 렌더러 단에서 구조적으로 금지한다.

---

## 6. Generation Guard (생성 전 제약)

LLM에 주입할 제약(요지):
- "슬라이드를 하나의 이미지로 만들지 마라."
- "텍스트는 반드시 text 객체로 생성."
- "도형은 shape 객체로, 배경은 background 객체로."
- "이미지는 image placeholder(source 참조)로 분리. 텍스트를 이미지 안에 넣지 마라."
- **출력은 SlideGraph JSON만.** (function calling / structured output / JSON schema 강제)

구현 수단(우선순위): ① Structured Output(JSON schema 강제) → ② few-shot 예시 → ③ Validator 재생성 루프. 세 겹으로 flatten 확률을 0에 수렴.

---

## 7. MVP 범위

### 7.1 In (MVP)
- SlideGraph JSON 스키마 v0.1 확정 + JSON Schema 문서
- Generation Guard(system prompt + structured output)
- Validator(§5.1 규칙 5종 + 재생성 루프)
- **PPTX Renderer** (python-pptx, 리빌더 exporter 흡수) → PowerPoint에서 직접 수정 가능
- 최소 데모: 프롬프트 → 편집가능 .pptx 1개

### 7.2 Out (후속)
- PDF/HTML/SVG/DOCX/Canvas 렌더러(구조는 준비, 순차 추가)
- chart/table/group 고급 렌더
- 테마 시스템·자동 레이아웃 엔진
- rebuilder manifest 완전 통합(`document.ir.v1`)

### 7.3 기술 스택 & 배포 형태 (확정 — 2026-07-02)
- **배포 형태 = 플러그인.** GPT와 Claude 양쪽에서 **플러그인/툴로 호출**해 사용한다. (사용자 확정)
- **코어 = Python 라이브러리.** 근거: `pdf-layer-rebuilder-mcp`가 이미 Python(python-pptx/pymupdf) **MCP 서버**이고 manifest→PPTX/PDF/DOCX 렌더러가 구현·테스트됨 → 렌더러 백엔드 + MCP 골격 **즉시 재사용**.
- **어댑터 2개(얇게):**
  - **Claude용 MCP 서버**(stdio) — 리빌더 mcp_server.py 패턴 그대로. 도구: `generate_slidegraph`, `validate_slidegraph`, `render`.
  - **GPT용 Actions**(OpenAPI HTTP) — FastAPI로 동일 코어를 REST 노출, GPT Actions/Custom GPT가 호출.
- **핵심:** IR·Validator·Renderer(코어)는 한 번만 구현하고, MCP/HTTP는 입출력 껍데기만 다르다. → §8.5 배포 계층 참조.

---

## 8. 단계별 로드맵

| Phase | 내용 | 산출물 |
|-------|------|--------|
| **0** | 스키마 v0.1 확정 + JSON Schema + 예시 3종 | `schema/slidegraph.v0.1.json` |
| **1** | Validator(reject 규칙 5종 + 재생성 루프) | `validator.py` + 테스트 |
| **2** | PPTX Renderer(리빌더 exporter 어댑터) | 프롬프트→편집가능 .pptx 데모 |
| **3** | Generation Guard(structured output + few-shot) | end-to-end 생성 파이프라인 |
| **4a** | **Claude 플러그인**: MCP stdio 서버(`generate_slidegraph`·`validate_slidegraph`·`render`) | .mcp 등록 → Claude에서 호출 |
| **4b** | **GPT 플러그인**: FastAPI + OpenAPI 스펙(동일 코어 REST 노출) | GPT Actions/Custom GPT 연동 |
| **5** | PDF Renderer(recompiler 흡수, §5.3 규약) | 편집가능 PDF |
| **6** | HTML/SVG Renderer + IR 통합(`document.ir.v1`) | 멀티 렌더러 OAL 완성 |

### 8.5 배포 계층 (플러그인 패키징)
```
        ┌───────────────────────── slidegraph (Python 코어) ─────────────────────────┐
        │  guard/  (생성 제약·프롬프트)   ir/ (스키마)   validator/   render/ (exporter 흡수) │
        └───────────────┬───────────────────────────────────────────┬────────────────┘
                        │                                           │
              ┌─────────▼─────────┐                       ┌─────────▼─────────┐
              │  MCP 서버 (stdio) │  ← Claude 플러그인      │  FastAPI (OpenAPI) │  ← GPT Actions/Custom GPT
              │  mcp_server.py    │                       │  http_server.py    │
              └───────────────────┘                       └───────────────────┘
```
- 두 어댑터는 **같은 코어 함수**(`generate → validate → render`)를 호출. 로직 중복 0.
- 산출물(.pptx 등)은 파일 반환 또는 서명 URL(HTTP)로 전달.

---

## 9. rebuilder-mcp 와의 관계 (양방향 · IR 공유)

```
                 ┌───────────────────────────┐
   PDF/PPTX ──▶  │  rebuilder (역방향 입구)   │──┐
   (남의 문서)   │  OCR/추출 → manifest       │  │
                 └───────────────────────────┘  ▼
                                          [ 공통 IR (document.ir) ]
                 ┌───────────────────────────┐  ▲
   Prompt   ──▶  │  SlideGraph (순방향 입구)  │──┘
   (우리 생성)   │  LLM → SlideGraph → 검증   │
                 └───────────────────────────┘
                              │
                              ▼
                 [ 공유 Renderer: PPTX/PDF/DOCX/HTML/SVG ]
```
- **입구는 둘(복원/생성), IR은 하나, 렌더러는 공유.**
- 단기: SlideGraph는 자체 authoring 스키마로 시작하되 렌더러만 리빌더 것을 어댑터로 사용.
- 장기: 두 스키마를 `document.ir.v1`로 병합.

---

## 10. 리스크 & 대응
| 리스크 | 대응 |
|--------|------|
| LLM이 여전히 통이미지/이미지-텍스트로 우회 | Structured output 강제 + Validator reject + 재생성 루프(3중) |
| 좌표/레이아웃 겹침·이탈 | 캔버스 경계 검증 + (후속) 자동 레이아웃 보정 |
| CJK 폰트 렌더링 깨짐 | 리빌더의 CJK 폰트 임베드 경로 재사용(recompiler) |
| 두 IR 스키마 분기 관리비용 | 프로파일 방식(한 가족, optional 필드) + 조기 변환 규약(§4.5) |
| python-pptx 편집성 한계(그라디언트 등) | shape/vector 우선, 미지원은 근사 + 문서화 |

---

## 11. 착수 전 확정 필요 결정
1. ✅ **기술 스택/배포:** Python 코어 + 이중 어댑터(Claude MCP + GPT Actions). 리빌더 렌더러/MCP 재사용. — 확정(§7.3, §8.5)
2. ✅ **레포 위치:** 신규 `slidegraph-plugin/`. — 확정
3. **IR 전략 시점:** MVP는 별도 authoring 스키마 → 후속 통합(권장) ↔ 처음부터 `document.ir.v1` 통합. — *미정(권장안대로 진행 예정)*
4. **네이밍:** 후보 — **SlideGraph Plugin**(권장) / LayerPPT Guard / Editable Slide Generator / No-Flat-PPT Engine. — *미정*

### 11.1 제안 디렉토리 구조 (신규 레포)
```
slidegraph-plugin/
  slidegraph/            # Python 코어
    guard/               # 생성 제약(system prompt, structured-output 스키마)
    ir/                  # SlideGraph 스키마 v0.1 + 로더/검증기
    validator/           # reject 규칙(통이미지 차단) + 재생성 루프
    render/              # 렌더러(리빌더 exporter/recompiler 어댑터) → PPTX(MVP)/PDF/…
  mcp_server.py          # Claude 플러그인(MCP stdio)
  http_server.py         # GPT 플러그인(FastAPI + OpenAPI)
  schema/                # slidegraph.v0.1.json (JSON Schema)
  samples/               # 예시 SlideGraph JSON + 골든 출력
  tests/
  docs/                  # 본 설계서
```

---

## 12. 포지셔닝 (경쟁 대비)
> "예쁜데 수정 안 됨"을 정면으로 해결. Gamma/Canva AI/Beautiful.ai/ChatGPT 이미지형 슬라이드의 공통 약점을 찌른다.
> **AI가 디자인은 하되, 결과물은 사람이 수정할 수 있다.** — 복원 엔진이 아니라 *생성 규약 + 검증 훅 + 렌더러*.