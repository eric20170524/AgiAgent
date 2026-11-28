"""Backend service layer managing Adversarial Tribunal lifecycle, SSE, and HITL bridge."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.utils.logger import service_logger
from nanomate_ext import ensure_nanobot_on_path
from nanomate_ext.tribunal.board_ledger import (
    BoardLedger,
    list_case_ids,
    resolve_tribunals_base_dir,
)
from nanomate_ext.tribunal.coordinator import TribunalCoordinator
from nanomate_ext.tribunal.integration import (
    dispatch_verdict_to_channels,
    format_verdict_summary_card,
)
from nanomate_ext.tribunal.presets import (
    PrecedentStore,
    get_preset,
    list_preset_groups,
    list_presets,
)
from nanomate_ext.tribunal.roster_router import (
    DEFAULT_PROVIDER_MODELS,
    detect_model_family,
    discover_configured_providers,
)
from nanomate_ext.tribunal.schemas import (
    BoardEvent,
    SeatAssignment,
    SeatState,
    Severity,
    TribunalCaseRecord,
    TribunalConfig,
    TribunalStage,
    TribunalStateSnapshot,
    VerdictOutcome,
    VerdictReport,
    compute_scaled_budgets,
    utc_now_iso,
)

ensure_nanobot_on_path()

AgentExecutor = Callable[[str, str, TribunalCaseRecord], Awaitable[dict[str, Any]]]


def _load_nanobot_config_safe() -> Any:
    try:
        from nanobot.config.loader import load_config

        return load_config()
    except Exception:
        return None


class TribunalService:
    """Orchestrates Tribunal cases, background asyncio tasks, SSE streams, and HITL."""

    def __init__(
        self,
        base_dir: Optional[Path | str] = None,
        *,
        provider_factory: Optional[Callable[[str, str], Any]] = None,
        providers: Optional[dict[str, Any]] = None,
        default_provider: Optional[Any] = None,
        nanobot_config: Any = None,
        bus: Any = None,
        channel_manager: Any = None,
        agent_executor: Optional[AgentExecutor] = None,
        heartbeat_sec: float = 15.0,
    ) -> None:
        self.base_dir = resolve_tribunals_base_dir(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._provider_factory = provider_factory
        self._providers = dict(providers or {})
        self._default_provider = default_provider
        self._nanobot_config = nanobot_config
        self._bus = bus
        self._channel_manager = channel_manager
        self._agent_executor = agent_executor
        self._heartbeat_sec = float(heartbeat_sec)

        self._coordinators: dict[str, TribunalCoordinator] = {}
        self._ledgers: dict[str, BoardLedger] = {}
        self._tasks: dict[str, asyncio.Task[Any]] = {}
        self._ended_cases: set[str] = set()
        self._precedent_store = PrecedentStore(base_dir=self.base_dir)

    def _get_config(self) -> Any:
        if self._nanobot_config is not None:
            return self._nanobot_config
        return _load_nanobot_config_safe()

    def _get_ledger(self, case_id: str) -> BoardLedger:
        if case_id in self._coordinators:
            return self._coordinators[case_id].ledger
        if case_id not in self._ledgers:
            self._ledgers[case_id] = BoardLedger(case_id=case_id, base_dir=self.base_dir)
        return self._ledgers[case_id]

    def _load_record(self, case_id: str) -> Optional[TribunalCaseRecord]:
        if case_id in self._coordinators:
            return self._coordinators[case_id].record
        case_dir = self.base_dir / case_id
        if not case_dir.exists():
            return None
        ledger = self._get_ledger(case_id)
        return ledger.load_case()

    def _require_record(self, case_id: str) -> TribunalCaseRecord:
        record = self._load_record(case_id)
        if record is None:
            raise KeyError(f"Tribunal case not found: {case_id}")
        return record

    def _is_task_running(self, case_id: str) -> bool:
        task = self._tasks.get(case_id)
        return task is not None and not task.done()

    def _is_case_finished(self, case_id: str) -> bool:
        if self._is_task_running(case_id):
            return False
        if case_id in self._ended_cases:
            return True
        record = self._load_record(case_id)
        if record is None:
            return True
        if record.stage == TribunalStage.PAUSED:
            return False
        return record.verdict is not None and record.stage == TribunalStage.FINAL_VERDICT

    def _serialize_case(self, record: TribunalCaseRecord) -> dict[str, Any]:
        identity_revealed = (
            record.stage == TribunalStage.FINAL_VERDICT and record.verdict is not None
        )
        data = record.model_dump()
        if not identity_revealed:
            data["anonymization_map"] = {}
            for prop in data.get("proposals", []):
                anon_id = prop.get("anon_id") or prop.get("proposal_id") or ""
                prop["seat_id"] = anon_id
        events = [e.model_dump() for e in self._get_ledger(record.case_id).read_events(since_seq=0)]
        data["identity_revealed"] = identity_revealed
        data["running"] = self._is_task_running(record.case_id)
        data["hitl_required"] = bool(record.verdict and record.verdict.hitl_required)
        data["project_path"] = record.config.project_path or record.config.workspace_path
        data["events"] = events
        return data

    @staticmethod
    def _compact_summary_text(raw: Optional[str], max_chars: int = 180) -> Optional[str]:
        if not raw:
            return None
        cleaned = re.sub(r"\s+", " ", str(raw)).strip()
        if not cleaned:
            return None
        if len(cleaned) <= max_chars:
            return cleaned
        return cleaned[: max_chars - 1].rstrip() + "…"

    def _resolve_case_timestamps(
        self,
        case_id: str,
        record: TribunalCaseRecord,
    ) -> tuple[str, str]:
        """Resolve ISO8601 created_at/updated_at with fallback to board.jsonl events & file mtime."""
        case_dir = self.base_dir / case_id
        case_path = case_dir / "case.json"
        board_path = case_dir / "board.jsonl"

        raw_created: Optional[str] = None
        raw_updated: Optional[str] = None
        if case_path.exists():
            try:
                raw_json = json.loads(case_path.read_text(encoding="utf-8"))
                if isinstance(raw_json, dict):
                    raw_created = (raw_json.get("created_at") or "").strip() or None
                    raw_updated = (raw_json.get("updated_at") or "").strip() or None
            except Exception:
                pass
        else:
            raw_created = (record.created_at or "").strip() or None
            raw_updated = (record.updated_at or "").strip() or None

        first_ev_ts: Optional[str] = None
        last_ev_ts: Optional[str] = None
        if (not raw_created or not raw_updated) and board_path.exists():
            try:
                for line in board_path.read_text(encoding="utf-8").splitlines():
                    stripped = line.strip()
                    if not stripped:
                        continue
                    ev = json.loads(stripped)
                    ts = (ev.get("ts") or "").strip()
                    if ts:
                        if first_ev_ts is None:
                            first_ev_ts = ts
                        last_ev_ts = ts
            except Exception:
                pass

        mtime_iso: Optional[str] = None
        if not raw_created or not raw_updated:
            ref_path = case_path if case_path.exists() else (board_path if board_path.exists() else None)
            if ref_path is not None:
                try:
                    mtime_iso = datetime.fromtimestamp(
                        ref_path.stat().st_mtime, tz=timezone.utc
                    ).strftime("%Y-%m-%dT%H:%M:%SZ")
                except Exception:
                    mtime_iso = None

        created_at = raw_created or first_ev_ts or mtime_iso or record.created_at
        updated_at = raw_updated or last_ev_ts or mtime_iso or record.updated_at or created_at
        return created_at, updated_at

    def _serialize_summary(self, record: TribunalCaseRecord, running: bool) -> dict[str, Any]:
        snap = record.snapshot
        verdict = record.verdict
        paused = bool(snap.paused) if snap else (record.stage == TribunalStage.PAUSED)
        if running:
            status = "paused" if paused else "running"
        elif paused:
            status = "paused"
        elif verdict is not None or record.stage == TribunalStage.FINAL_VERDICT:
            status = "completed"
        elif record.stage == TribunalStage.ESCALATED:
            status = "escalated"
        else:
            status = "idle"

        verdict_summary = None
        if verdict is not None:
            verdict_summary = (
                self._compact_summary_text(verdict.winning_proposal_summary, max_chars=180)
                or self._compact_summary_text(verdict.recommended_plan, max_chars=180)
                or self._compact_summary_text(verdict.stop_reason, max_chars=180)
            )
        elif snap is not None and snap.stop_reason:
            verdict_summary = self._compact_summary_text(snap.stop_reason, max_chars=180)

        created_at, updated_at = self._resolve_case_timestamps(record.case_id, record)
        stop_reason = (
            verdict.stop_reason
            if verdict is not None
            else (snap.stop_reason if snap is not None else None)
        )
        total_cost_usd = (
            snap.total_cost_usd
            if snap is not None
            else (verdict.total_cost_usd if verdict is not None else 0.0)
        )
        total_tokens = (
            snap.total_tokens
            if snap is not None
            else (verdict.total_tokens if verdict is not None else 0)
        )
        open_blockers_count = (
            snap.open_blockers_count
            if snap is not None
            else sum(
                1
                for iss in record.issues
                if iss.severity == Severity.BLOCKER and iss.status.value == "OPEN"
            )
        )
        return {
            "case_id": record.case_id,
            "topic": record.topic,
            "preset": record.preset,
            "stage": record.stage.value,
            "status": status,
            "outcome": verdict.outcome.value if verdict else None,
            "verdict_summary": verdict_summary,
            "recommended_winner": verdict.winning_proposal_id if verdict else None,
            "stop_reason": stop_reason,
            "current_round": snap.current_round if snap else (verdict.total_rounds if verdict else 0),
            "max_rounds": record.config.max_rounds,
            "total_cost_usd": total_cost_usd,
            "max_cost_usd": record.config.max_cost_usd,
            "total_tokens": total_tokens,
            "approval_ratio": snap.approval_ratio if snap else 0.0,
            "open_blockers_count": open_blockers_count,
            "paused": paused,
            "hitl_required": bool(verdict.hitl_required) if verdict else False,
            "hitl_decision": record.hitl_decision,
            "running": running,
            "project_path": record.config.project_path or record.config.workspace_path,
            "created_at": created_at,
            "updated_at": updated_at,
        }

    def list_presets(self) -> list[dict[str, Any]]:
        """Return available Tribunal presets."""
        return list_presets()

    def list_preset_groups(self) -> list[dict[str, Any]]:
        """Return ordered Tribunal preset groups."""
        return list_preset_groups()

    def list_providers(self) -> dict[str, Any]:
        """Return configured NanoMate providers plus default model suggestions."""
        cfg = self._get_config()
        providers = discover_configured_providers(config=cfg)
        return {
            "providers": providers,
            "default_models": dict(DEFAULT_PROVIDER_MODELS),
        }

    def search_precedents(self, topic: str = "", top_k: int = 3) -> list[dict[str, Any]]:
        """Recall relevant historical VerdictReports or return recent entries."""
        store = PrecedentStore(base_dir=self.base_dir)
        query = (topic or "").strip()
        if query:
            return store.recall_precedents(query, top_k=max(1, top_k))
        entries = list(reversed(store.vector_db.data))[: max(1, top_k)]
        results: list[dict[str, Any]] = []
        for item in entries:
            meta = item.get("metadata") or {}
            results.append(
                {
                    "case_id": meta.get("case_id", ""),
                    "topic": meta.get("topic", ""),
                    "outcome": meta.get("outcome", ""),
                    "score": 1.0,
                    "summary": item.get("text", ""),
                    "metadata": meta,
                }
            )
        return results

    def list_cases(self) -> list[dict[str, Any]]:
        """List all persisted and active Tribunal cases."""
        seen: set[str] = set()
        summaries: list[dict[str, Any]] = []

        for cid in list_case_ids(self.base_dir):
            record = self._load_record(cid)
            if record is None:
                continue
            seen.add(cid)
            summaries.append(self._serialize_summary(record, self._is_task_running(cid)))

        for cid, coord in self._coordinators.items():
            if cid in seen:
                continue
            summaries.append(self._serialize_summary(coord.record, self._is_task_running(cid)))

        summaries.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return summaries

    def get_case(self, case_id: str) -> Optional[dict[str, Any]]:
        """Return full case details with identity-masking before FINAL_VERDICT."""
        record = self._load_record(case_id)
        if record is None:
            return None
        return self._serialize_case(record)

    def _build_config_for_case(
        self,
        preset: str,
        config_overrides: Optional[dict[str, Any]] = None,
        project_path: Optional[str] = None,
        workspace_path: Optional[str] = None,
        role_overrides: Optional[dict[str, Any]] = None,
        seat_overrides: Optional[dict[str, Any]] = None,
    ) -> TribunalConfig:
        base_cfg = get_preset(preset or "default")
        merged = base_cfg.model_dump()
        if config_overrides:
            merged.update({k: v for k, v in config_overrides.items() if v is not None})
        resolved_path = (project_path or "").strip() or (workspace_path or "").strip() or None
        if resolved_path:
            merged["project_path"] = resolved_path
            merged["workspace_path"] = resolved_path
        if role_overrides:
            existing_roles = dict(merged.get("role_overrides") or {})
            for role_key, spec in role_overrides.items():
                if isinstance(spec, dict) and spec.get("provider_name"):
                    existing_roles[str(role_key).strip().lower()] = spec
            merged["role_overrides"] = existing_roles
        if seat_overrides:
            existing_seats = dict(merged.get("seat_overrides") or {})
            for seat_key, spec in seat_overrides.items():
                if isinstance(spec, dict) and spec.get("provider_name"):
                    existing_seats[str(seat_key).strip()] = spec
            merged["seat_overrides"] = existing_seats

        explicit_tokens = bool(config_overrides and config_overrides.get("max_tokens") is not None)
        explicit_duration = bool(
            config_overrides and config_overrides.get("max_duration_sec") is not None
        )
        if not explicit_tokens or not explicit_duration:
            seat_pairs: list[tuple[str, str]] = []
            for bucket in (merged.get("role_overrides") or {}, merged.get("seat_overrides") or {}):
                if isinstance(bucket, dict):
                    for spec in bucket.values():
                        if isinstance(spec, dict):
                            seat_pairs.append(
                                (str(spec.get("provider_name") or ""), str(spec.get("model") or ""))
                            )
            scaled_tokens, scaled_duration = compute_scaled_budgets(
                base_max_tokens=int(merged.get("max_tokens") or 600000),
                base_max_duration_sec=float(merged.get("max_duration_sec") or 360.0),
                max_cost_usd=float(merged.get("max_cost_usd") or 0.50),
                num_proposers=int(merged.get("num_proposers") or 2),
                num_critics=int(merged.get("num_critics") or 2),
                max_rounds=int(merged.get("max_rounds") or 3),
                seat_providers_and_models=seat_pairs,
            )
            if not explicit_tokens:
                merged["max_tokens"] = scaled_tokens
            if not explicit_duration:
                merged["max_duration_sec"] = scaled_duration

        return TribunalConfig.model_validate(merged)

    def validate_project_path(self, path: str) -> dict[str, Any]:
        """Validate a user-supplied local project directory for read-only grounding."""
        raw = (path or "").strip()
        if not raw:
            return {
                "valid": False,
                "resolved_path": "",
                "entry_count": 0,
                "sample_entries": [],
                "error": "Project path is empty.",
            }
        try:
            target = Path(raw).expanduser().resolve()
        except Exception as exc:
            return {
                "valid": False,
                "resolved_path": raw,
                "entry_count": 0,
                "sample_entries": [],
                "error": str(exc),
            }
        if not target.exists():
            return {
                "valid": False,
                "resolved_path": str(target),
                "entry_count": 0,
                "sample_entries": [],
                "error": f"Path does not exist: {target}",
            }
        if not target.is_dir():
            return {
                "valid": False,
                "resolved_path": str(target),
                "entry_count": 0,
                "sample_entries": [],
                "error": f"Path is not a directory: {target}",
            }
        ignored = {".git", "node_modules", ".venv", "__pycache__", ".mypy_cache", ".pytest_cache"}
        entries = sorted(
            (p.name + ("/" if p.is_dir() else ""))
            for p in target.iterdir()
            if p.name not in ignored
        )
        return {
            "valid": True,
            "resolved_path": str(target),
            "entry_count": len(entries),
            "sample_entries": entries[:12],
            "error": None,
        }

    async def browse_directory(self, initial_dir: Optional[str] = None) -> dict[str, Any]:
        """Open a native OS directory picker dialog when running locally."""
        start_dir = None
        if initial_dir and initial_dir.strip():
            cand = Path(initial_dir).expanduser()
            if cand.exists() and cand.is_dir():
                start_dir = str(cand)

        def _pick() -> dict[str, Any]:
            try:
                import tkinter as tk
                from tkinter import filedialog

                root = tk.Tk()
                root.withdraw()
                try:
                    root.attributes("-topmost", True)
                except Exception:
                    pass
                selected = filedialog.askdirectory(initialdir=start_dir or str(Path.home()))
                root.destroy()
                if selected:
                    return {"status": "success", "path": str(Path(selected).resolve())}
                return {"status": "cancelled", "path": None}
            except Exception as exc:
                return {"status": "unsupported", "path": None, "error": str(exc)}

        return await asyncio.to_thread(_pick)

    async def delete_case(self, case_id: str) -> dict[str, Any]:
        """Cancel any active task and delete a persisted Tribunal case directory."""
        clean_id = (case_id or "").strip()
        if not clean_id or "/" in clean_id or "\\" in clean_id or ".." in clean_id:
            raise ValueError(f"Invalid case_id: {case_id!r}")

        task = self._tasks.pop(clean_id, None)
        if task is not None and not task.done():
            task.cancel()
            try:
                await asyncio.gather(task, return_exceptions=True)
            except Exception:
                pass

        case_dir = (self.base_dir / clean_id).resolve()
        if case_dir.parent != self.base_dir.resolve():
            raise ValueError(f"Unsafe case directory path: {case_id!r}")

        existed = clean_id in self._coordinators or case_dir.exists()
        self._coordinators.pop(clean_id, None)
        self._ledgers.pop(clean_id, None)
        self._ended_cases.discard(clean_id)

        if case_dir.exists() and case_dir.is_dir():
            shutil.rmtree(case_dir)
            existed = True

        if not existed:
            raise KeyError(f"Tribunal case not found: {case_id}")
        return {"deleted": True, "case_id": clean_id}

    async def _run_continue_task(
        self,
        coordinator: TribunalCoordinator,
        additional_rounds: int = 1,
        config_overrides: Optional[dict[str, Any]] = None,
    ) -> None:
        try:
            await coordinator.continue_rounds(
                additional_rounds=additional_rounds,
                config_overrides=config_overrides,
            )
        except asyncio.CancelledError:
            service_logger.info(f"[Tribunal] Continue task cancelled: {coordinator.case_id}")
            raise
        except Exception as exc:
            service_logger.error(
                f"[Tribunal] Case {coordinator.case_id} continue_rounds error: {exc}",
                exc_info=True,
            )
            coordinator.record.audit_notes.append(f"COORDINATOR_CONTINUE_ERROR: {exc}")
            coordinator.ledger.append_event(
                stage=TribunalStage.ESCALATED,
                event_type="CASE_ERROR",
                round_num=coordinator.snapshot.current_round,
                payload={"error": str(exc)},
            )
            coordinator.ledger.save_case(coordinator.record)
        finally:
            self._ended_cases.add(coordinator.case_id)

    async def continue_case_rounds(
        self,
        case_id: str,
        additional_rounds: int = 1,
        config_overrides: Optional[dict[str, Any]] = None,
        note: Optional[str] = None,
        auto_start: bool = True,
    ) -> dict[str, Any]:
        """Continue a finished/deadlocked/timed-out Tribunal case for additional rounds."""
        if self._is_task_running(case_id):
            raise ValueError(f"Tribunal case '{case_id}' is already running.")

        record = self._require_record(case_id)
        ledger = self._get_ledger(case_id)
        cfg = self._get_config()
        ws = (
            record.config.project_path
            or record.config.workspace_path
            or (getattr(cfg, "workspace_path", None) if cfg else None)
        )
        coordinator = TribunalCoordinator.from_record(
            record,
            ledger=ledger,
            base_dir=self.base_dir,
            provider_factory=self._provider_factory,
            providers=self._providers,
            default_provider=self._default_provider,
            workspace=ws,
            nanobot_config=cfg,
        )
        if note and note.strip():
            coordinator.inject_judge_intervention(note.strip())

        # Clear terminal state eagerly so callers immediately see running=True & stage=REBUTTAL
        coordinator.record.verdict = None
        coordinator.record.hitl_decision = None
        coordinator.record.stage = TribunalStage.REBUTTAL
        coordinator.snapshot.stage = TribunalStage.REBUTTAL
        coordinator.snapshot.stop_reason = None
        coordinator.snapshot.paused = False
        coordinator.ledger.save_case(coordinator.record)

        self._coordinators[case_id] = coordinator
        self._ledgers[case_id] = coordinator.ledger
        self._ended_cases.discard(case_id)

        if auto_start:
            self._tasks[case_id] = asyncio.create_task(
                self._run_continue_task(
                    coordinator,
                    additional_rounds=max(1, int(additional_rounds)),
                    config_overrides=config_overrides,
                )
            )
        return self._serialize_case(coordinator.record)

    async def _run_case_task(self, coordinator: TribunalCoordinator) -> None:
        try:
            await coordinator.run()
        except asyncio.CancelledError:
            service_logger.info(f"[Tribunal] Case task cancelled: {coordinator.case_id}")
            raise
        except Exception as exc:
            service_logger.error(
                f"[Tribunal] Case {coordinator.case_id} background execution error: {exc}",
                exc_info=True,
            )
            coordinator.record.audit_notes.append(f"COORDINATOR_ERROR: {exc}")
            coordinator.ledger.append_event(
                stage=TribunalStage.ESCALATED,
                event_type="CASE_ERROR",
                round_num=coordinator.snapshot.current_round,
                payload={"error": str(exc)},
            )
            coordinator.ledger.save_case(coordinator.record)
        finally:
            self._ended_cases.add(coordinator.case_id)

    async def create_case(
        self,
        topic: str,
        preset: str = "default",
        config_overrides: Optional[dict[str, Any]] = None,
        project_path: Optional[str] = None,
        workspace_path: Optional[str] = None,
        role_overrides: Optional[dict[str, Any]] = None,
        seat_overrides: Optional[dict[str, Any]] = None,
        auto_start: bool = True,
        candidates: Optional[Sequence[dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        """Create and optionally start an asynchronous Tribunal case."""
        clean_topic = (topic or "").strip()
        if not clean_topic:
            raise ValueError("Topic must not be empty.")
        tcfg = self._build_config_for_case(
            preset=preset,
            config_overrides=config_overrides,
            project_path=project_path,
            workspace_path=workspace_path,
            role_overrides=role_overrides,
            seat_overrides=seat_overrides,
        )
        cfg = self._get_config()
        ws = tcfg.project_path or tcfg.workspace_path or (getattr(cfg, "workspace_path", None) if cfg else None)
        coordinator = TribunalCoordinator(
            topic=clean_topic,
            preset=tcfg.preset or preset,
            config=tcfg,
            base_dir=self.base_dir,
            provider_factory=self._provider_factory,
            providers=self._providers,
            default_provider=self._default_provider,
            candidates=candidates,
            workspace=ws,
            nanobot_config=cfg,
        )
        self._coordinators[coordinator.case_id] = coordinator
        self._ledgers[coordinator.case_id] = coordinator.ledger
        coordinator.ledger.save_case(coordinator.record)

        if auto_start:
            self._tasks[coordinator.case_id] = asyncio.create_task(
                self._run_case_task(coordinator)
            )

        return self._serialize_case(coordinator.record)

    async def stream_events(
        self,
        case_id: str,
        since_seq: int = 0,
        follow: bool = True,
        heartbeat_sec: Optional[float] = None,
    ) -> AsyncIterator[str]:
        """Replay missed board.jsonl events then stream live SSE frames + heartbeats."""
        self._require_record(case_id)
        ledger = self._get_ledger(case_id)
        hb = heartbeat_sec if heartbeat_sec is not None else self._heartbeat_sec
        last_seq = max(0, int(since_seq))

        async with ledger.subscription() as queue:
            for event in ledger.read_events(since_seq=last_seq):
                if event.seq > last_seq:
                    last_seq = event.seq
                    yield f"id: {event.seq}\ndata: {event.model_dump_json()}\n\n"

            if not follow or self._is_case_finished(case_id):
                return

            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=hb)
                    if event.seq > last_seq:
                        last_seq = event.seq
                        yield f"id: {event.seq}\ndata: {event.model_dump_json()}\n\n"
                    if (
                        event.stage == TribunalStage.FINAL_VERDICT
                        or event.event_type == "CASE_ERROR"
                    ) and queue.empty():
                        task = self._tasks.get(case_id)
                        if task is not None and not task.done():
                            try:
                                await asyncio.wait_for(asyncio.shield(task), timeout=2.0)
                            except Exception:
                                pass
                        while not queue.empty():
                            extra = queue.get_nowait()
                            if extra.seq > last_seq:
                                last_seq = extra.seq
                                yield f"id: {extra.seq}\ndata: {extra.model_dump_json()}\n\n"
                        if self._is_case_finished(case_id) or not self._is_task_running(case_id):
                            break
                except asyncio.TimeoutError:
                    if self._is_case_finished(case_id) and queue.empty():
                        break
                    yield ": heartbeat\n\n"

    def pause_case(self, case_id: str) -> dict[str, Any]:
        """Pause a running Tribunal case between stages/rounds."""
        coord = self._coordinators.get(case_id)
        if coord is not None:
            snap = coord.pause()
            return {"case_id": case_id, "paused": True, "stage": snap.stage.value}

        record = self._require_record(case_id)
        ledger = self._get_ledger(case_id)
        record.stage = TribunalStage.PAUSED
        if record.snapshot is not None:
            record.snapshot.paused = True
            record.snapshot.stage = TribunalStage.PAUSED
        ledger.append_event(
            stage=TribunalStage.PAUSED,
            event_type="PAUSED",
            round_num=record.snapshot.current_round if record.snapshot else 0,
            payload={"paused": True},
        )
        ledger.save_case(record)
        return {"case_id": case_id, "paused": True, "stage": record.stage.value}

    def resume_case(self, case_id: str) -> dict[str, Any]:
        """Resume a paused Tribunal case."""
        coord = self._coordinators.get(case_id)
        if coord is not None:
            snap = coord.resume()
            return {"case_id": case_id, "paused": False, "stage": snap.stage.value}

        record = self._require_record(case_id)
        ledger = self._get_ledger(case_id)
        curr_round = record.snapshot.current_round if record.snapshot else 0
        target_stage = TribunalStage.GATE_EVAL if curr_round > 0 else TribunalStage.OPENING
        record.stage = target_stage
        if record.snapshot is not None:
            record.snapshot.paused = False
            record.snapshot.stage = target_stage
        ledger.append_event(
            stage=target_stage,
            event_type="RESUMED",
            round_num=curr_round,
            payload={"paused": False},
        )
        ledger.save_case(record)
        return {"case_id": case_id, "paused": False, "stage": record.stage.value}

    def force_verdict(self, case_id: str, reason: str = "FORCED_VERDICT_BY_JUDGE") -> dict[str, Any]:
        """Request immediate transition to Stage 4 final verdict."""
        coord = self._coordinators.get(case_id)
        if coord is not None:
            snap = coord.force_verdict(reason=reason)
            return {
                "case_id": case_id,
                "force_verdict_requested": True,
                "stage": snap.stage.value,
            }

        record = self._require_record(case_id)
        ledger = self._get_ledger(case_id)
        curr_round = record.snapshot.current_round if record.snapshot else 0
        if record.snapshot is not None:
            record.snapshot.force_verdict_requested = True
            record.snapshot.paused = False
        ledger.append_event(
            stage=record.stage,
            event_type="FORCE_VERDICT",
            round_num=curr_round,
            payload={"reason": reason},
        )
        ledger.save_case(record)
        return {
            "case_id": case_id,
            "force_verdict_requested": True,
            "stage": record.stage.value,
        }

    def intervene(
        self,
        case_id: str,
        note: str,
        veto_proposal_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Inject supplementary facts or veto a proposal as Supreme Judge."""
        clean_note = (note or "").strip()
        if not clean_note:
            raise ValueError("Intervention note must not be empty.")

        coord = self._coordinators.get(case_id)
        if coord is not None:
            entry = coord.inject_judge_intervention(clean_note, veto_proposal_id=veto_proposal_id)
            return {
                "case_id": case_id,
                "accepted": True,
                "intervention": entry,
                "case": self._serialize_case(coord.record),
            }

        record = self._require_record(case_id)
        ledger = self._get_ledger(case_id)
        curr_round = record.snapshot.current_round if record.snapshot else 0
        entry = {
            "ts": utc_now_iso(),
            "round": curr_round,
            "note": clean_note,
            "veto_proposal_id": veto_proposal_id,
        }
        record.judge_interventions.append(entry)
        if veto_proposal_id and veto_proposal_id not in record.vetoed_proposals:
            record.vetoed_proposals.append(veto_proposal_id)
        ledger.append_event(
            stage=record.stage,
            event_type="JUDGE_INTERVENTION",
            round_num=curr_round,
            payload=entry,
        )
        ledger.save_case(record)
        return {
            "case_id": case_id,
            "accepted": True,
            "intervention": entry,
            "case": self._serialize_case(record),
        }

    def hot_swap_seat_model(
        self,
        case_id: str,
        seat_id: str,
        provider_name: str,
        model: str,
        family: Optional[str] = None,
    ) -> dict[str, Any]:
        """Hot-swap a seat's provider/model during pause or recovery."""
        coord = self._coordinators.get(case_id)
        if coord is not None:
            seat = coord.hot_swap_seat_model(
                seat_id=seat_id,
                provider_name=provider_name,
                model=model,
                family=family,
            )
            return {"case_id": case_id, "seat": seat.model_dump()}

        record = self._require_record(case_id)
        ledger = self._get_ledger(case_id)
        target: Optional[SeatAssignment] = next(
            (s for s in record.roster if s.seat_id == seat_id), None
        )
        if target is None:
            raise KeyError(f"Unknown seat_id: {seat_id!r}")
        old_info = f"{target.provider_name}/{target.model}"
        target.provider_name = provider_name
        target.model = model
        target.family = family or detect_model_family(provider_name, model)
        target.last_error = None
        if target.state == SeatState.FAILED:
            target.state = SeatState.IDLE
        ledger.append_event(
            stage=record.stage,
            event_type="SEAT_HOT_SWAP",
            round_num=record.snapshot.current_round if record.snapshot else 0,
            seat_id=target.seat_id,
            provider=target.provider_name,
            model=target.model,
            payload={"old": old_info, "new": f"{provider_name}/{model}", "family": target.family},
        )
        ledger.save_case(record)
        return {"case_id": case_id, "seat": target.model_dump()}

    async def escalate_hitl(
        self,
        action_text: str,
        session_id: str = "cli:direct",
        context: Optional[dict[str, Any]] = None,
        task_id: Optional[str] = None,
        project_path: Optional[str] = None,
        workspace_path: Optional[str] = None,
        max_rounds: int = 2,
    ) -> dict[str, Any]:
        """Trigger 1~2 focused Critic red-team rounds on an intercepted HITL action."""
        clean_action = (action_text or "").strip()
        if not clean_action:
            raise ValueError("action_text must not be empty.")

        cfg = self._get_config()
        tcfg = get_preset("high_risk_ops")
        tcfg.max_rounds = max(1, min(2, int(max_rounds)))
        tcfg.hitl_escalation = True
        resolved_path = (project_path or "").strip() or (workspace_path or "").strip() or None
        if resolved_path:
            tcfg.project_path = resolved_path
            tcfg.workspace_path = resolved_path

        ws = tcfg.project_path or tcfg.workspace_path or (getattr(cfg, "workspace_path", None) if cfg else None)
        coordinator = TribunalCoordinator(
            topic=clean_action,
            preset="high_risk_ops",
            config=tcfg,
            base_dir=self.base_dir,
            provider_factory=self._provider_factory,
            providers=self._providers,
            default_provider=self._default_provider,
            workspace=ws,
            nanobot_config=cfg,
        )
        self._coordinators[coordinator.case_id] = coordinator
        self._ledgers[coordinator.case_id] = coordinator.ledger

        merged_ctx = dict(context or {})
        merged_ctx["session_id"] = session_id
        if task_id:
            merged_ctx["task_id"] = task_id

        report = await coordinator.run_hitl_escalation(
            action_summary=clean_action,
            context=merged_ctx,
            max_rounds=tcfg.max_rounds,
        )

        open_blockers = sum(
            1 for iss in report.open_issues if iss.severity == Severity.BLOCKER
        )
        approval_ratio = coordinator.snapshot.approval_ratio
        if open_blockers > 0 or (
            report.outcome in (VerdictOutcome.OVERTURNED, VerdictOutcome.DEADLOCK)
            and approval_ratio < 0.5
        ):
            risk_level = "HIGH"
        elif (
            approval_ratio < 1.0
            or len(report.open_issues) > 0
            or report.outcome == VerdictOutcome.DEADLOCK
        ):
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"

        if open_blockers > 0 or report.outcome == VerdictOutcome.OVERTURNED:
            recommendation = "REJECT"
        elif (
            open_blockers == 0
            and approval_ratio >= coordinator.config.min_approval_ratio
            and report.outcome in (VerdictOutcome.SURVIVED, VerdictOutcome.MODIFIED)
        ):
            recommendation = "APPROVE"
        else:
            recommendation = "CONDITIONAL"

        summary = (
            report.recommended_plan
            or report.winning_proposal_summary
            or format_verdict_summary_card(report)
        )
        return {
            "case_id": coordinator.case_id,
            "risk_level": risk_level,
            "recommendation": recommendation,
            "summary": summary,
            "approval_ratio": approval_ratio,
            "open_blockers_count": open_blockers,
            "issues": [iss.model_dump() for iss in coordinator.record.issues],
            "case": self._serialize_case(coordinator.record),
        }

    def resolve_deadlock_hitl(
        self,
        case_id: str,
        decision: str,
        note: Optional[str] = None,
        selected_proposal_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Resolve a DEADLOCK or HITL-flagged Tribunal case via human approval."""
        normalized = (decision or "").strip().lower()
        if normalized not in ("approve", "reject", "modify"):
            raise ValueError("decision must be one of 'approve', 'reject', or 'modify'.")

        record = self._require_record(case_id)
        ledger = self._get_ledger(case_id)
        clean_note = note.strip() if note else None

        resolution = {
            "decision": normalized,
            "note": clean_note,
            "selected_proposal_id": selected_proposal_id,
            "resolved_at": utc_now_iso(),
        }
        record.hitl_decision = resolution

        if record.verdict is not None:
            record.verdict.hitl_required = False
            record.verdict.hitl_reason = (
                clean_note or f"Resolved via human HITL decision: {normalized}"
            )
            if normalized == "approve":
                if record.verdict.outcome == VerdictOutcome.DEADLOCK:
                    record.verdict.outcome = VerdictOutcome.MODIFIED
                if selected_proposal_id:
                    record.verdict.winning_proposal_id = selected_proposal_id
                    for prop in reversed(record.proposals):
                        if prop.anon_id == selected_proposal_id or prop.proposal_id == selected_proposal_id:
                            record.verdict.recommended_plan = prop.content
                            record.verdict.winning_proposal_summary = prop.content
                            break
            elif normalized == "modify":
                record.verdict.outcome = VerdictOutcome.MODIFIED
                if clean_note:
                    base_plan = record.verdict.recommended_plan or record.topic
                    record.verdict.recommended_plan = f"{base_plan}\n\n[Human Modification]\n{clean_note}"
            else:
                record.verdict.outcome = VerdictOutcome.OVERTURNED

        record.stage = TribunalStage.FINAL_VERDICT
        if record.snapshot is not None:
            record.snapshot.stage = TribunalStage.FINAL_VERDICT
            record.snapshot.paused = False

        ledger.append_event(
            stage=TribunalStage.FINAL_VERDICT,
            event_type="HITL_RESOLVED",
            round_num=record.snapshot.current_round if record.snapshot else 0,
            payload={
                "decision": normalized,
                "note": clean_note,
                "selected_proposal_id": selected_proposal_id,
                "verdict": record.verdict.model_dump() if record.verdict else None,
            },
        )
        ledger.save_case(record)
        if record.verdict is not None and normalized in ("approve", "modify"):
            try:
                PrecedentStore(base_dir=self.base_dir).archive_verdict(
                    record.verdict, brief=record.brief
                )
            except Exception:
                pass

        return {
            "case_id": case_id,
            "decision": normalized,
            "verdict": record.verdict.model_dump() if record.verdict else None,
            "case": self._serialize_case(record),
        }

    async def _default_agent_executor(
        self,
        prompt: str,
        session_id: str,
        record: TribunalCaseRecord,
    ) -> dict[str, Any]:
        from nanobot.agent.hitl import HITLPendingException, HITLRequiredException
        from nanobot.agent.loop import AgentLoop
        from nanobot.bus.queue import MessageBus
        from nanobot.config.schema import Config
        from nanomate_ext.tribunal.coordinator import _build_provider_from_config

        cfg = self._get_config() or Config()
        defaults = getattr(getattr(cfg, "agents", None), "defaults", None)
        model = (defaults.model if defaults else None) or "anthropic/claude-sonnet-4-5"
        provider_name = (
            cfg.get_provider_name(model)
            if hasattr(cfg, "get_provider_name")
            else None
        ) or (defaults.provider if defaults and defaults.provider != "auto" else "anthropic")

        provider = self._default_provider or _build_provider_from_config(
            provider_name=provider_name,
            model=model,
            nanobot_config=cfg,
        )
        ws = (
            Path(record.config.workspace_path).expanduser().resolve()
            if record.config.workspace_path
            else cfg.workspace_path
        )
        channel, chat_id = (
            session_id.split(":", 1) if ":" in session_id else ("cli", session_id)
        )
        loop = AgentLoop(
            bus=MessageBus(),
            provider=provider,
            workspace=ws,
            model=model,
            exec_config=cfg.tools.exec,
            restrict_to_workspace=cfg.tools.restrict_to_workspace,
            channels_config=cfg.channels,
        )
        try:
            outbound = await loop.process_direct(
                prompt,
                session_key=session_id,
                channel=channel,
                chat_id=chat_id,
            )
            meta = getattr(outbound, "metadata", None) or {}
            action_required = bool(meta.get("action_required", False))
            return {
                "status": "action_required" if action_required else "executed",
                "output": getattr(outbound, "content", "") or "Execution completed.",
                "action_required": action_required,
            }
        except (HITLRequiredException, HITLPendingException) as exc:
            return {
                "status": "action_required",
                "output": str(exc),
                "action_required": True,
            }
        finally:
            try:
                await loop.close_mcp()
            except Exception:
                pass

    async def execute_verdict(
        self,
        case_id: str,
        session_id: str = "cli:direct",
        extra_instruction: Optional[str] = None,
    ) -> dict[str, Any]:
        """Forward an approved SURVIVED/MODIFIED verdict plan to NanoMate AgentLoop."""
        from nanobot.agent.hitl import HITLPendingException, HITLRequiredException

        record = self._require_record(case_id)
        verdict = record.verdict
        if verdict is None:
            raise ValueError("Cannot execute verdict before final verdict is issued.")
        if verdict.outcome == VerdictOutcome.OVERTURNED:
            raise ValueError("Cannot execute an OVERTURNED verdict.")
        if verdict.outcome == VerdictOutcome.DEADLOCK and not (
            record.hitl_decision and record.hitl_decision.get("decision") in ("approve", "modify")
        ):
            raise ValueError("DEADLOCK verdict requires HITL resolution before execution.")
        if verdict.hitl_required and not record.hitl_decision:
            raise ValueError("Verdict requires HITL approval before execution.")

        plan = verdict.recommended_plan or verdict.winning_proposal_summary or record.topic
        prompt_parts = [
            f"[Tribunal Approved Verdict Execution — {case_id}]",
            f"Outcome: {verdict.outcome.value}",
            f"Approved Plan:\n{plan}",
        ]
        if extra_instruction and extra_instruction.strip():
            prompt_parts.append(f"Additional Judge Instruction:\n{extra_instruction.strip()}")
        prompt_parts.append(
            "Execute this approved plan safely; native HITL guardrails remain active for any sensitive commands or file writes."
        )
        prompt = "\n\n".join(prompt_parts)

        executor = self._agent_executor or self._default_agent_executor
        try:
            res = await executor(prompt, session_id, record)
        except (HITLRequiredException, HITLPendingException) as exc:
            res = {
                "status": "action_required",
                "output": str(exc),
                "action_required": True,
            }

        status = str(res.get("status") or ("action_required" if res.get("action_required") else "executed"))
        action_required = bool(res.get("action_required", status == "action_required"))
        output = str(res.get("output") or "")

        ledger = self._get_ledger(case_id)
        ledger.append_event(
            stage=TribunalStage.FINAL_VERDICT,
            event_type="VERDICT_EXECUTED",
            round_num=verdict.total_rounds,
            payload={
                "session_id": session_id,
                "status": status,
                "action_required": action_required,
                "output": output[:500],
            },
        )
        record.audit_notes.append(
            f"VERDICT_EXECUTED: session={session_id}, status={status}, action_required={action_required}"
        )
        ledger.save_case(record)

        return {
            "case_id": case_id,
            "status": status,
            "session_id": session_id,
            "output": output,
            "action_required": action_required,
        }

    async def notify_channels(
        self,
        case_id: str,
        channel: Optional[str] = None,
        chat_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Format《终审裁决书》card and deliver to connected channels or report gracefully."""
        from nanobot.bus.events import OutboundMessage
        from nanobot.session.manager import SessionManager

        record = self._require_record(case_id)
        if record.verdict is None:
            raise ValueError("Cannot notify channels before final verdict is issued.")

        verdict = record.verdict
        card = format_verdict_summary_card(verdict)
        cfg = self._get_config()
        ws = (
            Path(record.config.workspace_path).expanduser().resolve()
            if record.config.workspace_path
            else (getattr(cfg, "workspace_path", None) or (Path.home() / ".nanobot" / "workspace"))
        )
        sm = SessionManager(ws)

        def _resolve_chat_id(ch_name: str) -> str:
            if chat_id:
                return chat_id
            try:
                for item in sm.list_sessions():
                    key = item.get("key") or ""
                    if ":" in key:
                        ch_part, cid_part = key.split(":", 1)
                        if ch_part.lower() == ch_name.lower() and cid_part:
                            return cid_part
            except Exception:
                pass
            return "default"

        if self._channel_manager is not None:
            channels_map = getattr(self._channel_manager, "channels", {}) or {}
            target_names = [channel.lower()] if channel else list(channels_map.keys())
            results: list[dict[str, Any]] = []
            any_ok = False
            for ch_name in target_names:
                ch_obj = channels_map.get(ch_name)
                resolved_cid = _resolve_chat_id(ch_name)
                if ch_obj is None:
                    results.append(
                        {
                            "channel": ch_name,
                            "chat_id": resolved_cid,
                            "ok": False,
                            "detail": "Channel not configured or connected",
                        }
                    )
                    continue
                try:
                    msg = OutboundMessage(
                        channel=ch_name,
                        chat_id=resolved_cid,
                        content=card,
                        metadata={
                            "tribunal_case_id": case_id,
                            "outcome": verdict.outcome.value,
                            "hitl_required": verdict.hitl_required,
                        },
                    )
                    await ch_obj.send(msg)
                    results.append(
                        {
                            "channel": ch_name,
                            "chat_id": resolved_cid,
                            "ok": True,
                            "detail": "Sent via connected channel",
                        }
                    )
                    any_ok = True
                except Exception as exc:
                    results.append(
                        {
                            "channel": ch_name,
                            "chat_id": resolved_cid,
                            "ok": False,
                            "detail": str(exc),
                        }
                    )
            return {
                "case_id": case_id,
                "sent": any_ok,
                "summary_card": card,
                "results": results,
                "message": (
                    "Verdict summary delivered to channels."
                    if any_ok
                    else "No connected channels received the verdict summary."
                ),
            }

        if self._bus is not None:
            target_cid = _resolve_chat_id(channel) if (channel and not chat_id) else chat_id
            res = await dispatch_verdict_to_channels(
                verdict,
                config=cfg,
                bus=self._bus,
                channel=channel,
                chat_id=target_cid,
                session_manager=sm,
            )
            return {"case_id": case_id, **res}

        # No active in-process bus or ChannelManager: inspect config gracefully without failing.
        enabled_channels: list[str] = []
        channels_cfg = getattr(cfg, "channels", None) if cfg is not None else None
        if channels_cfg is not None:
            for field_name in getattr(type(channels_cfg), "model_fields", {}):
                if field_name in ("send_progress", "send_tool_hints"):
                    continue
                conf = getattr(channels_cfg, field_name, None)
                is_enabled = (
                    conf.get("enabled", False)
                    if isinstance(conf, dict)
                    else getattr(conf, "enabled", False)
                )
                if is_enabled:
                    enabled_channels.append(field_name.lower())

        if channel:
            ch_low = channel.lower()
            resolved_cid = _resolve_chat_id(ch_low)
            detail = (
                "Channel configured in config.json but gateway/bus is not attached to API process"
                if ch_low in enabled_channels
                else f"Channel '{channel}' is not configured or enabled"
            )
            return {
                "case_id": case_id,
                "sent": False,
                "summary_card": card,
                "results": [{"channel": ch_low, "chat_id": resolved_cid, "ok": False, "detail": detail}],
                "message": detail,
            }

        results = [
            {
                "channel": ch_name,
                "chat_id": _resolve_chat_id(ch_name),
                "ok": False,
                "detail": "Configured in config.json; gateway/bus is not attached to API process",
            }
            for ch_name in enabled_channels
        ]
        msg = (
            "Channels configured in config.json but gateway/bus offline; formatted summary card returned."
            if enabled_channels
            else "No channels configured or connected; formatted summary card returned."
        )
        return {
            "case_id": case_id,
            "sent": False,
            "summary_card": card,
            "results": results,
            "message": msg,
        }

    async def shutdown(self) -> None:
        """Cancel any active background Tribunal coordinator tasks on server shutdown."""
        pending = [t for t in self._tasks.values() if not t.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        self._tasks.clear()


_tribunal_service: Optional[TribunalService] = None


def get_tribunal_service() -> TribunalService:
    """Return the singleton TribunalService instance."""
    global _tribunal_service
    if _tribunal_service is None:
        _tribunal_service = TribunalService()
    return _tribunal_service


def set_tribunal_service(service: Optional[TribunalService]) -> None:
    """Override or reset the singleton TribunalService (primarily for testing)."""
    global _tribunal_service
    _tribunal_service = service
