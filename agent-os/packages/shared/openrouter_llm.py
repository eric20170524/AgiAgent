"""
OpenRouter LLM gateway for Agent-OS.

Reuses NanoMate LiteLLMProvider — does NOT reimplement chat completion protocol.
All model traffic goes through OpenRouter when this helper is used.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("OpenRouterLLM")

# Resolve NanoMate / nanobot_core for provider imports
_AGENT_OS_ROOT = Path(__file__).resolve().parents[2]
_NANOMATE_ROOT = _AGENT_OS_ROOT.parent / "NanoMate"
for _p in (str(_NANOMATE_ROOT), str(_NANOMATE_ROOT / "nanobot_core")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DEFAULT_OPENROUTER_BASE = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "anthropic/claude-sonnet-4.6"


class OpenRouterNotConfiguredError(RuntimeError):
    """Raised when providers.openrouter.api_key is missing."""


def normalize_openrouter_model(model: str | None) -> str:
    """
    Normalize model id for LiteLLM OpenRouter gateway.

    Pass OpenRouter-style ids like ``anthropic/claude-sonnet-4.6``.
    Strip a leading ``openrouter/`` if present to avoid double-prefixing
    (LiteLLMProvider adds ``openrouter/`` when provider_name=openrouter).
    """
    if not model or not str(model).strip():
        return DEFAULT_MODEL
    m = str(model).strip()
    while m.lower().startswith("openrouter/"):
        m = m[len("openrouter/") :]
    return m or DEFAULT_MODEL


def openrouter_configured() -> dict[str, Any]:
    """Return readiness info without constructing a full chat call."""
    try:
        from nanobot.config.loader import load_config

        config = load_config()
        or_cfg = getattr(config.providers, "openrouter", None)
        api_key = (getattr(or_cfg, "api_key", None) or "").strip() if or_cfg else ""
        api_base = (
            (getattr(or_cfg, "api_base", None) or "").strip()
            if or_cfg
            else ""
        ) or DEFAULT_OPENROUTER_BASE
        return {
            "configured": bool(api_key),
            "api_base": api_base,
            "has_key": bool(api_key),
            "default_agent_model": getattr(config.agents.defaults, "model", None),
        }
    except Exception as e:
        return {
            "configured": False,
            "api_base": DEFAULT_OPENROUTER_BASE,
            "has_key": False,
            "error": str(e),
        }


def make_openrouter_provider(default_model: str | None = None):
    """
    Build a LiteLLMProvider forced onto the OpenRouter gateway.

    Reuses nanobot config + LiteLLMProvider; does not invent a new HTTP client.
    """
    from nanobot.config.loader import load_config
    from nanobot.providers.base import GenerationSettings
    from nanobot.providers.litellm_provider import LiteLLMProvider

    config = load_config()
    or_cfg = getattr(config.providers, "openrouter", None)
    api_key = (getattr(or_cfg, "api_key", None) or "").strip() if or_cfg else ""
    if not api_key:
        # Env fallback only if config key empty (OpenRouter registry env_key)
        api_key = (os.environ.get("OPENROUTER_API_KEY") or "").strip()
    if not api_key:
        raise OpenRouterNotConfiguredError(
            "OpenRouter API key not configured. Set providers.openrouter.api_key "
            "in ~/.nanobot/config.json or OPENROUTER_API_KEY env."
        )

    api_base = (
        (getattr(or_cfg, "api_base", None) or "").strip() if or_cfg else ""
    ) or DEFAULT_OPENROUTER_BASE
    extra_headers = getattr(or_cfg, "extra_headers", None) if or_cfg else None
    model = normalize_openrouter_model(default_model or DEFAULT_MODEL)

    provider = LiteLLMProvider(
        api_key=api_key,
        api_base=api_base,
        default_model=model,
        extra_headers=extra_headers if isinstance(extra_headers, dict) else None,
        provider_name="openrouter",
    )
    defaults = config.agents.defaults
    provider.generation = GenerationSettings(
        temperature=getattr(defaults, "temperature", 0.4) or 0.4,
        max_tokens=getattr(defaults, "max_tokens", 8192) or 8192,
        reasoning_effort=getattr(defaults, "reasoning_effort", None),
    )
    logger.info(
        "OpenRouter LiteLLMProvider ready (default_model=%s, api_base=%s)",
        model,
        api_base,
    )
    return provider


async def chat_text(
    provider: Any,
    messages: list[dict[str, Any]],
    *,
    model: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> str:
    """
    Thin wrapper over provider.chat_with_retry — single text response.

    Raises RuntimeError on provider error finish_reason.
    """
    target = normalize_openrouter_model(model) if model else None
    kw: dict[str, Any] = {"messages": messages, "model": target}
    if temperature is not None:
        kw["temperature"] = temperature
    if max_tokens is not None:
        kw["max_tokens"] = max_tokens

    response = await provider.chat_with_retry(**kw)
    if getattr(response, "finish_reason", None) == "error":
        raise RuntimeError(f"LLM error: {getattr(response, 'content', None) or 'unknown'}")
    content = getattr(response, "content", None) or ""
    return str(content).strip()


async def probe_models(
    model_ids: list[str],
    *,
    concurrency: int = 3,
    max_tokens: int = 16,
) -> list[dict[str, Any]]:
    """
    Ping each OpenRouter model with a tiny chat call via LiteLLMProvider.

    Returns per-model {id, ok, latency_ms, error?, sample?}.
    """
    import asyncio
    import time

    if not model_ids:
        return []

    provider = make_openrouter_provider(default_model=normalize_openrouter_model(model_ids[0]))
    sem = asyncio.Semaphore(max(1, concurrency))

    async def _one(mid: str) -> dict[str, Any]:
        model = normalize_openrouter_model(mid)
        t0 = time.time()
        async with sem:
            try:
                text = await chat_text(
                    provider,
                    [
                        {
                            "role": "user",
                            "content": "Reply with exactly one word: pong",
                        }
                    ],
                    model=model,
                    temperature=0.0,
                    max_tokens=max_tokens,
                )
                return {
                    "id": model,
                    "ok": True,
                    "latency_ms": int((time.time() - t0) * 1000),
                    "sample": (text or "")[:120],
                }
            except Exception as e:
                return {
                    "id": model,
                    "ok": False,
                    "latency_ms": int((time.time() - t0) * 1000),
                    "error": str(e)[:500],
                }

    return list(await asyncio.gather(*[_one(m) for m in model_ids]))


# ---------------------------------------------------------------------------
# Requirement attachments (text excerpts for design-judge context)
# ---------------------------------------------------------------------------

MAX_ATTACHMENT_CHARS = 80_000  # per file after decode
MAX_ATTACHMENTS = 12
MAX_TOTAL_ATTACHMENT_CHARS = 200_000


def normalize_attachments(raw: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """
    Normalize attachment payloads from API.

    Expected item keys: name, content (text), optional media_type / size.
    Truncates oversized content; drops empty items.
    """
    if not raw:
        return []
    out: list[dict[str, Any]] = []
    total = 0
    for item in raw[:MAX_ATTACHMENTS]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "attachment").strip() or "attachment"
        content = item.get("content")
        if content is None:
            continue
        text = str(content)
        truncated = False
        if len(text) > MAX_ATTACHMENT_CHARS:
            text = text[:MAX_ATTACHMENT_CHARS]
            truncated = True
        if total + len(text) > MAX_TOTAL_ATTACHMENT_CHARS:
            remain = MAX_TOTAL_ATTACHMENT_CHARS - total
            if remain <= 0:
                break
            text = text[:remain]
            truncated = True
        total += len(text)
        out.append(
            {
                "name": name,
                "content": text,
                "media_type": str(item.get("media_type") or item.get("type") or "text/plain"),
                "size": int(item.get("size") or len(text)),
                "truncated": truncated or bool(item.get("truncated")),
            }
        )
    return out


def build_requirement_with_attachments(
    requirement: str,
    attachments: list[dict[str, Any]] | None = None,
) -> str:
    """Compose user requirement + file excerpts for LLM prompts."""
    base = (requirement or "").strip()
    files = normalize_attachments(attachments)
    if not files:
        return base
    parts = [base] if base else []
    parts.append("\n\n---\n## Attached files\n")
    for f in files:
        flag = " (truncated)" if f.get("truncated") else ""
        parts.append(f"\n### File: {f['name']}{flag}\n```\n{f['content']}\n```\n")
    return "".join(parts).strip()