"""Local CLI LLM providers (`agy` and `cursor`) for the NanoMate Tribunal."""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

LOCAL_CLI_PROVIDERS: tuple[str, ...] = ("agy", "cursor")

DEFAULT_AGY_MODELS: list[str] = [
    "gemini-4-neon-high",
    "gemini-4-neon-medium",
    "claude-sonnet-5-5-high",
    "claude-opus-5-5-high",
    "gemini-3.8-flash-medium",
    "gpt-oss-120b-medium",
]

DEFAULT_CURSOR_MODELS: list[str] = [
    "auto",
    "claude-4.5-sonnet",
    "claude-4.5-opus",
    "gpt-5",
    "gpt-5-codex",
    "gemini-2.5-pro",
    "composer-1",
]

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

_CACHE_TTL_SEC = 60.0
_CLI_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_MAX_PROMPT_CHARS = 120_000
_MAX_ARGV_PROMPT_CHARS = 20_000
_CLI_SEMAPHORES: dict[tuple[int, str], asyncio.Semaphore] = {}

_TRANSIENT_CLI_ERROR_MARKERS: tuple[str, ...] = (
    "etimedout",
    "econnreset",
    "econnrefused",
    "unavailable",
    "socket hang up",
    "connection reset",
    "connection refused",
    "connection closed",
    "broken pipe",
    "tls handshake timeout",
    "i/o timeout",
    "client.timeout",
    "unexpected eof",
    ": eof",
    "502",
    "503",
    "504",
    "429",
    "rate limit",
    "overloaded",
    "temporarily unavailable",
    "empty response content",
)
_TRANSIENT_EOF_RE = re.compile(r"\beof\b", re.IGNORECASE)
_PERMANENT_CLI_ERROR_MARKERS: tuple[str, ...] = (
    "cli timed out after",
    "actionrequirederror",
    "not included in your weekly usage",
    "not found on path",
    "not installed",
    "unauthorized",
    "authentication",
    "invalid model",
    "unknown model",
)


def recommended_cli_timeout(
    model: Optional[str] = None,
    default_sec: float = 180.0,
) -> float:
    """Return a model-appropriate per-turn timeout for local headless CLI providers."""
    env_override = os.environ.get("NANOMATE_CLI_TIMEOUT_SEC", "").strip()
    if env_override:
        try:
            parsed = float(env_override)
            if parsed >= 10.0:
                return parsed
        except ValueError:
            pass
    m = (model or "").strip().lower()
    if any(tok in m for tok in ("xhigh", "-max", "max-thinking")):
        return max(float(default_sec), 360.0)
    if any(tok in m for tok in ("-high", "thinking", "opus")):
        return max(float(default_sec), 300.0)
    return max(float(default_sec), 180.0)


def _get_cli_semaphore(provider_name: str) -> asyncio.Semaphore:
    """Return a bounded per-loop, per-provider concurrency semaphore for local CLI subprocesses."""
    loop = asyncio.get_running_loop()
    key = (id(loop), (provider_name or "cli").strip().lower())
    sem = _CLI_SEMAPHORES.get(key)
    if sem is None:
        raw_limit = os.environ.get("NANOMATE_CLI_MAX_CONCURRENCY", "3").strip()
        try:
            limit = max(1, min(8, int(raw_limit)))
        except ValueError:
            limit = 3
        sem = asyncio.Semaphore(limit)
        _CLI_SEMAPHORES[key] = sem
    return sem


def _is_transient_cli_error(error_text: Optional[str]) -> bool:
    """Return True for fast transient network/5xx/SSE-EOF CLI errors worth retrying."""
    lower = (error_text or "").strip().lower()
    if not lower:
        return False
    if any(marker in lower for marker in _PERMANENT_CLI_ERROR_MARKERS):
        return False
    if any(marker in lower for marker in _TRANSIENT_CLI_ERROR_MARKERS):
        return True
    return bool(_TRANSIENT_EOF_RE.search(lower))


