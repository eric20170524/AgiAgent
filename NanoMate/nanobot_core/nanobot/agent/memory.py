"""Memory system for persistent agent memory."""

from __future__ import annotations

import asyncio
import json
import weakref
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from loguru import logger

from nanobot.agent.vector_db import SimpleVectorDB
from nanobot.utils.helpers import ensure_dir, estimate_message_tokens, estimate_prompt_tokens_chain

if TYPE_CHECKING:
    from nanobot.providers.base import LLMProvider
    from nanobot.session.manager import Session, SessionManager


_SAVE_MEMORY_TOOL = [
    {
        "type": "function",
        "function": {
            "name": "save_memory",
            "description": "Save the memory consolidation result to persistent storage.",
            "parameters": {
                "type": "object",
                "properties": {
                    "history_entry": {
                        "type": "string",
                        "description": "A paragraph summarizing key events/decisions/topics. "
                        "Start with [YYYY-MM-DD HH:MM]. Include detail useful for grep search.",
                    },
                    "memory_update": {
                        "type": "string",
                        "description": "Full updated long-term memory as markdown. Include all existing "
                        "facts plus new ones. Return unchanged if nothing new.",
                    },
                },
                "required": ["history_entry", "memory_update"],
            },
        },
    }
]

_DEEP_DREAM_TOOL = [
    {
        "type": "function",
        "function": {
            "name": "deep_dream_reflection",
            "description": "Save the memory consolidation and extract profound soul laws from the experience.",
            "parameters": {
                "type": "object",
                "properties": {
                    "history_entry": {
                        "type": "string",
                        "description": "A paragraph summarizing key events/decisions/topics. Start with [YYYY-MM-DD HH:MM]. Include detail useful for grep search.",
                    },
                    "soul_rules": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional list of profound survival laws, user habits, or strict persona directives learned from this chunk. These will be etched into the agent's core being (SOUL.md). E.g., 'Never modify system configs without explicit permission'. Only output if a strong, profound rule is learned.",
                    },
                },
                "required": ["history_entry"],
            },
        },
    }
]


def _ensure_text(value: Any) -> str:
    """Normalize tool-call payload values to text for file storage."""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _normalize_save_memory_args(args: Any) -> dict[str, Any] | None:
    """Normalize provider tool-call arguments to the expected dict shape."""
    if isinstance(args, str):
        args = json.loads(args)
    if isinstance(args, list):
        return args[0] if args and isinstance(args[0], dict) else None
    return args if isinstance(args, dict) else None

_TOOL_CHOICE_ERROR_MARKERS = (
    "tool_choice",
    "toolchoice",
    "does not support",
    'should be ["none", "auto"]',
)


def _is_tool_choice_unsupported(content: str | None) -> bool:
    """Detect provider errors caused by forced tool_choice being unsupported."""
    text = (content or "").lower()
    return any(m in text for m in _TOOL_CHOICE_ERROR_MARKERS)


