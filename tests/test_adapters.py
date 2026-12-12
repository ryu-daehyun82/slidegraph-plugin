"""Phase 4 어댑터 테스트 (MCP 4a + HTTP 4b).

두 어댑터가 동일 코어(validate→render)를 올바로 노출하는지 확인.
- MCP: _dispatch(name, args) 직접 호출
- HTTP: FastAPI TestClient
"""
import json
import os

from pptx import Presentation

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")


def _sample(name):
    return json.load(open(os.path.join(SAMPLES, name)))


# ── 4a: MCP ────────────────────────────────────────────────

def test_mcp_contract():
    import asyncio
    import mcp.types as types
    import mcp_server
    r = mcp_server._dispatch("slidegraph_contract", {})
    assert "system_prompt" in r and "schema" in r
    assert r["schema"]["properties"]["schema"]["const"] == "slidegraph.v0.1"

    # Exercise the SDK handlers as well as the shared dispatcher.
    listed = asyncio.run(mcp_server.server.get_request_handler("tools/list").handler(None, None))
    tools = {tool.name: tool for tool in listed.tools}
    assert set(tools) == {"slidegraph_contract", "slidegraph_validate", "slidegraph_render"}
    assert tools["slidegraph_validate"].input_schema["required"] == ["document"]
    assert tools["slidegraph_render"].input_schema["properties"]["format"]["enum"] == ["pptx", "pdf", "html", "svg"]
    called = asyncio.run(mcp_server.server.get_request_handler("tools/call").handler(
        None, types.CallToolRequestParams(name="slidegraph_contract", arguments={})))
    assert isinstance(called, types.CallToolResult)
    assert json.loads(called.content[0].text) == r


def test_mcp_validate_reject_flatten():
    import mcp_server
    r = mcp_server._dispatch("slidegraph_validate", {"document": _sample("99_invalid_flatten.json")})
    assert r["ok"] is False
    assert any(v["code"] == "FLATTEN_SINGLE_IMAGE" for v in r["violations"])


def test_mcp_render_creates_pptx():
    import mcp_server
    r = mcp_server._dispatch("slidegraph_render",
                             {"document": _sample("03_data_slide.json"), "assets_dir": SAMPLES})
    assert r["status"] == "ok"
    assert os.path.exists(r["output_path"])
    prs = Presentation(r["output_path"])
    assert len(prs.slides) == 1
    assert any(sh.has_chart for sh in prs.slides[0].shapes)


def test_mcp_render_pdf():
    import mcp_server, fitz
    r = mcp_server._dispatch("slidegraph_render",
                             {"document": _sample("01_title_slide.json"),
                              "format": "pdf", "assets_dir": SAMPLES})
    assert r["status"] == "ok" and r["output_path"].endswith(".pdf")
    text = "\n".join(p.get_text() for p in fitz.open(r["output_path"])).replace("\xa0", " ")
    assert "AI 기반 학습 분석 시스템" in text


def test_mcp_render_rejects_flatten_without_file():
    import mcp_server
    r = mcp_server._dispatch("slidegraph_render", {"document": _sample("99_invalid_flatten.json")})
    assert r["status"] == "reject" and r["output_path"] is None


def test_mcp_unknown_tool():
    import mcp_server
    assert "error" in mcp_server._dispatch("nope", {})


# ── 4b: HTTP ───────────────────────────────────────────────

def _client():
    from fastapi.testclient import TestClient
    import http_server
    return TestClient(http_server.app)


def test_http_contract():
    c = _client()
    r = c.get("/contract")
    assert r.status_code == 200
    assert r.json()["schema"]["properties"]["schema"]["const"] == "slidegraph.v0.1"


def test_http_validate_reject():
    c = _client()
    r = c.post("/validate", json={"document": _sample("99_invalid_flatten.json")})
    assert r.status_code == 200 and r.json()["ok"] is False


def test_http_render_and_download():
    c = _client()
    r = c.post("/render", json={"document": _sample("01_title_slide.json")})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and "download_url" in body
    dl = c.get(body["download_url"])
    assert dl.status_code == 200
    ctype = dl.headers["content-type"]
    assert "presentationml" in ctype
    assert len(dl.content) > 5000            # 실제 pptx 바이너리


def test_http_render_pdf_download():
    c = _client()
    r = c.post("/render", json={"document": _sample("01_title_slide.json"), "format": "pdf"})
    assert r.status_code == 200 and r.json()["status"] == "ok"
    dl = c.get(r.json()["download_url"])
    assert dl.status_code == 200 and dl.headers["content-type"] == "application/pdf"
    assert dl.content[:5] == b"%PDF-"


def test_http_render_reject_returns_violations():
    c = _client()
    r = c.post("/render", json={"document": _sample("99_invalid_flatten.json")})
    assert r.status_code == 200 and r.json()["status"] == "reject"


def test_http_openapi_has_actions():
    c = _client()
    spec = c.get("/openapi.json").json()
    ops = {m.get("operationId")
           for path in spec["paths"].values() for m in path.values() if isinstance(m, dict)}
    assert {"getContract", "validateSlideGraph", "renderSlideGraph", "downloadDeck"} <= ops


def test_http_download_path_traversal_blocked():
    c = _client()
    assert c.get("/download/..%2F..%2Fetc%2Fpasswd").status_code in (400, 404)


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