@dataclass
class _FallbackLLMResponse:
    """Minimal LLMResponse shape when nanobot.providers.base cannot be imported."""

    content: Optional[str]
    tool_calls: list[Any] = field(default_factory=list)
    finish_reason: str = "stop"
    usage: dict[str, int] = field(default_factory=dict)
    reasoning_content: Optional[str] = None
    thinking_blocks: Optional[list[dict[str, Any]]] = None

    @property
    def has_tool_calls(self) -> bool:
        return len(self.tool_calls) > 0


def _make_llm_response(
    content: Optional[str],
    finish_reason: str = "stop",
    usage: Optional[dict[str, int]] = None,
) -> Any:
    """Return nanobot.providers.base.LLMResponse or compatible fallback dataclass."""
    clean_usage = {k: int(v) for k, v in (usage or {}).items() if isinstance(v, (int, float))}
    try:
        from nanomate_ext import ensure_nanobot_on_path

        ensure_nanobot_on_path()
        from nanobot.providers.base import LLMResponse

        return LLMResponse(
            content=content,
            finish_reason=finish_reason,
            usage=clean_usage,
        )
    except Exception:
        return _FallbackLLMResponse(
            content=content,
            finish_reason=finish_reason,
            usage=clean_usage,
        )


def clear_cli_detection_cache() -> None:
    """Clear cached CLI binary & model detection results."""
    _CLI_CACHE.clear()


def _wrap_subprocess_cmd(binary: str, args: list[str]) -> list[str]:
    """Ensure Windows .cmd/.bat launchers execute cleanly without shell=True."""
    if sys.platform == "win32" and binary.lower().endswith((".cmd", ".bat")):
        return ["cmd.exe", "/c", binary, *args]
    return [binary, *args]


def _run_sync_cmd(
    binary: str,
    args: list[str],
    timeout_sec: float = 8.0,
) -> tuple[int, str, str]:
    """Run a short diagnostic CLI command safely."""
    cmd = _wrap_subprocess_cmd(binary, args)
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_sec,
        stdin=subprocess.DEVNULL,
    )
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def _parse_agy_models(output: str) -> list[str]:
    """Parse `agy models` tab-separated output into ordered model IDs."""
    models: list[str] = []
    for raw_line in (output or "").splitlines():
        line = raw_line.strip()
        if not line or line.lower().startswith("fetching "):
            continue
        model_id = line.split("\t", 1)[0].split()[0].strip()
        if model_id and model_id not in models:
            models.append(model_id)
    return models


def _parse_cursor_models(output: str) -> list[str]:
    """Parse `cursor-agent --list-models` output into model IDs."""
    models: list[str] = []
    for raw_line in (output or "").splitlines():
        clean_line = _ANSI_RE.sub("", raw_line).strip().lstrip("-* ").strip()
        if not clean_line:
            continue
        lower = clean_line.lower()
        if lower.startswith(("available", "models", "usage:", "note:", "tip:", "loading")):
            continue
        token = clean_line.split("\t", 1)[0].split(" - ", 1)[0].split()[0].strip()
        if not token or token.endswith(":"):
            continue
        if token not in models:
            models.append(token)
    return models


def _is_grok_agent_binary(candidate: str) -> bool:
    """Guard against Grok CLI (`~/.grok/bin/agent.exe`) masquerading as Cursor Agent."""
    lowered = candidate.lower().replace("\\", "/")
    if "/.grok/" in lowered:
        return True
    try:
        _, out, err = _run_sync_cmd(candidate, ["--version"], timeout_sec=3.0)
        combined = f"{out}\n{err}".lower()
        if "grok" in combined:
            return True
    except Exception:
        pass
    return False


def _find_cursor_headless_binary() -> Optional[str]:
    """Locate standalone Cursor headless Agent CLI without mistaking Grok CLI."""
    override = os.environ.get("CURSOR_CLI_BIN", "").strip()
    if override:
        p = Path(override).expanduser()
        if p.exists() and not _is_grok_agent_binary(str(p)):
            return str(p)

    candidates: list[str] = []
    which_ca = shutil.which("cursor-agent")
    if which_ca:
        candidates.append(which_ca)

    local_app = os.environ.get("LOCALAPPDATA", "")
    home_dir = str(Path.home())
    probe_paths = [
        Path(local_app) / "cursor-agent" / "cursor-agent.cmd" if local_app else None,
        Path(local_app) / "cursor-agent" / "cursor-agent.exe" if local_app else None,
        Path(local_app) / "cursor-agent" / "agent.cmd" if local_app else None,
        Path(local_app) / "cursor-agent" / "agent.exe" if local_app else None,
        Path(home_dir) / ".local" / "bin" / "cursor-agent",
        Path(home_dir) / ".local" / "bin" / "cursor-agent.exe",
    ]
    for p in probe_paths:
        if p is not None and p.exists():
            candidates.append(str(p))

    for cand in candidates:
        if not _is_grok_agent_binary(cand):
            return cand
    return None


