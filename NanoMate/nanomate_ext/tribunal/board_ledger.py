"""Append-only board.jsonl ledger, pricing tracker, and async SSE broadcast."""

from __future__ import annotations

import asyncio
import json
import os
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from nanomate_ext.tribunal.schemas import (
    BoardEvent,
    TribunalCaseRecord,
    TribunalStage,
    utc_now_iso,
)

DEFAULT_TRIBUNALS_DIR = Path("~/.nanobot/workspace/tribunals").expanduser()

# USD pricing per 1M tokens: (input_per_1m, output_per_1m)
MODEL_PRICING_PER_1M: tuple[tuple[str, tuple[float, float]], ...] = (
    ("claude-opus", (15.0, 75.0)),
    ("claude-sonnet", (3.0, 15.0)),
    ("claude-haiku", (0.8, 4.0)),
    ("gpt-4.1-mini", (0.4, 1.6)),
    ("gpt-4.1", (2.0, 8.0)),
    ("gpt-4o-mini", (0.15, 0.6)),
    ("gpt-4o", (2.5, 10.0)),
    ("o3-mini", (1.1, 4.4)),
    ("o4-mini", (1.1, 4.4)),
    ("o3", (10.0, 40.0)),
    ("gemini-2.5-pro", (1.25, 10.0)),
    ("gemini-2.5-flash", (0.15, 0.6)),
    ("gemini-2.0-flash", (0.1, 0.4)),
    ("deepseek-reasoner", (0.55, 2.19)),
    ("deepseek-r1", (0.55, 2.19)),
    ("deepseek-chat", (0.27, 1.1)),
    ("deepseek-v3", (0.27, 1.1)),
    ("qwen-max", (1.6, 6.4)),
    ("qwen-plus", (0.4, 1.2)),
    ("glm-4", (1.4, 1.4)),
    ("kimi-k2", (0.6, 2.5)),
    ("grok-3", (3.0, 15.0)),
    ("mistral-large", (2.0, 6.0)),
)
_DEFAULT_PRICING_PER_1M: tuple[float, float] = (1.0, 3.0)


def lookup_model_pricing(model: str) -> tuple[float, float]:
    """Return (input_usd_per_1m, output_usd_per_1m) for a model name."""
    lowered = (model or "").lower()
    for pattern, rates in MODEL_PRICING_PER_1M:
        if pattern in lowered:
            return rates
    return _DEFAULT_PRICING_PER_1M


def estimate_cost_usd(
    model: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    reasoning_tokens: int = 0,
    total_tokens: int = 0,
) -> float:
    """Estimate USD cost from token counts using model pricing table."""
    in_rate, out_rate = lookup_model_pricing(model)
    if prompt_tokens == 0 and completion_tokens == 0 and total_tokens > 0:
        # Assume 70% prompt / 30% completion split when only total_tokens is reported
        prompt_tokens = int(total_tokens * 0.7)
        completion_tokens = max(0, total_tokens - prompt_tokens)
    out_effective = completion_tokens + reasoning_tokens
    cost = (prompt_tokens * in_rate + out_effective * out_rate) / 1_000_000.0
    return round(cost, 6)


