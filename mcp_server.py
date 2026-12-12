"""SlideGraph Plugin — Claude MCP stdio 서버 (Phase 4a, 설계서 §8.5).

도구:
  - slidegraph_contract  : 호스트 모델용 생성 계약(system prompt + 스키마 + 예시)
  - slidegraph_validate  : SlideGraph 문서 검증(통이미지 등 reject)
  - slidegraph_render    : 검증 통과 문서 → 편집가능 .pptx 파일 생성

생성 주체는 호스트 모델(Claude) 자신 — 이 서버는 검증/렌더만 담당한다.
로컬 처리(외부 전송 없음).

실행: python mcp_server.py   (stdio)
등록(.mcp.json 예):
  { "mcpServers": { "slidegraph": { "command": "<저장소 경로>/venv/bin/python",
                                     "args": ["<저장소 경로>/mcp_server.py"] } } }
"""
from __future__ import annotations

import json
import os
import tempfile

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from slidegraph.service import contract, validate_doc, render_doc

_DOC_SCHEMA = {"type": "object", "description": "SlideGraph 문서(schema=slidegraph.v0.1)"}


async def list_tools(ctx, params) -> types.ListToolsResult:
    return types.ListToolsResult(tools=[
        types.Tool(
            name="slidegraph_contract",
            description=(
                "SlideGraph 생성 계약을 반환한다. 슬라이드를 통이미지가 아니라 편집가능 "
                "객체(text/shape/image/table/chart)로 생성하는 규칙 + JSON 스키마 + 예시. "
                "SlideGraph 문서를 만들기 전에 먼저 호출해 규약을 따르라."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "include_examples": {"type": "boolean", "default": True},
                    "include_schema": {"type": "boolean", "default": False},
                },
            },
        ),
        types.Tool(
            name="slidegraph_validate",
            description=(
                "SlideGraph 문서를 검증한다. 통이미지 슬라이드·텍스트 이미지화·빈 슬라이드·"
                "스키마 위반을 reject 하고 교정 힌트를 반환한다."
            ),
            input_schema={
                "type": "object",
                "properties": {"document": _DOC_SCHEMA},
                "required": ["document"],
            },
        ),
        types.Tool(
            name="slidegraph_render",
            description=(
                "검증을 통과한 SlideGraph 문서를 편집가능 문서로 렌더한다. "
                "format=pptx(기본): 텍스트=실텍스트, 표/차트=네이티브(PowerPoint 편집 가능). "
                "format=pdf: 실텍스트(검색/복사)+벡터, CJK 폰트 임베드, 통이미지 flatten 금지. "
                "검증 실패 시 렌더하지 않고 위반을 반환한다."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "document": _DOC_SCHEMA,
                    "format": {"type": "string", "enum": ["pptx", "pdf", "html", "svg"],
                               "default": "pptx"},
                    "output_path": {"type": ["string", "null"], "default": None,
                                    "description": "미지정 시 임시경로에 생성"},
                    "assets_dir": {"type": ["string", "null"], "default": None,
                                   "description": "image source 상대경로 기준 디렉토리"},
                },
                "required": ["document"],
            },
        ),
    ])


async def call_tool(ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
    result = _dispatch(params.name, params.arguments or {})
    return types.CallToolResult(content=[
        types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))
    ])


def _dispatch(name: str, args: dict) -> dict:
    if name == "slidegraph_contract":
        return contract(include_examples=args.get("include_examples", True),
                        include_schema=args.get("include_schema", False))
    if name == "slidegraph_validate":
        return validate_doc(args["document"])
    if name == "slidegraph_render":
        fmt = args.get("format", "pptx")
        out = args.get("output_path") or os.path.join(
            tempfile.mkdtemp(prefix="slidegraph_"), f"deck.{fmt}")
        return render_doc(args["document"], out, assets_dir=args.get("assets_dir"), fmt=fmt)
    return {"error": f"unknown tool: {name}"}


server = Server("slidegraph", on_list_tools=list_tools, on_call_tool=call_tool)


async def main():
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def _run():
    """콘솔 엔트리포인트(slidegraph-mcp)."""
    import asyncio
    asyncio.run(main())


if __name__ == "__main__":
    _run()