def detect_agy_cli(refresh: bool = False) -> dict[str, Any]:
    """Detect local `agy` CLI availability and live model list."""
    now = time.monotonic()
    cached = _CLI_CACHE.get("agy")
    if not refresh and cached and (now - cached[0]) < _CACHE_TTL_SEC:
        return dict(cached[1])

    override = os.environ.get("AGY_CLI_BIN", "").strip()
    binary = override if (override and Path(override).exists()) else shutil.which("agy")

    models: list[str] = list(DEFAULT_AGY_MODELS)
    available = False
    status_detail = "未检测到 agy CLI（请确认 agy 已加入系统 PATH 或配置 AGY_CLI_BIN）"

    if binary:
        available = True
        try:
            rc, out, _ = _run_sync_cmd(binary, ["models"], timeout_sec=8.0)
            parsed = _parse_agy_models(out)
            if rc == 0 and parsed:
                models = parsed
                status_detail = f"已就绪（检测到 {len(models)} 个可用模型）"
            else:
                status_detail = "已检测到 agy CLI（使用预设模型列表）"
        except Exception as exc:
            status_detail = f"已检测到 agy CLI（模型列表读取超时，使用默认列表: {exc}）"

    default_model = (
        "gemini-4-neon-high" if "gemini-4-neon-high" in models else (models[0] if models else "gemini-4-neon-high")
    )
    meta: dict[str, Any] = {
        "provider_name": "agy",
        "display_name": "AGY 本机 CLI",
        "model": default_model,
        "available_models": models,
        "family": "google" if "gemini" in default_model else "anthropic",
        "is_gateway": False,
        "is_local": True,
        "is_cli": True,
        "available": available,
        "headless_ready": available,
        "cli_path": binary,
        "api_base": None,
        "status_detail": status_detail,
        "install_hint": None,
    }
    _CLI_CACHE["agy"] = (now, dict(meta))
    return meta


def detect_cursor_cli(refresh: bool = False) -> dict[str, Any]:
    """Detect local Cursor headless Agent CLI (cursor-agent) and Cursor IDE."""
    now = time.monotonic()
    cached = _CLI_CACHE.get("cursor")
    if not refresh and cached and (now - cached[0]) < _CACHE_TTL_SEC:
        return dict(cached[1])

    headless_bin = _find_cursor_headless_binary()
    ide_bin = shutil.which("cursor")
    models: list[str] = list(DEFAULT_CURSOR_MODELS)
    install_hint = "irm 'https://cursor.com/install?win32=true' | iex"

    if headless_bin:
        try:
            rc, out, _ = _run_sync_cmd(headless_bin, ["--list-models"], timeout_sec=6.0)
            parsed = _parse_cursor_models(out)
            if rc == 0 and parsed:
                models = parsed
        except Exception:
            pass
        available = True
        headless_ready = True
        status_detail = f"Cursor Agent CLI 已就绪（{len(models)} 个候选模型）"
        cli_path: Optional[str] = headless_bin
        hint_out: Optional[str] = None
    elif ide_bin:
        available = False
        headless_ready = False
        status_detail = (
            "检测到 Cursor IDE，但尚未安装无头 Agent CLI（cursor-agent）；"
            "请先安装并登录后用于无头评审"
        )
        cli_path = ide_bin
        hint_out = install_hint
    else:
        available = False
        headless_ready = False
        status_detail = "未检测到 Cursor Agent CLI（cursor-agent）"
        cli_path = None
        hint_out = install_hint

    default_model = models[0] if models else "claude-4.5-sonnet"
    meta: dict[str, Any] = {
        "provider_name": "cursor",
        "display_name": "Cursor 本机 CLI",
        "model": default_model,
        "available_models": models,
        "family": "anthropic" if "claude" in default_model else "openai",
        "is_gateway": False,
        "is_local": True,
        "is_cli": True,
        "available": available,
        "headless_ready": headless_ready,
        "cli_path": cli_path,
        "api_base": None,
        "status_detail": status_detail,
        "install_hint": hint_out,
    }
    _CLI_CACHE["cursor"] = (now, dict(meta))
    return meta


