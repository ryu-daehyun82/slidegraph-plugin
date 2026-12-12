"""SlideGraph IR — 스키마 로딩 + JSON Schema 검증 (§4).

스키마: schema/slidegraph.v0.1.json (draft 2020-12)
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

from jsonschema import Draft202012Validator

SCHEMA_ID = "slidegraph.v0.1"
_SCHEMA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "schema", "slidegraph.v0.1.json",
)


@lru_cache(maxsize=1)
def load_schema() -> dict:
    """JSON Schema 로드(캐시)."""
    with open(_SCHEMA_PATH, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    schema = load_schema()
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validate_schema(doc: dict) -> list[str]:
    """문서를 JSON Schema로 검증. 위반 메시지 리스트 반환(빈 리스트 = 통과).

    각 메시지는 `<경로>: <사유>` 형식.
    """
    msgs = []
    for e in sorted(_validator().iter_errors(doc), key=lambda e: list(e.path)):
        loc = "/".join(str(p) for p in e.path) or "(root)"
        msgs.append(f"{loc}: {e.message}")
    return msgs