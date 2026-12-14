# SlideGraph Plugin

[![CI](https://github.com/ryu-daehyun82/slidegraph-plugin/actions/workflows/ci.yml/badge.svg)](https://github.com/ryu-daehyun82/slidegraph-plugin/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10+-blue.svg)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[한국어](README.md) | **English**

A Python library and plugin that guides generative AI to produce editable SlideGraph
JSON objects instead of flattened slide images. It includes a generation contract,
JSON schema, validator, PPTX/PDF/HTML/SVG renderers, a Claude plugin (MCP) adapter and
a Custom GPT Actions HTTP adapter.

## Why use it?

Text and tables embedded in a slide image are difficult to correct. SlideGraph keeps
text, shapes, tables and charts as separate source objects and rejects structural
violations such as a single full-slide image before rendering. The host model generates
JSON; this plugin does not call an external LLM API.

```text
Generation contract → Host LLM → SlideGraph JSON → Validator → PPTX / PDF / HTML / SVG
```

## Installation

Python 3.10 or later; local verification used Python 3.11. From the repository root:

```bash
python -m venv venv
. venv/bin/activate
pip install -e .
pip install -e ".[all,dev]"
```

The base installation includes jsonschema, python-pptx and PyMuPDF. Optional extras:
`.[mcp]` (mcp>=2.3.0), `.[http]` (FastAPI/Uvicorn/python-multipart), `.[dev]` (pytest/httpx).
`requirements.txt` lists core, MCP and HTTP runtime dependencies; tests use the dev extra.
Korean PDF output needs a CJK font. Set `SLIDEGRAPH_CJK_FONT` to a font file if needed.
Linux CI installs Noto CJK fonts.

## Quick start

```bash
python examples/demo_end_to_end.py
```

This validates the included deck, writes PPTX/PDF/HTML/SVG under `out/demo/`, rejects a
flattened document and demonstrates regeneration using feedback. Demo chart values
are illustrative data, not measured editability scores.

To render an included sample from the repository root:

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

## Capabilities and API

- Schema: `schema`, `canvas{ratio,width,height,unit}`, `theme{font,palette}` and `slides[]`.
  Object types: text, shape, image, icon, line, table, chart and group; coordinates use
  logical pixels with a top-left origin.
- Validation: `validate(doc)` returns a `ValidationResult` with `rewrite_hint()`.
  Rules include `FLATTEN_SINGLE_IMAGE`, `IMAGE_DOMINATES`, `TEXT_AS_IMAGE`, `EMPTY_SLIDE`,
  `TOO_FEW_OBJECTS` and `SCHEMA_INVALID`. `validate_until_valid(generate_fn, max_retries=2)`
  calls a supplied generator again with feedback.
- PPTX: editable text boxes, shapes, native tables/charts, pixel-to-EMU conversion and
  point-sized fonts. Rendering validates by default; missing images may become placeholders.
- PDF: real text, vector shapes, image objects and embedded CJK fonts. Tables use vectors
  and text; bar charts use vector bars; unsupported chart types use placeholders. Full-page
  raster flattening is avoided. Extracted spaces may appear as U+00A0 in PyMuPDF.
- HTML/SVG: CSS positioning and native SVG elements preserve text. These renderers generate
  strings and do not launch a browser.
- Generation contract: `SYSTEM_PROMPT`, `get_output_schema()`, `build_generation_contract()`,
  `openai_response_format()` and `anthropic_tool_schema()`. The OpenAI helper uses `strict=False`.
- IR bridge: `box_to_bbox`, `bbox_to_box`, `to_manifest_text_blocks` and `to_document_ir`
  map geometry/text between pixel and point profiles. `document.ir.v1-draft` is a draft
  mapping, not complete conversion or an integrated external rendering engine.

## MCP and HTTP adapters

```bash
slidegraph-mcp
```

The MCP stdio tools are `slidegraph_contract`, `slidegraph_validate` and `slidegraph_render`.
The render tool accepts a document, format (`pptx` by default, or `pdf`, `html`, `svg`),
and optional output_path/assets_dir. Invalid documents return structured rejection results.
Replace the repository path placeholders in [.mcp.json.example](.mcp.json.example).

Start the HTTP adapter with:

```bash
slidegraph-http
```

Actions operation IDs are `getContract`, `validateSlideGraph`, `renderSlideGraph` and
`downloadDeck`. The server exposes `/openapi.json`; downloads use generated file IDs.
External hosting and Custom GPT configuration require separate setup. See [USAGE.md](USAGE.md)
for registration, hook and instructions examples.

## Structure

| Path | Purpose |
|---|---|
| `slidegraph/` | IR, validation, guard, shared service and renderers |
| `schema/`, `samples/` | JSON schema, valid samples and an intentionally invalid sample |
| `mcp_server.py`, `http_server.py`, `openapi.json` | MCP/HTTP adapters and Actions specification |
| `hooks/`, `.claude-plugin/`, `prompts/` | Host generation contract injection and registration |
| `examples/`, `scripts/` | Executable demo and contract export |
| `tests/`, `docs/DESIGN.md` | Regression tests and original design draft |

The design draft also contains initial ideas and future integration plans. Use this README
and the source for current capabilities and verification results.

## Tests and results

```bash
python -m pytest -q
```

On 2026-12-12, Python 3.11.17 with MCP 2.3.0: **60 passed**.
HTTP tests used an in-process TestClient.
CI targets Python 3.10–3.14; other versions and GitHub Actions were not verified locally.

## Limitations

Contracts and structural checks cannot detect every overlap, visual defect or text hidden
inside an image. Validation is not OCR or a design-quality assessment. Gradients, shadows,
icons, charts and rotation differ across renderers; some features use approximations or
placeholders. Real PDF text does not provide PowerPoint's editing experience. Missing CJK
fonts can lose Korean text. MCP file paths and assets use host permissions; the HTTP adapter
does not include user authentication or artifact retention management. Host plugin setup
and external Actions integration were not validated by these local tests.

## Related Projects

| Repository | Role |
|---|---|
| [`upe-web-source-collector`](https://github.com/ryu-daehyun82/upe-web-source-collector) | Policy-gated web pattern governance pipeline extracting structural layout/chart patterns while blocking raw PII/copyright reuse |
| [`storyseed`](https://github.com/ryu-daehyun82/storyseed) | Full-stack AI storybook creation platform with outline, illustration, TTS and PDF export |
| [`aica-orchestrator`](https://github.com/ryu-daehyun82/aica-orchestrator) | AI execution governance kernel with signed permits, bounded budgets and guarded runners |

## License

[MIT](LICENSE). Copyright (c) 2026 dany.