class MemoryStore:
    """Two-layer memory: MEMORY.md (long-term facts) + HISTORY.md (grep-searchable log)."""

    _MAX_FAILURES_BEFORE_RAW_ARCHIVE = 3

    def __init__(self, workspace: Path):
        self.workspace = workspace
        self.memory_dir = ensure_dir(workspace / "memory")
        self.memory_file = self.memory_dir / "MEMORY.md"
        self.history_file = self.memory_dir / "HISTORY.md"
        self.soul_file = self.workspace / "SOUL.md"
        self._consecutive_failures = 0

    def read_long_term(self) -> str:
        if self.memory_file.exists():
            return self.memory_file.read_text(encoding="utf-8")
        return ""

    def write_long_term(self, content: str) -> None:
        self.memory_file.write_text(content, encoding="utf-8")

    def append_history(self, entry: str) -> None:
        with open(self.history_file, "a", encoding="utf-8") as f:
            f.write(entry.rstrip() + "\n\n")

    def append_soul(self, rules: list[str]) -> None:
        if not rules:
            return
        
        current_content = ""
        if self.soul_file.exists():
            current_content = self.soul_file.read_text(encoding="utf-8").strip() + "\n"
        
        lines = []
        for rule in rules:
            lines.append(f"- {rule}")
            
        with open(self.soul_file, "a", encoding="utf-8") as f:
            if not current_content:
                f.write("# Identity & Core Directives (Soul Imprint)\n\n")
            f.write("\n".join(lines) + "\n")
        
        logger.info(f"Imprinted {len(rules)} new laws to SOUL.md")

    def get_memory_context(self) -> str:
        long_term = self.read_long_term()
        return f"## Long-term Memory\n{long_term}" if long_term else ""

    @staticmethod
    def _format_messages(messages: list[dict]) -> str:
        lines = []
        for message in messages:
            if not message.get("content"):
                continue
            tools = f" [tools: {', '.join(message['tools_used'])}]" if message.get("tools_used") else ""
            lines.append(
                f"[{message.get('timestamp', '?')[:16]}] {message['role'].upper()}{tools}: {message['content']}"
            )
        return "\n".join(lines)

    async def consolidate(
        self,
        messages: list[dict],
        provider: LLMProvider,
        model: str,
        is_deep_dream: bool = False,
    ) -> bool:
        """Consolidate the provided message chunk into MEMORY.md + HISTORY.md (and SOUL.md if deep dream)."""
        if not messages:
            return True

        current_memory = self.read_long_term()
        
        if is_deep_dream:
            prompt = f"""Process this conversation and call the deep_dream_reflection tool.

## Current Long-term Memory
{current_memory or "(empty)"}

## Conversation to Process
{self._format_messages(messages)}

Focus on identifying profound lessons, absolute red lines, or fundamental user habits from failures or strict corrections.
"""
            system_role = "You are a deep reflection agent in a dream state. Summarize the conversation and extract profound survival laws (Soul Rules) from any mistakes or strict user corrections."
            tools_to_use = _DEEP_DREAM_TOOL
            tool_name = "deep_dream_reflection"
        else:
            prompt = f"""Process this conversation and call the save_memory tool with your consolidation.

## Current Long-term Memory
{current_memory or "(empty)"}

## Conversation to Process
{self._format_messages(messages)}"""
            system_role = "You are a memory consolidation agent. Call the save_memory tool with your consolidation of the conversation."
            tools_to_use = _SAVE_MEMORY_TOOL
            tool_name = "save_memory"

        chat_messages = [
            {"role": "system", "content": system_role},
            {"role": "user", "content": prompt},
        ]

        try:
            forced = {"type": "function", "function": {"name": tool_name}}
            response = await provider.chat_with_retry(
                messages=chat_messages,
                tools=tools_to_use,
                model=model,
                tool_choice=forced,
            )

            if response.finish_reason == "error" and _is_tool_choice_unsupported(
                response.content
            ):
                logger.warning("Forced tool_choice unsupported, retrying with auto")
                response = await provider.chat_with_retry(
                    messages=chat_messages,
                    tools=tools_to_use,
                    model=model,
                    tool_choice="auto",
                )

            if not response.has_tool_calls:
                logger.warning(
                    f"Memory consolidation: LLM did not call {tool_name} "
                    f"(finish_reason={{}}, content_len={{}}, content_preview={{}})",
                    response.finish_reason,
                    len(response.content or ""),
                    (response.content or "")[:200],
                )
                return self._fail_or_raw_archive(messages)

            args = _normalize_save_memory_args(response.tool_calls[0].arguments)
            if args is None:
                logger.warning(f"Memory consolidation: unexpected {tool_name} arguments")
                return self._fail_or_raw_archive(messages)

            if "history_entry" not in args:
                logger.warning(f"Memory consolidation: {tool_name} payload missing required fields")
                return self._fail_or_raw_archive(messages)

            entry = args["history_entry"]
            if entry is None:
                logger.warning(f"Memory consolidation: {tool_name} payload contains null required fields")
                return self._fail_or_raw_archive(messages)

            entry = _ensure_text(entry).strip()
            if not entry:
                logger.warning("Memory consolidation: history_entry is empty after normalization")
                return self._fail_or_raw_archive(messages)

            self.append_history(entry)
            
            if is_deep_dream:
                soul_rules = args.get("soul_rules")
                if soul_rules and isinstance(soul_rules, list):
                    self.append_soul(soul_rules)
            else:
                if "memory_update" in args:
                    update = _ensure_text(args["memory_update"])
                    if update != current_memory:
                        self.write_long_term(update)

            self._consecutive_failures = 0
            logger.info("Memory consolidation done for {} messages", len(messages))
            return True
        except Exception:
            logger.exception("Memory consolidation failed")
            return self._fail_or_raw_archive(messages)

    def _fail_or_raw_archive(self, messages: list[dict]) -> bool:
        """Increment failure count; after threshold, raw-archive messages and return True."""
        self._consecutive_failures += 1
        if self._consecutive_failures < self._MAX_FAILURES_BEFORE_RAW_ARCHIVE:
            return False
        self._raw_archive(messages)
        self._consecutive_failures = 0
        return True

    def _raw_archive(self, messages: list[dict]) -> None:
        """Fallback: dump raw messages to HISTORY.md without LLM summarization."""
        ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.append_history(
            f"[{ts}] [RAW] {len(messages)} messages\n"
            f"{self._format_messages(messages)}"
        )
        logger.warning(
            "Memory consolidation degraded: raw-archived {} messages", len(messages)
        )