def discover_local_cli_providers(refresh: bool = False) -> list[dict[str, Any]]:
    """Return metadata entries for supported local CLI providers (`agy`, `cursor`)."""
    return [detect_agy_cli(refresh=refresh), detect_cursor_cli(refresh=refresh)]


def _render_messages_to_prompt(
    messages: list[dict[str, Any]],
    project_path: Optional[Path] = None,
    max_chars: int = _MAX_PROMPT_CHARS,
) -> str:
    """Combine system/user chat messages into one self-contained CLI prompt.

    If truncation is ever needed, preserves BOTH the head (guard/system instructions)
    and the tail (active proposals, critiques, open issues, output schema) by trimming
    only middle auxiliary context—never silently chopping off the tail.
    """
    sections: list[str] = []
    if project_path is not None:
        sections.append(
            f"[Bound Project Path (Read-Only Grounding)]\n{project_path}\n"
            "Only inspect files via read-only inspection; do NOT modify files or execute destructive commands."
        )
    sections.append(
        "[Headless CLI Execution Guard]\n"
        "You are running non-interactively without a human operator. "
        "Use local read-only file inspection tools ONLY (read, grep, glob, list). "
        "NEVER invoke web_search, web_fetch, MCP tools, or any tool requiring interactive approval. "
        "Keep file inspection focused and bounded (prefer targeted reads/greps) so you finish well "
        "within the turn budget, then return the requested strict JSON concisely. "
        "Follow the required output language policy (default: Simplified Chinese / 简体中文 for all "
        "natural-language fields while preserving exact JSON keys, enum tokens, code identifiers, and file paths)."
    )
    for msg in messages:
        role = str(msg.get("role") or "user").upper()
        content = msg.get("content")
        if content is None:
            continue
        text = str(content).strip()
        if text:
            sections.append(f"[{role}]\n{text}")
    joined = "\n\n".join(sections)
    limit = max(2000, int(max_chars))
    if len(joined) > limit:
        marker = "\n\n[... middle auxiliary context omitted to fit CLI prompt budget ...]\n\n"
        budget = max(500, limit - len(marker))
        head_budget = int(budget * 0.30)
        tail_budget = budget - head_budget
        joined = f"{joined[:head_budget]}{marker}{joined[-tail_budget:]}"
    return joined


def _extract_last_json_object(stdout_text: str) -> Optional[dict[str, Any]]:
    """Extract the final JSON object from CLI stdout (tolerating warning lines)."""
    raw = (stdout_text or "").strip()
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    for line in reversed(raw.splitlines()):
        cand = line.strip()
        if cand.startswith("{") and cand.endswith("}"):
            try:
                parsed = json.loads(cand)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                continue
    # Fallback for pretty-printed multi-line JSON preceded by warning lines
    last_open = raw.rfind("\n{")
    if last_open != -1:
        try:
            parsed = json.loads(raw[last_open + 1 :])
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return None


def _extract_agy_stream_text_deltas(stdout_text: str) -> str:
    """Recover concatenated agent_response text_delta chunks from `agy --output-format stream-json`."""
    chunks: list[str] = []
    for raw_line in (stdout_text or "").splitlines():
        line = raw_line.strip()
        if not (line.startswith("{") and line.endswith("}")):
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        if not isinstance(ev, dict) or ev.get("event") != "step_update":
            continue
        su = ev.get("step_update")
        if isinstance(su, dict) and su.get("step_type") == "agent_response":
            delta = su.get("text_delta")
            if isinstance(delta, str) and delta:
                chunks.append(delta)
    return "".join(chunks).strip()


