"""Unit tests for Design Judge helpers (no live LLM calls)."""

from __future__ import annotations

import sys
from pathlib import Path

agent_os_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(agent_os_root))

from packages.shared.openrouter_llm import (
    build_requirement_with_attachments,
    normalize_attachments,
    normalize_openrouter_model,
)
from packages.shared.design_judge_graph import _extract_json_object, LANGGRAPH_AVAILABLE


def test_normalize_strips_openrouter_prefix():
    assert normalize_openrouter_model("openrouter/anthropic/claude-sonnet-4.6") == "anthropic/claude-sonnet-4.6"
    assert normalize_openrouter_model("anthropic/claude-sonnet-4.6") == "anthropic/claude-sonnet-4.6"
    assert normalize_openrouter_model("openrouter/x-ai/grok-4.5") == "x-ai/grok-4.5"
    assert normalize_openrouter_model("  ") != ""
    assert normalize_openrouter_model(None) != ""


def test_extract_json_object_from_fence():
    text = """Here is the result:
```json
{"scores": [], "best_id": "a", "summary": "ok"}
```
"""
    data = _extract_json_object(text)
    assert data["best_id"] == "a"
    assert data["summary"] == "ok"


def test_extract_json_object_raw():
    data = _extract_json_object('{"scores": [{"id": "x", "total": 40}], "best_id": "x", "summary": "s"}')
    assert data["best_id"] == "x"


def test_langgraph_importable():
    assert LANGGRAPH_AVAILABLE is True


def test_attachments_compose_requirement():
    files = normalize_attachments(
        [{"name": "a.md", "content": "hello world", "media_type": "text/markdown"}]
    )
    assert len(files) == 1
    composed = build_requirement_with_attachments("Need X", files)
    assert "Need X" in composed
    assert "a.md" in composed
    assert "hello world" in composed


if __name__ == "__main__":
    test_normalize_strips_openrouter_prefix()
    test_extract_json_object_from_fence()
    test_extract_json_object_raw()
    test_langgraph_importable()
    test_attachments_compose_requirement()
    print("OK: design_judge unit tests passed")
