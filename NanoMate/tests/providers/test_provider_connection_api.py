"""Regression tests for NanoMate provider connection testing and LiteLLM resolution."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

_BACKEND_DIR = str(Path(__file__).resolve().parents[2] / "backend")
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from app.api.v1.endpoints.nanobot import get_nanobot_service, provider_router
from app.services.nanobot.api.provider import ProviderMixin
from app.services.nanobot.core import CommandResult
from nanobot.config.schema import Config
from nanobot.providers.litellm_provider import LiteLLMProvider


def _fake_response() -> SimpleNamespace:
    msg = SimpleNamespace(content="hi", tool_calls=None, reasoning_content=None, thinking_blocks=None)
    choice = SimpleNamespace(message=msg, finish_reason="stop")
    usage = SimpleNamespace(prompt_tokens=1, completion_tokens=1, total_tokens=2)
    return SimpleNamespace(choices=[choice], usage=usage)


class _DummyProviderService(ProviderMixin):
    def __init__(self) -> None:
        pass


@pytest.mark.asyncio
async def test_openrouter_default_and_bare_openai_model_avoid_usage_bug() -> None:
    cfg = Config()
    cfg.providers.openrouter.api_key = "sk-or-test-key"
    cfg.providers.openrouter.api_base = "https://openrouter.ai/api/v1"
    cfg.providers.openrouter.model = None

    service = _DummyProviderService()
    mock_acompletion = AsyncMock(return_value=_fake_response())

    with (
        patch("nanobot.config.loader.load_config", return_value=cfg),
        patch("litellm.acompletion", mock_acompletion),
    ):
        # Default model when none configured: valid OpenRouter vendor/model (not gpt-3.5-turbo)
        res_default = await service.provider_test("openrouter")
        assert res_default.success is True
        assert mock_acompletion.call_args.kwargs["model"] == "openrouter/meta-llama/llama-3.1-8b-instruct"

        # Bare OpenAI model submitted: normalized to openrouter/openai/gpt-3.5-turbo
        res_bare = await service.provider_test("openrouter", overrides={"model": "gpt-3.5-turbo"})
        assert res_bare.success is True
        assert mock_acompletion.call_args.kwargs["model"] == "openrouter/openai/gpt-3.5-turbo"

        # Already-prefixed vendor model: no triple openrouter/openrouter/... prefix
        res_prefixed = await service.provider_test(
            "openrouter",
            overrides={"model": "openrouter/anthropic/claude-sonnet-4-5"},
        )
        assert res_prefixed.success is True
        assert mock_acompletion.call_args.kwargs["model"] == "openrouter/anthropic/claude-sonnet-4-5"


@pytest.mark.asyncio
async def test_minimax_respects_submitted_model_and_valid_default() -> None:
    cfg = Config()
    cfg.providers.minimax.api_key = "mm-saved-key"
    cfg.providers.minimax.api_base = "https://api.minimax.chat/v1"
    cfg.providers.minimax.model = None

    service = _DummyProviderService()
    mock_acompletion = AsyncMock(return_value=_fake_response())

    with (
        patch("nanobot.config.loader.load_config", return_value=cfg),
        patch("litellm.acompletion", mock_acompletion),
    ):
        # 1. Submitted bare model from modal
        res1 = await service.provider_test(
            "minimax",
            overrides={"model": "MiniMax-M2.1", "api_key": "mm-s......-key"},
        )
        assert res1.success is True
        kw1 = mock_acompletion.call_args.kwargs
        assert kw1["model"] == "minimax/MiniMax-M2.1"
        assert kw1["api_key"] == "mm-saved-key"  # masked override falls back to saved key
        assert kw1["api_base"] == "https://api.minimax.chat/v1"

        # 2. Submitted prefixed model from modal (no double minimax/minimax/ prefix)
        res2 = await service.provider_test("minimax", overrides={"model": "minimax/MiniMax-M2.1"})
        assert res2.success is True
        assert mock_acompletion.call_args.kwargs["model"] == "minimax/MiniMax-M2.1"

        # 3. No submitted or saved model -> valid MiniMax default, NEVER gpt-3.5-turbo
        res3 = await service.provider_test("minimax")
        assert res3.success is True
        assert mock_acompletion.call_args.kwargs["model"] == "minimax/MiniMax-M2.7"
        assert "gpt-3.5-turbo" not in mock_acompletion.call_args.kwargs["model"]


@pytest.mark.asyncio
async def test_vertexai_passes_project_and_location_not_api_base() -> None:
    cfg = Config()
    cfg.providers.vertexai.api_key = "my-gcp-project-123"
    cfg.providers.vertexai.api_base = "global"
    cfg.providers.vertexai.model = "gemini/gemini-3-flash-preview"

    service = _DummyProviderService()
    mock_acompletion = AsyncMock(return_value=_fake_response())

    with (
        patch("nanobot.config.loader.load_config", return_value=cfg),
        patch("litellm.acompletion", mock_acompletion),
    ):
        res = await service.provider_test("vertexai")
        assert res.success is True
        kw = mock_acompletion.call_args.kwargs
        assert kw["model"] == "vertex_ai/gemini-3-flash-preview"
        assert kw["vertex_project"] == "my-gcp-project-123"
        assert kw["vertex_location"] == "global"
        assert "api_base" not in kw
        assert "api_key" not in kw


def test_litellm_provider_openrouter_and_vertexai_kwargs() -> None:
    or_provider = LiteLLMProvider(
        api_key="sk-or-test",
        api_base="https://openrouter.ai/api/v1",
        default_model="gpt-3.5-turbo",
        provider_name="openrouter",
    )
    assert or_provider._resolve_model("gpt-3.5-turbo") == "openrouter/openai/gpt-3.5-turbo"
    assert or_provider._resolve_model("openrouter/openai/gpt-4o-mini") == "openrouter/openai/gpt-4o-mini"
    assert or_provider._resolve_model("openrouter/free") == "openrouter/openrouter/free"

    vx_provider = LiteLLMProvider(
        api_key="my-gcp-project-123",
        api_base="global",
        default_model="gemini-3-flash-preview",
        provider_name="vertexai",
    )
    kwargs, _ = vx_provider._build_chat_kwargs(
        messages=[{"role": "user", "content": "hi"}],
        tools=None,
        model=None,
        max_tokens=16,
        temperature=0.1,
        reasoning_effort=None,
        tool_choice=None,
    )
    assert kwargs["model"] == "vertex_ai/gemini-3-flash-preview"
    assert kwargs["vertex_project"] == "my-gcp-project-123"
    assert kwargs["vertex_location"] == "global"
    assert "api_base" not in kwargs
    assert "api_key" not in kwargs


def test_provider_test_route_accepts_empty_and_json_body() -> None:
    app = FastAPI()
    app.include_router(provider_router, prefix="/api/v1/nanobot/providers")

    recorded: list[tuple[str, dict | None]] = []

    class _FakeService:
        async def provider_test(self, provider_name: str, overrides: dict | None = None) -> CommandResult:
            recorded.append((provider_name, overrides))
            return CommandResult(success=True, output="Connection successful")

    app.dependency_overrides[get_nanobot_service] = lambda: _FakeService()
    client = TestClient(app)

    r1 = client.post("/api/v1/nanobot/providers/minimax/test")
    assert r1.status_code == 200
    assert recorded[-1] == ("minimax", None)

    r2 = client.post(
        "/api/v1/nanobot/providers/minimax/test",
        json={"model": "minimax/MiniMax-M2.1"},
    )
    assert r2.status_code == 200
    assert recorded[-1] == ("minimax", {"model": "minimax/MiniMax-M2.1"})