def _kill_process_tree(proc: asyncio.subprocess.Process) -> None:
    """Terminate a subprocess and any Windows child processes cleanly."""
    pid = getattr(proc, "pid", None)
    if pid is None:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                timeout=5.0,
            )
            return
        except Exception:
            pass
    try:
        proc.kill()
    except Exception:
        pass


class _BaseCLIProvider:
    """Shared async subprocess execution helpers for local CLI LLM providers."""

    is_cli_provider: bool = True
    provider_name: str = ""

    def __init__(
        self,
        default_model: str,
        project_path: Optional[str | Path] = None,
        binary_path: Optional[str] = None,
        timeout_sec: Optional[float] = None,
    ) -> None:
        self.default_model = default_model
        self.project_path = (
            Path(project_path).expanduser().resolve() if project_path else None
        )
        self.binary_path = binary_path
        self._explicit_timeout = timeout_sec is not None
        self.timeout_sec = (
            max(10.0, float(timeout_sec))
            if timeout_sec is not None
            else recommended_cli_timeout(default_model)
        )

    def get_default_model(self) -> str:
        return self.default_model

    def resolve_timeout_for_model(self, model: Optional[str] = None) -> float:
        """Compute effective turn timeout for a specific model."""
        if self._explicit_timeout:
            return self.timeout_sec
        return max(self.timeout_sec, recommended_cli_timeout(model or self.default_model))

    async def _run_subprocess(
        self,
        binary: str,
        args: list[str],
        cwd: Optional[Path] = None,
        stdin_text: Optional[str] = None,
        timeout_sec: Optional[float] = None,
    ) -> tuple[int, str, str]:
        cmd = _wrap_subprocess_cmd(binary, args)
        run_cwd = str(cwd) if (cwd is not None and cwd.exists() and cwd.is_dir()) else None
        stdin_mode = (
            asyncio.subprocess.PIPE if stdin_text is not None else asyncio.subprocess.DEVNULL
        )
        effective_timeout = max(10.0, float(timeout_sec if timeout_sec is not None else self.timeout_sec))
        input_bytes = stdin_text.encode("utf-8") if stdin_text is not None else None
        sem = _get_cli_semaphore(self.provider_name)
        async with sem:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=run_cwd,
                stdin=stdin_mode,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                out_b, err_b = await asyncio.wait_for(
                    proc.communicate(input=input_bytes), timeout=effective_timeout
                )
            except asyncio.TimeoutError:
                _kill_process_tree(proc)
                try:
                    await asyncio.wait_for(proc.wait(), timeout=3.0)
                except Exception:
                    pass
                raise TimeoutError(
                    f"{self.provider_name} CLI timed out after {int(effective_timeout)}s"
                )
            except asyncio.CancelledError:
                _kill_process_tree(proc)
                try:
                    await asyncio.wait_for(proc.wait(), timeout=3.0)
                except Exception:
                    pass
                raise
        return (
            int(proc.returncode or 0),
            out_b.decode("utf-8", errors="replace"),
            err_b.decode("utf-8", errors="replace"),
        )

    _CLI_RETRY_DELAYS: tuple[float, ...] = (2.0, 5.0)

    async def chat_with_retry(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[list[dict[str, Any]]] = None,
        model: Optional[str] = None,
        max_tokens: int = 4096,
        temperature: float = 0.2,
        reasoning_effort: Optional[str] = None,
    ) -> Any:
        last_resp: Any = None
        for attempt, delay in enumerate((*self._CLI_RETRY_DELAYS, None), start=1):
            resp = await self.chat(
                messages=messages,
                tools=tools,
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                reasoning_effort=reasoning_effort,
            )
            last_resp = resp
            if getattr(resp, "finish_reason", None) != "error":
                return resp
            if delay is None or not _is_transient_cli_error(getattr(resp, "content", None)):
                return resp
            await asyncio.sleep(delay)
        return last_resp