def resolve_tribunals_base_dir(base_dir: Optional[Path | str] = None) -> Path:
    """Resolve root storage directory for tribunal cases."""
    if base_dir is not None:
        return Path(base_dir).expanduser().resolve()
    env_dir = os.environ.get("NANOMATE_TRIBUNAL_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return Path("~/.nanobot/workspace/tribunals").expanduser()


def list_case_ids(base_dir: Optional[Path | str] = None) -> list[str]:
    """List persisted case IDs ordered by latest modification time descending."""
    root = resolve_tribunals_base_dir(base_dir)
    if not root.exists():
        return []
    dirs = [
        p
        for p in root.iterdir()
        if p.is_dir() and ((p / "board.jsonl").exists() or (p / "case.json").exists())
    ]
    dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [p.name for p in dirs]


class BoardLedger:
    """Append-only board.jsonl ledger + cost accountant + SSE queue broadcaster."""

    def __init__(
        self,
        case_id: str,
        base_dir: Optional[Path | str] = None,
    ) -> None:
        self.case_id = case_id
        self.base_dir = resolve_tribunals_base_dir(base_dir)
        self.case_dir = self.base_dir / case_id
        self.board_path = self.case_dir / "board.jsonl"
        self.case_path = self.case_dir / "case.json"

        self._lock = threading.RLock()
        self._subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[BoardEvent]]] = []
        self._last_seq = 0
        self._total_cost_usd = 0.0
        self._total_tokens = 0
        self._seat_ledger: dict[str, dict[str, Any]] = {}

        self._recover_existing_state()

    def _recover_existing_state(self) -> None:
        if not self.board_path.exists():
            return
        with self._lock:
            for line in self.board_path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    raw = json.loads(stripped)
                    seq = int(raw.get("seq", 0))
                    if seq > self._last_seq:
                        self._last_seq = seq
                except Exception:
                    continue

    @property
    def last_seq(self) -> int:
        """Latest monotonic sequence number written to board.jsonl."""
        return self._last_seq

    def append_event(
        self,
        stage: TribunalStage | str,
        event_type: str = "",
        round_num: Optional[int] = None,
        seat_id: Optional[str] = None,
        anon_id: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        cost_usd: float = 0.0,
        tokens_used: int = 0,
        payload: Optional[dict[str, Any]] = None,
        **extra_fields: Any,
    ) -> BoardEvent:
        """Atomically assign monotonic seq/ts, persist to board.jsonl, and broadcast."""
        stage_enum = stage if isinstance(stage, TribunalStage) else TribunalStage(stage)
        with self._lock:
            self._last_seq += 1
            seq = self._last_seq
            event = BoardEvent(
                seq=seq,
                ts=utc_now_iso(),
                case_id=self.case_id,
                stage=stage_enum,
                event_type=event_type or stage_enum.value,
                round=round_num,
                seat_id=seat_id,
                anon_id=anon_id,
                provider=provider,
                model=model,
                cost_usd=round(float(cost_usd), 6),
                tokens_used=int(tokens_used),
                payload=dict(payload or {}),
                **extra_fields,
            )
            self.case_dir.mkdir(parents=True, exist_ok=True)
            line = event.model_dump_json()
            with open(self.board_path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
                fh.flush()
            subscribers = list(self._subscribers)

        self._broadcast(event, subscribers)
        return event

    def _broadcast(
        self,
        event: BoardEvent,
        subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[BoardEvent]]],
    ) -> None:
        for loop, queue in subscribers:
            try:
                running_loop = asyncio.get_running_loop()
            except RuntimeError:
                running_loop = None

            if running_loop is loop:
                self._put_nowait_safe(queue, event)
            elif not loop.is_closed():
                loop.call_soon_threadsafe(self._put_nowait_safe, queue, event)

    @staticmethod
    def _put_nowait_safe(queue: asyncio.Queue[BoardEvent], event: BoardEvent) -> None:
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            pass

    def read_events(self, since_seq: int = 0) -> list[BoardEvent]:
        """Read persisted board.jsonl events strictly after since_seq."""
        if not self.board_path.exists():
            return []
        events: list[BoardEvent] = []
        with self._lock:
            content = self.board_path.read_text(encoding="utf-8")
        for line in content.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            try:
                event = BoardEvent.model_validate_json(stripped)
            except Exception:
                continue
            if event.seq > since_seq:
                events.append(event)
        return events

    def subscribe(self, maxsize: int = 0) -> asyncio.Queue[BoardEvent]:
        """Register an async subscriber queue for live SSE event delivery."""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[BoardEvent] = asyncio.Queue(maxsize=maxsize)
        with self._lock:
            self._subscribers.append((loop, queue))
        return queue

    def unsubscribe(self, queue: asyncio.Queue[BoardEvent]) -> None:
        """Unregister an async subscriber queue."""
        with self._lock:
            self._subscribers = [
                (lp, q) for (lp, q) in self._subscribers if q is not queue
            ]

    @asynccontextmanager
    async def subscription(self, maxsize: int = 0) -> AsyncIterator[asyncio.Queue[BoardEvent]]:
        """Async context manager yielding a live subscriber queue and cleaning up."""
        queue = self.subscribe(maxsize=maxsize)
        try:
            yield queue
        finally:
            self.unsubscribe(queue)

    def record_usage(
        self,
        seat_id: str,
        model: str,
        usage: Optional[dict[str, int]] = None,
        latency_ms: float = 0.0,
        cost_usd: Optional[float] = None,
    ) -> dict[str, Any]:
        """Accumulate token and USD spend for a seat call."""
        usage_map = usage or {}
        prompt_tokens = int(usage_map.get("prompt_tokens", 0) or 0)
        completion_tokens = int(usage_map.get("completion_tokens", 0) or 0)
        reasoning_tokens = int(usage_map.get("reasoning_tokens", 0) or 0)
        total_tokens = int(
            usage_map.get("total_tokens", 0)
            or (prompt_tokens + completion_tokens + reasoning_tokens)
        )
        computed_cost = (
            float(cost_usd)
            if cost_usd is not None
            else estimate_cost_usd(
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                reasoning_tokens=reasoning_tokens,
                total_tokens=total_tokens,
            )
        )

        with self._lock:
            self._total_cost_usd = round(self._total_cost_usd + computed_cost, 6)
            self._total_tokens += total_tokens
            seat_entry = self._seat_ledger.setdefault(
                seat_id,
                {
                    "seat_id": seat_id,
                    "model": model,
                    "calls": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "tokens_used": 0,
                    "cost_usd": 0.0,
                    "latency_ms": 0.0,
                },
            )
            seat_entry["model"] = model
            seat_entry["calls"] += 1
            seat_entry["prompt_tokens"] += prompt_tokens
            seat_entry["completion_tokens"] += completion_tokens
            seat_entry["tokens_used"] += total_tokens
            seat_entry["cost_usd"] = round(seat_entry["cost_usd"] + computed_cost, 6)
            seat_entry["latency_ms"] = round(seat_entry["latency_ms"] + float(latency_ms), 2)

        return {
            "seat_id": seat_id,
            "model": model,
            "tokens_used": total_tokens,
            "cost_usd": computed_cost,
            "latency_ms": round(float(latency_ms), 2),
        }

    def restore_usage_from_record(self, record: TribunalCaseRecord) -> None:
        """Seed cumulative cost, tokens, and per-seat billing from a persisted TribunalCaseRecord."""
        with self._lock:
            snap_cost = record.snapshot.total_cost_usd if record.snapshot else 0.0
            snap_tokens = record.snapshot.total_tokens if record.snapshot else 0
            verdict_cost = record.verdict.total_cost_usd if record.verdict else 0.0
            verdict_tokens = record.verdict.total_tokens if record.verdict else 0
            roster_cost = sum(float(s.cost_usd or 0.0) for s in record.roster)
            roster_tokens = sum(int(s.tokens_used or 0) for s in record.roster)

            self._total_cost_usd = round(max(snap_cost, verdict_cost, roster_cost), 6)
            self._total_tokens = max(snap_tokens, verdict_tokens, roster_tokens)
            self._seat_ledger = {}
            for s in record.roster:
                if s.tokens_used > 0 or s.cost_usd > 0 or s.latency_ms > 0:
                    self._seat_ledger[s.seat_id] = {
                        "seat_id": s.seat_id,
                        "model": s.model,
                        "calls": 1,
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "tokens_used": int(s.tokens_used),
                        "cost_usd": round(float(s.cost_usd), 6),
                        "latency_ms": round(float(s.latency_ms), 2),
                    }

    def get_cost_summary(self) -> dict[str, Any]:
        """Return total cost, total tokens, and per-seat billing breakdown."""
        with self._lock:
            return {
                "case_id": self.case_id,
                "total_cost_usd": round(self._total_cost_usd, 6),
                "total_tokens": self._total_tokens,
                "seats": [dict(v) for v in self._seat_ledger.values()],
            }

    def save_case(self, record: TribunalCaseRecord) -> Path:
        """Persist full TribunalCaseRecord snapshot alongside board.jsonl."""
        with self._lock:
            self.case_dir.mkdir(parents=True, exist_ok=True)
            updated = record.model_copy(update={"updated_at": utc_now_iso()})
            self.case_path.write_text(
                updated.model_dump_json(indent=2),
                encoding="utf-8",
            )
            return self.case_path

    def load_case(self) -> Optional[TribunalCaseRecord]:
        """Load persisted TribunalCaseRecord snapshot if available."""
        if not self.case_path.exists():
            return None
        with self._lock:
            raw = self.case_path.read_text(encoding="utf-8")
        return TribunalCaseRecord.model_validate_json(raw)
