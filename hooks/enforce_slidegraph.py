#!/usr/bin/env python3
"""SlideGraph 강제 훅 (Claude Code UserPromptSubmit).

사용자 프롬프트가 슬라이드/프레젠테이션/문서 생성 의도를 보이면, 생성계약을
additionalContext 로 주입해 통이미지 대신 SlideGraph + slidegraph_render 사용을 강제한다.

의존성 없음(표준 라이브러리만). prompts/enforcement_instructions.md 를 읽어 주입.
Claude Code 가 stdin 으로 {"prompt": "..."} JSON 을 전달하고, stdout JSON 의
hookSpecificOutput.additionalContext 를 컨텍스트로 추가한다.
"""
import json
import os
import sys

# 문서/슬라이드 생성 의도 키워드(한/영)
_KEYWORDS = [
    "슬라이드", "프레젠테이션", "ppt", "pptx", "발표자료", "장표", "슬라이드덱", "deck",
    "문서 만들", "문서만들", "보고서", "제안서", "pdf 만들", "표지",
    "slide", "presentation", "powerpoint", "keynote", "make a deck", "create slides",
]

_HERE = os.path.dirname(os.path.abspath(__file__))
_CONTRACT = os.path.join(os.path.dirname(_HERE), "prompts", "enforcement_instructions.md")


def _load_prompt_text():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return ""
    return str(data.get("prompt", "") or "")


def _wants_document(text: str) -> bool:
    t = text.lower()
    return any(k.lower() in t for k in _KEYWORDS)


def main():
    prompt = _load_prompt_text()
    if not _wants_document(prompt):
        sys.exit(0)  # 문서 요청 아님 → 개입 없음
    try:
        with open(_CONTRACT, encoding="utf-8") as f:
            contract = f.read()
    except OSError:
        sys.exit(0)
    context = (
        "[SlideGraph 강제] 이 요청은 문서/슬라이드 생성입니다. "
        "이미지로 그리지 말고 아래 규약대로 편집가능 SlideGraph JSON 을 만든 뒤 "
        "slidegraph_render 도구(format=pptx|pdf|html|svg)를 호출하세요.\n\n" + contract
    )
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        }
    }))
    sys.exit(0)


if __name__ == "__main__":
    main()