class AgyCLIProvider(_BaseCLIProvider):
    """Execute Tribunal turns via the local `agy` CLI in sandboxed print mode."""

    provider_name = "agy"

    def __init__(
        self,
        default_model: str = "gemini-4-neon-high",
        project_path: Optional[str | Path] = None,
        binary_path: Optional[str] = None,
        timeout_sec: Optional[float] = None,
    ) -> None:
        super().__init__(
            default_model=default_model,
            project_path=project_path,
            binary_path=binary_path,
            timeout_sec=timeout_sec,
        )

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[list[dict[str, Any]]] = None,
        model: Optional[str] = None,
        max_tokens: int = 4096,
        temperature: float = 0.2,
        reasoning_effort: Optional[str] = None,
    ) -> Any:
        del tools, max_tokens, temperature, reasoning_effort
        binary = self.binary_path or detect_agy_cli().get("cli_path")
        if not binary:
            return _make_llm_response(
                content="Local `agy` CLI binary was not found on PATH.",
                finish_reason="error",
            )

        target_model = (model or self.default_model or "gemini-4-neon-high").strip()
        prompt_text = _render_messages_to_prompt(
            messages, self.project_path, max_chars=_MAX_PROMPT_CHARS
        )
        effective_timeout = self.resolve_timeout_for_model(target_model)
        timeout_arg = f"{max(15, int(effective_timeout))}s"
        argv_limit = (
            6500
            if (sys.platform == "win32" and binary.lower().endswith((".cmd", ".bat")))
            else _MAX_ARGV_PROMPT_CHARS
        )
        use_stream_stdin = len(prompt_text) > argv_limit

        if use_stream_stdin:
            # Deliver large prompts over stdin via stream-json to bypass Windows argv length limits.
            args: list[str] = [
                "--input-format",
                "stream-json",
                "--output-format",
                "stream-json",
                "--model",
                target_model,
                "--sandbox",
                "--disable-slash-commands",
                "--print-timeout",
                timeout_arg,
            ]
            if self.project_path is not None and self.project_path.exists():
                args.extend(["--add-dir", str(self.project_path)])
            stdin_payload: Optional[str] = (
                json.dumps(
                    {
                        "event": "user",
                        "message": {"role": "user", "content": prompt_text},
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
        else:
            args = [
                "--output-format",
                "json",
                "--model",
                target_model,
                "--sandbox",
                "--disable-slash-commands",
                "--print-timeout",
                timeout_arg,
            ]
            if self.project_path is not None and self.project_path.exists():
                args.extend(["--add-dir", str(self.project_path)])
            args.append(f"--print={prompt_text}")
            stdin_payload = None

        try:
            # Give agy 20s headroom past --print-timeout to flush its final JSON cleanly.
            rc, stdout, stderr = await self._run_subprocess(
                binary,
                args,
                cwd=self.project_path,
                stdin_text=stdin_payload,
                timeout_sec=effective_timeout + 20.0,
            )
        except Exception as exc:
            return _make_llm_response(content=str(exc), finish_reason="error")

        payload = _extract_last_json_object(stdout)
        if payload is not None:
            # Unwrap stream-json envelope {"event": "result", "result": {...}}
            if payload.get("event") == "result" and isinstance(payload.get("result"), dict):
                payload = payload["result"]
            status = str(payload.get("status") or "").upper()
            if status and status != "SUCCESS":
                err_msg = payload.get("error") or payload.get("response") or stderr or stdout
                return _make_llm_response(content=str(err_msg), finish_reason="error")
            usage_raw = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
            usage = {
                "prompt_tokens": int(usage_raw.get("input_tokens") or 0),
                "completion_tokens": int(usage_raw.get("output_tokens") or 0),
                "reasoning_tokens": int(usage_raw.get("thinking_tokens") or 0),
                "total_tokens": int(usage_raw.get("total_tokens") or 0),
            }
            content = str(
                payload.get("response") or payload.get("result") or payload.get("output") or ""
            ).strip()
            if not content:
                content = _extract_agy_stream_text_deltas(stdout)
            if not content:
                return _make_llm_response(
                    content="agy CLI returned empty response content (possible turn/timeout exhaustion).",
                    finish_reason="error",
                    usage=usage,
                )
            return _make_llm_response(content=content, finish_reason="stop", usage=usage)

        if rc != 0:
            return _make_llm_response(
                content=(stderr or stdout or f"agy exited with code {rc}").strip(),
                finish_reason="error",
            )
        plain_out = stdout.strip()
        if not plain_out:
            return _make_llm_response(
                content="agy CLI returned empty response content.",
                finish_reason="error",
            )
        return _make_llm_response(content=plain_out, finish_reason="stop")


class CursorCLIProvider(_BaseCLIProvider):
    """Execute Tribunal turns via local standalone Cursor Agent CLI (`cursor-agent`)."""

    provider_name = "cursor"

    def __init__(
        self,
        default_model: str = "auto",
        project_path: Optional[str | Path] = None,
        binary_path: Optional[str] = None,
        timeout_sec: Optional[float] = None,
    ) -> None:
        super().__init__(
            default_model=default_model,
            project_path=project_path,
            binary_path=binary_path,
            timeout_sec=timeout_sec,
        )

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[list[dict[str, Any]]] = None,
        model: Optional[str] = None,
        max_tokens: int = 4096,
        temperature: float = 0.2,
        reasoning_effort: Optional[str] = None,
    ) -> Any:
        del tools, max_tokens, temperature, reasoning_effort
        binary = self.binary_path or _find_cursor_headless_binary()
        if not binary:
            return _make_llm_response(
                content=(
                    "Cursor headless Agent CLI (`cursor-agent`) is not installed on this machine. "
                    "Install via PowerShell: irm 'https://cursor.com/install?win32=true' | iex, "
                    "then run `cursor-agent login` (or set CURSOR_CLI_BIN)."
                ),
                finish_reason="error",
            )

        target_model = (model or self.default_model or "auto").strip()
        prompt_text = _render_messages_to_prompt(messages, self.project_path)
        effective_timeout = self.resolve_timeout_for_model(target_model)
        # Enforce read-only plan mode and avoid --force / --yolo; pass prompt via stdin
        # so multi-line text/JSON survives Windows cmd.exe /c cursor-agent.cmd cleanly.
        # Cursor's `--sandbox enabled` is only supported on macOS/Linux (errors on Windows).
        args: list[str] = [
            "-p",
            "--mode",
            "plan",
            "--trust",
            "--output-format",
            "json",
            "--model",
            target_model,
        ]
        if sys.platform != "win32":
            args.extend(["--sandbox", "enabled"])
        if self.project_path is not None and self.project_path.exists():
            args.extend(["--workspace", str(self.project_path)])
        try:
            rc, stdout, stderr = await self._run_subprocess(
                binary,
                args,
                cwd=self.project_path,
                stdin_text=prompt_text,
                timeout_sec=effective_timeout,
            )
        except Exception as exc:
            return _make_llm_response(content=str(exc), finish_reason="error")

        payload = _extract_last_json_object(stdout)
        if payload is not None:
            if payload.get("is_error") is True:
                return _make_llm_response(
                    content=str(payload.get("result") or stderr or stdout),
                    finish_reason="error",
                )
            usage_raw = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
            in_tok = int(usage_raw.get("inputTokens") or usage_raw.get("input_tokens") or 0)
            out_tok = int(usage_raw.get("outputTokens") or usage_raw.get("output_tokens") or 0)
            reason_tok = int(
                usage_raw.get("reasoningTokens") or usage_raw.get("reasoning_tokens") or 0
            )
            tot_tok = int(usage_raw.get("total_tokens") or (in_tok + out_tok + reason_tok))
            usage = {
                "prompt_tokens": in_tok,
                "completion_tokens": out_tok,
                "reasoning_tokens": reason_tok,
                "total_tokens": tot_tok,
            }
            content = str(payload.get("result") or payload.get("response") or "").strip()
            if not content:
                return _make_llm_response(
                    content="cursor-agent CLI returned empty response content.",
                    finish_reason="error",
                    usage=usage,
                )
            return _make_llm_response(content=content, finish_reason="stop", usage=usage)

        if rc != 0:
            return _make_llm_response(
                content=(stderr or stdout or f"cursor-agent exited with code {rc}").strip(),
                finish_reason="error",
            )
        plain_out = stdout.strip()
        if not plain_out:
            return _make_llm_response(
                content="cursor-agent CLI returned empty response content.",
                finish_reason="error",
            )
        return _make_llm_response(content=plain_out, finish_reason="stop")