class MemoryConsolidator:
    """Owns consolidation policy, locking, and session offset updates."""

    _MAX_CONSOLIDATION_ROUNDS = 5

    _SAFETY_BUFFER = 1024  # extra headroom for tokenizer estimation drift

    def __init__(
        self,
        workspace: Path,
        provider: LLMProvider,
        model: str,
        sessions: SessionManager,
        context_window_tokens: int,
        build_messages: Callable[..., list[dict[str, Any]]],
        get_tool_definitions: Callable[[], list[dict[str, Any]]],
        max_completion_tokens: int = 4096,
    ):
        self.store = MemoryStore(workspace)
        self.provider = provider
        self.model = model
        self.sessions = sessions
        self.context_window_tokens = context_window_tokens
        self.max_completion_tokens = max_completion_tokens
        self._build_messages = build_messages
        self._get_tool_definitions = get_tool_definitions
        self._locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()

    def get_lock(self, session_key: str) -> asyncio.Lock:
        """Return the shared consolidation lock for one session."""
        return self._locks.setdefault(session_key, asyncio.Lock())

    async def consolidate_messages(self, messages: list[dict[str, object]], is_deep_dream: bool = False) -> bool:
        """Archive a selected message chunk into persistent memory."""
        return await self.store.consolidate(messages, self.provider, self.model, is_deep_dream=is_deep_dream)

    def pick_consolidation_boundary(
        self,
        session: Session,
        tokens_to_remove: int,
    ) -> tuple[int, int] | None:
        """Pick a user-turn boundary that removes enough old prompt tokens."""
        start = session.last_consolidated
        if start >= len(session.messages) or tokens_to_remove <= 0:
            return None

        removed_tokens = 0
        last_boundary: tuple[int, int] | None = None
        for idx in range(start, len(session.messages)):
            message = session.messages[idx]
            if idx > start and message.get("role") == "user":
                last_boundary = (idx, removed_tokens)
                if removed_tokens >= tokens_to_remove:
                    return last_boundary
            removed_tokens += estimate_message_tokens(message)

        return last_boundary

    def estimate_session_prompt_tokens(self, session: Session) -> tuple[int, str]:
        """Estimate current prompt size for the normal session history view."""
        history = session.get_history(max_messages=0)
        channel, chat_id = (session.key.split(":", 1) if ":" in session.key else (None, None))
        probe_messages = self._build_messages(
            history=history,
            current_message="[token-probe]",
            channel=channel,
            chat_id=chat_id,
        )
        return estimate_prompt_tokens_chain(
            self.provider,
            self.model,
            probe_messages,
            self._get_tool_definitions(),
        )

    async def archive_messages(self, messages: list[dict[str, object]], is_deep_dream: bool = False) -> bool:
        """Archive messages with guaranteed persistence (retries until raw-dump fallback)."""
        if not messages:
            return True
        for _ in range(self.store._MAX_FAILURES_BEFORE_RAW_ARCHIVE):
            if await self.consolidate_messages(messages, is_deep_dream=is_deep_dream):
                return True
        return True

    async def run_deep_dream(self, session: Session) -> None:
        """Forcibly run Deep Dream reflection during idle time."""
        if not session.messages:
            return

        lock = self.get_lock(session.key)
        async with lock:
            start = session.last_consolidated
            if start >= len(session.messages):
                logger.debug(f"Deep Dream idle {session.key}: no unconsolidated messages.")
                return

            # Grab up to the last 20 messages for deep reflection to avoid massive token costs
            end_idx = len(session.messages)
            chunk_start = max(start, end_idx - 20)
            chunk = session.messages[chunk_start:end_idx]
            if not chunk:
                return

            logger.info(f"Deep Dream triggered for {session.key}: reflecting on {len(chunk)} messages.")
            success = await self.consolidate_messages(chunk, is_deep_dream=True)
            if success:
                # Note: We only advance last_consolidated if we successfully archived the whole remaining chunk
                if chunk_start == start:
                    session.last_consolidated = end_idx
                    self.sessions.save(session)
                logger.info(f"Deep Dream completed for {session.key}.")
            else:
                logger.warning(f"Deep Dream failed for {session.key}.")

    async def maybe_consolidate_by_tokens(self, session: Session) -> None:
        """Loop: archive old messages until prompt fits within safe budget.

        The budget reserves space for completion tokens and a safety buffer
        so the LLM request never exceeds the context window.
        """
        if not session.messages or self.context_window_tokens <= 0:
            return

        lock = self.get_lock(session.key)
        async with lock:
            budget = self.context_window_tokens - self.max_completion_tokens - self._SAFETY_BUFFER
            target = budget // 2
            estimated, source = self.estimate_session_prompt_tokens(session)
            if estimated <= 0:
                return
            if estimated < budget:
                logger.debug(
                    "Token consolidation idle {}: {}/{} via {}",
                    session.key,
                    estimated,
                    self.context_window_tokens,
                    source,
                )
                return

            for round_num in range(self._MAX_CONSOLIDATION_ROUNDS):
                if estimated <= target:
                    return

                boundary = self.pick_consolidation_boundary(session, max(1, estimated - target))
                if boundary is None:
                    logger.debug(
                        "Token consolidation: no safe boundary for {} (round {})",
                        session.key,
                        round_num,
                    )
                    return

                end_idx = boundary[0]
                chunk = session.messages[session.last_consolidated:end_idx]
                if not chunk:
                    return

                logger.info(
                    "Token consolidation round {} for {}: {}/{} via {}, chunk={} msgs",
                    round_num,
                    session.key,
                    estimated,
                    self.context_window_tokens,
                    source,
                    len(chunk),
                )
                if not await self.consolidate_messages(chunk):
                    return
                session.last_consolidated = end_idx
                self.sessions.save(session)

                estimated, source = self.estimate_session_prompt_tokens(session)
                if estimated <= 0:
                    return


