#!/usr/bin/env bash
# SlideGraph Plugin 설치 — venv 생성 + 의존성 + 자체 점검
# 사용: bash "<저장소 경로>/install.sh"
set -e
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
echo "▶ Python: $($PY --version)"
"$PY" -c 'import sys; assert sys.version_info>=(3,10), "Python 3.10+ 필요"'

echo "▶ venv 생성"
"$PY" -m venv venv
echo "▶ 편집 가능 설치(코어 + MCP + HTTP + 시험 의존성)"
./venv/bin/python -m pip install -e ".[all,dev]"

echo "▶ 강제 지시문 생성"
PYTHONPATH=. ./venv/bin/python scripts/export_contract.py

echo "▶ 자체 점검(테스트)"
./venv/bin/python -m pytest -q -k 'not headless and not browser'

cat <<EOF

✅ 설치 완료.
- Claude(MCP)  : "<저장소 경로>/venv/bin/slidegraph-mcp" (또는 .claude-plugin 등록 — USAGE.md 참고)
- GPT(Actions) : "<저장소 경로>/venv/bin/slidegraph-http"
- 강제 지시문  : prompts/enforcement_instructions.md
자세한 사용/강제 방법: USAGE.md
EOF