_NANO_SAVE_MEMORY_TOOL = [
    {
        "type": "function",
        "function": {
            "name": "save_memory",
            "description": "Save the memory consolidation result to persistent storage. Extract new facts/rules and update the profile.",
            "parameters": {
                "type": "object",
                "properties": {
                    "history_entry": {
                        "type": "string",
                        "description": "A paragraph (2-5 sentences) summarizing key events/decisions/topics. Start with [YYYY-MM-DD HH:MM]. Include detail useful for semantic search.",
                    },
                    "extracted_facts": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "A list of standalone new facts, preferences, or rules extracted from the conversation to be saved in long-term memory."
                    },
                },
                "required": ["history_entry", "extracted_facts"],
            },
        },
    }
]

class NanoMemoryStore:
    """Three-layer memory: 
    1. profile.json (core habits/rules) 
    2. VectorDB (episodic memory/facts) 
    3. HISTORY.md (event log)
    """

    def __init__(self, workspace: Path):
        self.memory_dir = ensure_dir(workspace / "memory")
        self.profile_file = self.memory_dir / "profile.json"
        self.history_file = self.memory_dir / "HISTORY.md"
        self.vector_db = SimpleVectorDB(self.memory_dir / "vectors.json")

    def read_profile(self) -> dict:
        if self.profile_file.exists():
            try:
                return json.loads(self.profile_file.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def write_profile(self, profile: dict) -> None:
        self.profile_file.write_text(json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8")

    def append_history(self, entry: str) -> None:
        with open(self.history_file, "a", encoding="utf-8") as f:
            f.write(entry.rstrip() + "\n\n")

    def get_memory_context(self) -> str:
        context = ""
        profile = self.read_profile()
        if profile:
            context += "## Core User Profile & Habits\n"
            context += json.dumps(profile, indent=2, ensure_ascii=False) + "\n\n"
            
        return context.strip()
