"""5-stage Adversarial Tribunal Coordinator state machine."""

from __future__ import annotations

import asyncio
import json
import random
import re
import time
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Optional

from nanomate_ext import ensure_nanobot_on_path
from nanomate_ext.tribunal.board_ledger import BoardLedger
from nanomate_ext.tribunal.cli_providers import (
    LOCAL_CLI_PROVIDERS,
    AgyCLIProvider,
    CursorCLIProvider,
    recommended_cli_timeout,
)
from nanomate_ext.tribunal.presets import PrecedentStore, get_preset
from nanomate_ext.tribunal.prompts import load_prompt
from nanomate_ext.tribunal.roster_router import (
    RosterAllocation,
    allocate_roster,
    anonymize_proposals,
    detect_model_family,
    reveal_identities,
    to_blind_proposals_view,
)
from nanomate_ext.tribunal.sandbox_guard import (
    ReadOnlyToolGuard,
    build_readonly_tool_guard,
    filter_readonly_registry,
)
from nanomate_ext.tribunal.schemas import (
    BoardEvent,
    CriticSubmission,
    CritiqueIssue,
    FramedBrief,
    IssueStatus,
    ProposalSubmission,
    SeatAssignment,
    SeatRole,
    SeatState,
    Severity,
    TribunalCaseRecord,
    TribunalConfig,
    TribunalStage,
    TribunalStateSnapshot,
    VerdictOutcome,
    VerdictReport,
    VoteType,
    build_language_directive,
    compute_scaled_budgets,
    count_words,
    enforce_word_limit,
    utc_now_iso,
)
from nanomate_ext.tribunal.termination import (
    StopRule,
    build_default_policy,
    is_budget_warning,
)

_THINK_RE = re.compile(r"<think>([\s\S]*?)</think>", re.IGNORECASE)
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)
_DSML_PREFIX = r"[｜|]+DSML[｜|]+\s*"
_DSML_BLOCK_RE = re.compile(
    rf"<{_DSML_PREFIX}(?:function_)?calls>([\s\S]*?)</{_DSML_PREFIX}(?:function_)?calls>",
    re.IGNORECASE,
)
_DSML_INVOKE_RE = re.compile(
    rf'<{_DSML_PREFIX}invoke\s+name="([^"]+)"[^>]*>([\s\S]*?)</{_DSML_PREFIX}invoke>',
    re.IGNORECASE,
)
_DSML_PARAM_RE = re.compile(
    rf'<{_DSML_PREFIX}parameter\s+name="([^"]+)"(?:\s+string="(true|false)")?[^>]*>([\s\S]*?)</{_DSML_PREFIX}parameter>',
    re.IGNORECASE,
)
_DSML_DANGLING_RE = re.compile(rf"<{_DSML_PREFIX}[\s\S]*$", re.IGNORECASE)


class _ParsedDSMLToolCall:
    """Lightweight tool-call adapter parsed from DeepSeek raw DSML XML."""

    def __init__(self, call_id: str, name: str, arguments: dict[str, Any]) -> None:
        self.id = call_id
        self.name = name
        self.arguments = arguments

    def to_openai_tool_call(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": "function",
            "function": {
                "name": self.name,
                "arguments": json.dumps(self.arguments, ensure_ascii=False),
            },
        }


def _coerce_dsml_value(raw_val: str, string_flag: Optional[str]) -> Any:
    if (string_flag or "").lower() == "false":
        stripped = raw_val.strip()
        try:
            return json.loads(stripped)
        except Exception:
            if stripped.lower() == "true":
                return True
            if stripped.lower() == "false":
                return False
            return stripped
    return raw_val


def _normalize_dsml_tool_args(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Normalize common DeepSeek DSML argument aliases to NanoMate read-only tool schemas."""
    norm = dict(args)
    if tool_name == "grep_search" and "query" not in norm and "pattern" in norm:
        norm["query"] = norm.pop("pattern")
    if tool_name == "read_file" and "path" not in norm and "file_path" in norm:
        norm["path"] = norm.pop("file_path")
    if tool_name in ("list_dir", "glob_files") and "path" not in norm:
        for alias in ("directory", "dir", "root"):
            if alias in norm:
                norm["path"] = norm.pop(alias)
                break
    return norm


def _strip_dsml_markup(text: str | None) -> str:
    """Strip complete or truncated DeepSeek DSML tool-call XML blocks from text."""
    if not text:
        return ""
    cleaned = _DSML_BLOCK_RE.sub("", text)
    cleaned = _DSML_INVOKE_RE.sub("", cleaned)
    cleaned = _DSML_DANGLING_RE.sub("", cleaned)
    return cleaned.strip()


def _parse_dsml_tool_calls(text: str | None) -> tuple[list[_ParsedDSMLToolCall], str]:
    """Parse DeepSeek `<｜DSML｜ calls>` XML blocks into tool calls and stripped text."""
    if not text or "DSML" not in text:
        return [], (text or "")
    calls: list[_ParsedDSMLToolCall] = []
    idx = 0
    for inv_match in _DSML_INVOKE_RE.finditer(text):
        tool_name = inv_match.group(1).strip()
        body = inv_match.group(2)
        args: dict[str, Any] = {}
        for p_match in _DSML_PARAM_RE.finditer(body):
            p_name = p_match.group(1).strip()
            p_str_flag = p_match.group(2)
            p_val = p_match.group(3)
            args[p_name] = _coerce_dsml_value(p_val, p_str_flag)
        if tool_name:
            idx += 1
            calls.append(
                _ParsedDSMLToolCall(
                    call_id=f"dsml_{idx}",
                    name=tool_name,
                    arguments=_normalize_dsml_tool_args(tool_name, args),
                )
            )
    return calls, _strip_dsml_markup(text)


def _extract_think_and_clean(text: str | None) -> tuple[str, Optional[str]]:
    """Extract <think> blocks, strip residual DSML XML, and return (clean_text, reasoning)."""
    if not text:
        return "", None
    thinks = [m.strip() for m in _THINK_RE.findall(text) if m.strip()]
    cleaned = _THINK_RE.sub("", text).strip()
    cleaned = _strip_dsml_markup(cleaned)
    return cleaned, ("\n\n".join(thinks) if thinks else None)


def _compact_brief_for_prompt(
    brief: FramedBrief,
    *,
    include_raw_topic: bool = False,
) -> str:
    """Serialize FramedBrief compactly for downstream prompts so precedent bloat never crowds out proposals."""
    compact_precedents: list[dict[str, str]] = []
    total_prec_chars = 0
    for hint in (brief.precedent_hints or [])[:3]:
        if isinstance(hint, dict):
            cid = str(hint.get("case_id") or "")
            outcome = str(hint.get("outcome") or "")
            raw_sum = str(hint.get("summary") or hint.get("topic") or "").strip()
            summary = (raw_sum[:260] + "…") if len(raw_sum) > 260 else raw_sum
            entry = {"case_id": cid, "outcome": outcome, "summary": summary}
        else:
            raw_s = str(hint).strip()
            entry = {"summary": (raw_s[:260] + "…") if len(raw_s) > 260 else raw_s}
        entry_len = len(json.dumps(entry, ensure_ascii=False))
        if total_prec_chars + entry_len > 1200 and compact_precedents:
            break
        compact_precedents.append(entry)
        total_prec_chars += entry_len

    payload: dict[str, Any] = {
        "case_id": brief.case_id,
        "neutral_question": (brief.neutral_question or "")[:1200],
        "decision_boundaries": [str(x)[:300] for x in (brief.decision_boundaries or [])[:8]],
        "hard_constraints": [str(x)[:300] for x in (brief.hard_constraints or [])[:8]],
        "evaluation_criteria": [str(x)[:300] for x in (brief.evaluation_criteria or [])[:8]],
        "workspace_context_summary": (brief.workspace_context_summary or "")[:1200],
    }
    if include_raw_topic and brief.raw_topic:
        raw_t = brief.raw_topic.strip()
        payload["raw_topic"] = (raw_t[:1800] + "…") if len(raw_t) > 1800 else raw_t
    if compact_precedents:
        payload["precedent_hints"] = compact_precedents
    return json.dumps(payload, ensure_ascii=False)


def _parse_json_payload(text: str | None) -> Optional[dict[str, Any]]:
    """Best-effort JSON object parser supporting fenced blocks and json_repair."""
    cleaned, _ = _extract_think_and_clean(text)
    if not cleaned:
        return None
    candidates: list[str] = [cleaned]
    for match in _JSON_FENCE_RE.findall(cleaned):
        if match.strip():
            candidates.insert(0, match.strip())
    first_brace = cleaned.find("{")
    last_brace = cleaned.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidates.append(cleaned[first_brace : last_brace + 1])

    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    try:
        import json_repair

        for cand in candidates:
            repaired = json_repair.loads(cand)
            if isinstance(repaired, dict):
                return repaired
    except Exception:
        pass
    return None


def _build_provider_from_config(
    provider_name: str,
    model: str,
    nanobot_config: Any = None,
    workspace: Optional[Path | str] = None,
) -> Any:
    """Instantiate a NanoMate LLMProvider or local CLI provider for (provider_name, model)."""
    clean_name = (provider_name or "").strip().lower()
    if clean_name == "agy":
        return AgyCLIProvider(default_model=model, project_path=workspace)
    if clean_name == "cursor":
        return CursorCLIProvider(default_model=model, project_path=workspace)

    ensure_nanobot_on_path()
    from nanobot.config.loader import load_config
    from nanobot.providers.registry import find_by_name

    cfg = nanobot_config if nanobot_config is not None else load_config()
    p_cfg = getattr(getattr(cfg, "providers", None), provider_name, None)
    defaults = getattr(getattr(cfg, "agents", None), "defaults", None)

    api_key = getattr(p_cfg, "api_key", "") if p_cfg else ""
    api_base = getattr(p_cfg, "api_base", None) if p_cfg else None
    extra_headers = getattr(p_cfg, "extra_headers", None) if p_cfg else None
    spec = find_by_name(provider_name)
    if not api_base and spec and (spec.is_gateway or spec.is_local) and spec.default_api_base:
        api_base = spec.default_api_base

    if provider_name == "openai_codex" or model.startswith("openai-codex/"):
        from nanobot.providers.openai_codex_provider import OpenAICodexProvider

        provider: Any = OpenAICodexProvider(default_model=model)
    elif provider_name in ("custom", "ovms"):
        from nanobot.providers.custom_provider import CustomProvider

        default_base = "http://localhost:8000/v3" if provider_name == "ovms" else "http://localhost:8000/v1"
        provider = CustomProvider(
            api_key=api_key or "no-key",
            api_base=api_base or default_base,
            default_model=model,
            extra_headers=extra_headers,
        )
    elif provider_name == "azure_openai":
        from nanobot.providers.azure_openai_provider import AzureOpenAIProvider

        provider = AzureOpenAIProvider(
            api_key=api_key,
            api_base=api_base or "",
            default_model=model,
        )
    else:
        from nanobot.providers.litellm_provider import LiteLLMProvider

        provider = LiteLLMProvider(
            api_key=api_key or ("not-needed" if spec and (spec.is_local or spec.is_gateway) else None),
            api_base=api_base,
            default_model=model,
            extra_headers=extra_headers,
            provider_name=provider_name,
        )

    if defaults is not None:
        from nanobot.providers.base import GenerationSettings

        provider.generation = GenerationSettings(
            temperature=getattr(defaults, "temperature", 0.2),
            max_tokens=getattr(defaults, "max_tokens", 4096),
            reasoning_effort=getattr(defaults, "reasoning_effort", None),
        )
    return provider


class TribunalCoordinator:
    """Orchestrates the 5-stage Adversarial Tribunal protocol with deterministic controls."""

    def __init__(
        self,
        topic: str,
        case_id: Optional[str] = None,
        config: Optional[TribunalConfig] = None,
        preset: str = "default",
        ledger: Optional[BoardLedger] = None,
        base_dir: Optional[Path | str] = None,
        precedent_store: Optional[PrecedentStore] = None,
        tool_guard: Optional[Any] = None,
        provider_factory: Optional[Callable[[str, str], Any]] = None,
        providers: Optional[dict[str, Any]] = None,
        default_provider: Optional[Any] = None,
        roster: Optional[list[SeatAssignment]] = None,
        candidates: Optional[Sequence[dict[str, Any]]] = None,
        stop_rule: Optional[StopRule] = None,
        workspace: Optional[str | Path] = None,
        nanobot_config: Any = None,
        rng: Optional[random.Random] = None,
        max_tool_iterations: int = 6,
        per_call_timeout_sec: Optional[float] = None,
    ) -> None:
        self.topic = topic.strip()
        self.case_id = case_id or f"case_{uuid.uuid4().hex[:12]}"
        explicit_fields = set(config.model_fields_set) if config is not None else set()
        if config is not None:
            self.config = config.model_copy(deep=True)
            self.preset = self.config.preset or preset
        else:
            self.preset = preset
            self.config = get_preset(preset)

        self.ledger = ledger or BoardLedger(case_id=self.case_id, base_dir=base_dir)
        self.precedent_store = precedent_store or PrecedentStore(base_dir=self.ledger.base_dir)
        ws_raw = workspace or self.config.project_path or self.config.workspace_path
        if ws_raw is None and nanobot_config is not None:
            ws_raw = getattr(nanobot_config, "workspace_path", None)
        self.workspace = Path(ws_raw).expanduser().resolve() if ws_raw else Path.cwd()
        self.config.project_path = str(self.workspace)
        self.config.workspace_path = str(self.workspace)

        if tool_guard is None:
            self.tool_guard: ReadOnlyToolGuard = build_readonly_tool_guard(
                workspace=self.workspace,
                restrict_to_workspace=True,
            )
        elif isinstance(tool_guard, ReadOnlyToolGuard):
            self.tool_guard = tool_guard
        else:
            self.tool_guard = filter_readonly_registry(tool_guard)

        self.provider_factory = provider_factory
        self.providers = dict(providers or {})
        self.default_provider = default_provider
        self._nanobot_config = nanobot_config
        self._provider_cache: dict[tuple[str, str], Any] = {}
        self.rng = rng or random.Random()
        self.max_tool_iterations = max(1, int(max_tool_iterations))
        self.per_call_timeout_sec = per_call_timeout_sec

        if roster is not None:
            self.seats = [s.model_copy(deep=True) for s in roster]
            self.roster_allocation = RosterAllocation(
                seats=self.seats,
                distinct_families=list(dict.fromkeys(s.family for s in self.seats)),
            )
        else:
            self.roster_allocation = allocate_roster(
                config=nanobot_config,
                tribunal_config=self.config,
                candidates=candidates,
            )
            self.seats = [s.model_copy(deep=True) for s in self.roster_allocation.seats]

        self._seats_by_id: dict[str, SeatAssignment] = {s.seat_id: s for s in self.seats}

        # Auto-scale un-overridden token/duration caps to match allocated seats (e.g. CLI high/xhigh)
        if "max_tokens" not in explicit_fields or "max_duration_sec" not in explicit_fields:
            scaled_tokens, scaled_duration = compute_scaled_budgets(
                base_max_tokens=self.config.max_tokens,
                base_max_duration_sec=self.config.max_duration_sec,
                max_cost_usd=self.config.max_cost_usd,
                num_proposers=self.config.num_proposers,
                num_critics=self.config.num_critics,
                max_rounds=self.config.max_rounds,
                seat_providers_and_models=[(s.provider_name, s.model) for s in self.seats],
            )
            if "max_tokens" not in explicit_fields:
                self.config.max_tokens = scaled_tokens
            if "max_duration_sec" not in explicit_fields:
                self.config.max_duration_sec = scaled_duration

        self.stop_rule = stop_rule or build_default_policy(self.config)

        self._pause_event = asyncio.Event()
        self._pause_event.set()
        self._force_verdict = False
        self._force_verdict_reason: Optional[str] = None
        self._start_monotonic: float = time.monotonic()

        self.snapshot = TribunalStateSnapshot(
            case_id=self.case_id,
            stage=TribunalStage.OPENING,
            max_cost_usd=self.config.max_cost_usd,
            max_tokens=self.config.max_tokens,
        )
        self.record = TribunalCaseRecord(
            case_id=self.case_id,
            topic=self.topic,
            preset=self.preset,
            stage=TribunalStage.OPENING,
            config=self.config,
            roster=self.seats,
            snapshot=self.snapshot,
            audit_notes=list(self.roster_allocation.audit_notes),
        )

    @property
    def chair_seat(self) -> SeatAssignment:
        for s in self.seats:
            if s.role == SeatRole.CHAIR:
                return s
        return self.seats[0]

    @property
    def proposer_seats(self) -> list[SeatAssignment]:
        return [s for s in self.seats if s.role == SeatRole.PROPOSER]

    @property
    def critic_seats(self) -> list[SeatAssignment]:
        return [s for s in self.seats if s.role == SeatRole.CRITIC]

    def _emit_event(
        self,
        stage: TribunalStage,
        event_type: str = "",
        round_num: Optional[int] = None,
        seat_id: Optional[str] = None,
        anon_id: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        cost_usd: float = 0.0,
        tokens_used: int = 0,
        payload: Optional[dict[str, Any]] = None,
    ) -> BoardEvent:
        self.record.stage = stage
        self.snapshot.stage = stage
        self.record.roster = [s.model_copy(deep=True) for s in self.seats]
        self.record.snapshot = self.snapshot.model_copy(deep=True)
        event = self.ledger.append_event(
            stage=stage,
            event_type=event_type or stage.value,
            round_num=round_num,
            seat_id=seat_id,
            anon_id=anon_id,
            provider=provider,
            model=model,
            cost_usd=cost_usd,
            tokens_used=tokens_used,
            payload=payload or {},
        )
        self.ledger.save_case(self.record)
        return event

    def pause(self) -> TribunalStateSnapshot:
        """Pause Tribunal progression cleanly between stages/rounds."""
        self._pause_event.clear()
        self.snapshot.paused = True
        self._emit_event(
            stage=TribunalStage.PAUSED,
            event_type="PAUSED",
            round_num=self.snapshot.current_round,
            payload={"paused": True},
        )
        return self.snapshot

    def resume(self) -> TribunalStateSnapshot:
        """Resume a paused Tribunal case."""
        self.snapshot.paused = False
        self._pause_event.set()
        target_stage = TribunalStage.GATE_EVAL if self.snapshot.current_round > 0 else TribunalStage.OPENING
        self._emit_event(
            stage=target_stage,
            event_type="RESUMED",
            round_num=self.snapshot.current_round,
            payload={"paused": False},
        )
        return self.snapshot

    def force_verdict(self, reason: str = "FORCED_VERDICT_BY_JUDGE") -> TribunalStateSnapshot:
        """Request immediate transition to Stage 4 final verdict."""
        self._force_verdict = True
        self._force_verdict_reason = reason
        self.snapshot.force_verdict_requested = True
        self.snapshot.paused = False
        self._pause_event.set()
        self._emit_event(
            stage=self.record.stage,
            event_type="FORCE_VERDICT",
            round_num=self.snapshot.current_round,
            payload={"reason": reason},
        )
        return self.snapshot

    def inject_judge_intervention(
        self,
        note: str,
        veto_proposal_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Inject supplementary facts or veto a proposal mid-trial."""
        entry = {
            "ts": utc_now_iso(),
            "round": self.snapshot.current_round,
            "note": note.strip(),
            "veto_proposal_id": veto_proposal_id,
        }
        self.record.judge_interventions.append(entry)
        if veto_proposal_id and veto_proposal_id not in self.record.vetoed_proposals:
            self.record.vetoed_proposals.append(veto_proposal_id)
            self.record.audit_notes.append(
                f"JUDGE_VETO: {veto_proposal_id} vetoed ({note.strip()[:120]})"
            )
        self._emit_event(
            stage=self.record.stage,
            event_type="JUDGE_INTERVENTION",
            round_num=self.snapshot.current_round,
            payload=entry,
        )
        return entry

    def hot_swap_seat_model(
        self,
        seat_id: str,
        provider_name: str,
        model: str,
        family: Optional[str] = None,
    ) -> SeatAssignment:
        """Hot-swap a seat's provider/model (typically while paused)."""
        seat = self._seats_by_id.get(seat_id)
        if seat is None:
            raise KeyError(f"Unknown seat_id: {seat_id!r}")
        old_info = f"{seat.provider_name}/{seat.model}"
        seat.provider_name = provider_name
        seat.model = model
        seat.family = family or detect_model_family(provider_name, model)
        seat.last_error = None
        if seat.state == SeatState.FAILED:
            seat.state = SeatState.IDLE
        self.record.audit_notes.append(
            f"SEAT_HOT_SWAP: {seat_id} switched {old_info} -> {provider_name}/{model}"
        )
        self._emit_event(
            stage=self.record.stage,
            event_type="SEAT_HOT_SWAP",
            round_num=self.snapshot.current_round,
            seat_id=seat.seat_id,
            provider=seat.provider_name,
            model=seat.model,
            payload={"old": old_info, "new": f"{provider_name}/{model}", "family": seat.family},
        )
        return seat

    async def _wait_if_paused(self) -> None:
        if not self._pause_event.is_set():
            await self._pause_event.wait()

    def _resolve_provider(
        self,
        seat_id: str,
        provider_name: str,
        model: str,
        *,
        allow_seat_key: bool = True,
    ) -> Any:
        if self.provider_factory is not None:
            return self.provider_factory(provider_name, model)

        for key in (f"{provider_name}/{model}", provider_name, model):
            if key in self.providers:
                return self.providers[key]
        if allow_seat_key and seat_id in self.providers:
            return self.providers[seat_id]
        for key in ("*", "default"):
            if key in self.providers:
                return self.providers[key]
        if self.default_provider is not None:
            return self.default_provider

        cache_key = (provider_name, model)
        if cache_key not in self._provider_cache:
            self._provider_cache[cache_key] = _build_provider_from_config(
                provider_name=provider_name,
                model=model,
                nanobot_config=self._nanobot_config,
                workspace=self.workspace,
            )
        return self._provider_cache[cache_key]

    def _effective_timeout(
        self,
        provider: Any = None,
        model: Optional[str] = None,
    ) -> Optional[float]:
        """Compute per-call timeout with full headroom; never starve Stage 3/4 synthesis."""
        if self.per_call_timeout_sec is not None:
            return max(0.05, float(self.per_call_timeout_sec))
        is_cli = bool(getattr(provider, "is_cli_provider", False))
        if is_cli:
            if hasattr(provider, "resolve_timeout_for_model"):
                cli_turn = float(provider.resolve_timeout_for_model(model))
            else:
                cli_turn = recommended_cli_timeout(
                    model, default_sec=float(getattr(provider, "timeout_sec", 180.0))
                )
            # Leave generous headroom above CLI --print-timeout and transient retries
            return cli_turn + 90.0
        return 150.0

    async def _call_provider_once(
        self,
        provider: Any,
        messages: list[dict[str, Any]],
        tools: Optional[list[dict[str, Any]]],
        model: str,
    ) -> Any:
        timeout = self._effective_timeout(provider=provider, model=model)
        if hasattr(provider, "chat_with_retry"):
            coro = provider.chat_with_retry(messages=messages, tools=tools, model=model)
        else:
            coro = provider.chat(messages=messages, tools=tools, model=model)
        if timeout is not None:
            try:
                return await asyncio.wait_for(coro, timeout=timeout)
            except asyncio.TimeoutError as exc:
                raise TimeoutError(
                    f"Provider call for '{model}' timed out after {int(timeout)}s"
                ) from exc
        return await coro

    async def _run_candidate_with_tools(
        self,
        seat: SeatAssignment,
        provider: Any,
        model: str,
        system_prompt: str,
        user_prompt: str,
        round_num: int,
        enable_tools: bool,
    ) -> tuple[Any, list[str], float, int, float]:
        transient_key = f"tribunal:{self.case_id}:r{round_num}:{seat.seat_id}"
        is_cli = bool(getattr(provider, "is_cli_provider", False))
        project_hint = (
            f"[Bound Project Directory (Read-Only): {self.workspace}]\n"
            if is_cli
            else ""
        )
        if is_cli and not enable_tools:
            project_hint += (
                "[Tool Policy] Do NOT invoke file or search tools in this synthesis step; "
                "synthesize the required strict JSON directly from the provided context.\n"
            )
        lang_directive = build_language_directive(self.config.language)
        effective_system_prompt = f"{system_prompt}\n\n{lang_directive}"
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": effective_system_prompt},
            {
                "role": "user",
                "content": (
                    f"[Transient Slice: {transient_key}]\n"
                    f"{lang_directive}\n"
                    f"{project_hint}\n"
                    f"{user_prompt}"
                ),
            },
        ]
        if not is_cli and enable_tools and self.tool_guard and self.tool_guard.tool_names:
            if seat.allowed_tools:
                tool_defs = (
                    self.tool_guard.get_definitions(allowed_tools=seat.allowed_tools)
                    or self.tool_guard.get_definitions()
                )
            else:
                tool_defs = self.tool_guard.get_definitions()
        else:
            tool_defs = None
        tool_evidence_logs: list[str] = []
        call_cost = 0.0
        call_tokens = 0
        call_latency = 0.0

        for step in range(self.max_tool_iterations):
            t0 = time.monotonic()
            active_tools = tool_defs if step < self.max_tool_iterations - 1 else None
            response = await self._call_provider_once(provider, messages, active_tools, model)
            step_ms = round((time.monotonic() - t0) * 1000.0, 2)
            call_latency += step_ms

            if response is None:
                raise RuntimeError("Provider returned None response")
            if getattr(response, "finish_reason", None) == "error":
                raise RuntimeError(getattr(response, "content", None) or "Provider returned error")

            usage = dict(getattr(response, "usage", None) or {})
            explicit_cost = usage.get("cost_usd")
            rec = self.ledger.record_usage(
                seat_id=seat.seat_id,
                model=model,
                usage=usage,
                latency_ms=step_ms,
                cost_usd=float(explicit_cost) if explicit_cost is not None else None,
            )
            call_cost = round(call_cost + rec["cost_usd"], 6)
            call_tokens += rec["tokens_used"]
            seat.cost_usd = round(seat.cost_usd + rec["cost_usd"], 6)
            seat.tokens_used += rec["tokens_used"]
            seat.latency_ms = round(seat.latency_ms + step_ms, 2)

            native_tool_calls = list(getattr(response, "tool_calls", None) or [])
            resp_content = getattr(response, "content", None)
            dsml_calls, content_without_dsml = _parse_dsml_tool_calls(resp_content)

            if native_tool_calls and active_tools is not None:
                tc_dicts = [
                    tc.to_openai_tool_call()
                    if hasattr(tc, "to_openai_tool_call")
                    else {
                        "id": getattr(tc, "id", f"tc_{step}"),
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments, ensure_ascii=False),
                        },
                    }
                    for tc in native_tool_calls
                ]
                messages.append(
                    {
                        "role": "assistant",
                        "content": resp_content,
                        "tool_calls": tc_dicts,
                    }
                )
                for tc in native_tool_calls:
                    res = await self.tool_guard.execute(tc.name, tc.arguments)
                    res_str = str(res)
                    tool_evidence_logs.append(
                        f"{tc.name}({json.dumps(tc.arguments, ensure_ascii=False)[:120]}) -> {res_str[:200]}"
                    )
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": getattr(tc, "id", f"tc_{step}"),
                            "name": tc.name,
                            "content": res_str,
                        }
                    )
                continue

            if not native_tool_calls and dsml_calls and not is_cli:
                # DeepSeek-family models may emit raw <｜DSML｜ calls> XML instead of OpenAI tool_calls.
                if active_tools is not None:
                    obs_lines: list[str] = []
                    for tc in dsml_calls:
                        res = await self.tool_guard.execute(tc.name, tc.arguments)
                        res_str = str(res)
                        args_preview = json.dumps(tc.arguments, ensure_ascii=False)[:120]
                        tool_evidence_logs.append(f"{tc.name}({args_preview}) -> {res_str[:200]}")
                        obs_lines.append(f"[{tc.name}({args_preview})]\n{res_str[:2500]}")
                    messages.append(
                        {
                            "role": "assistant",
                            "content": content_without_dsml or "Executed read-only inspection queries.",
                        }
                    )
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                "[Read-Only Tool Observations]\n"
                                + "\n\n".join(obs_lines)
                                + "\n\nUsing these verified observations, return ONLY the required strict JSON object "
                                "(do NOT emit DSML XML)."
                            ),
                        }
                    )
                    continue
                if not content_without_dsml.strip():
                    # Tool budget exhausted yet model still emitted only DSML XML: one final synthesis turn.
                    messages.append(
                        {
                            "role": "assistant",
                            "content": "Inspection complete.",
                        }
                    )
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                "Read-only tool inspection budget is exhausted. Do NOT emit tool calls or DSML XML. "
                                "Output ONLY the final required JSON response now based on the evidence already gathered."
                            ),
                        }
                    )
                    t_final = time.monotonic()
                    final_resp = await self._call_provider_once(provider, messages, None, model)
                    final_ms = round((time.monotonic() - t_final) * 1000.0, 2)
                    call_latency += final_ms
                    if final_resp is not None and getattr(final_resp, "finish_reason", None) != "error":
                        f_usage = dict(getattr(final_resp, "usage", None) or {})
                        f_exp = f_usage.get("cost_usd")
                        f_rec = self.ledger.record_usage(
                            seat_id=seat.seat_id,
                            model=model,
                            usage=f_usage,
                            latency_ms=final_ms,
                            cost_usd=float(f_exp) if f_exp is not None else None,
                        )
                        call_cost = round(call_cost + f_rec["cost_usd"], 6)
                        call_tokens += f_rec["tokens_used"]
                        seat.cost_usd = round(seat.cost_usd + f_rec["cost_usd"], 6)
                        seat.tokens_used += f_rec["tokens_used"]
                        seat.latency_ms = round(seat.latency_ms + final_ms, 2)
                        response = final_resp

            return response, tool_evidence_logs, call_cost, call_tokens, call_latency

        raise RuntimeError("Exceeded max tool iterations without final response")

    async def _invoke_seat_transient(
        self,
        seat: SeatAssignment,
        system_prompt: str,
        user_prompt: str,
        round_num: int,
        enable_tools: bool = True,
    ) -> tuple[Any, list[str], float, int, float]:
        """Invoke a seat in a transient single-turn call with fallback along fallback_chain."""
        seat.state = SeatState.THINKING
        attempts: list[tuple[str, str, bool]] = [(seat.provider_name, seat.model, True)]
        for fb in seat.fallback_chain:
            if isinstance(fb, dict):
                fb_prov = fb.get("provider_name") or seat.provider_name
                fb_model = fb.get("model") or seat.model
            elif isinstance(fb, str) and "/" in fb:
                fb_prov, fb_model = fb.split("/", 1)
            else:
                fb_prov, fb_model = seat.provider_name, str(fb)
            if (fb_prov, fb_model) != (seat.provider_name, seat.model):
                attempts.append((fb_prov, fb_model, False))

        last_err = ""
        orig_prov, orig_model = seat.provider_name, seat.model

        for idx, (cand_prov, cand_model, is_primary) in enumerate(attempts):
            try:
                provider = self._resolve_provider(
                    seat.seat_id,
                    cand_prov,
                    cand_model,
                    allow_seat_key=is_primary,
                )
                res = await self._run_candidate_with_tools(
                    seat=seat,
                    provider=provider,
                    model=cand_model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    round_num=round_num,
                    enable_tools=enable_tools,
                )
                if not is_primary:
                    seat.provider_name = cand_prov
                    seat.model = cand_model
                    seat.family = detect_model_family(cand_prov, cand_model)
                    seat.fallback_used = True
                    seat.last_error = last_err
                    note = (
                        f"SEAT_FALLBACK: {seat.seat_id} fell back "
                        f"{orig_prov}/{orig_model} -> {cand_prov}/{cand_model} ({last_err})"
                    )
                    self.record.audit_notes.append(note)
                    self._emit_event(
                        stage=self.record.stage,
                        event_type="SEAT_FALLBACK",
                        round_num=round_num,
                        seat_id=seat.seat_id,
                        provider=cand_prov,
                        model=cand_model,
                        payload={
                            "from": f"{orig_prov}/{orig_model}",
                            "to": f"{cand_prov}/{cand_model}",
                            "error": last_err,
                            "attempt_index": idx,
                        },
                    )
                return res
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                seat.last_error = last_err

        seat.state = SeatState.FAILED
        self.record.audit_notes.append(
            f"SEAT_FAILED: {seat.seat_id} failed all attempts ({last_err})"
        )
        self._emit_event(
            stage=self.record.stage,
            event_type="SEAT_FAILED",
            round_num=round_num,
            seat_id=seat.seat_id,
            provider=seat.provider_name,
            model=seat.model,
            payload={"error": last_err},
        )
        raise RuntimeError(last_err or f"Seat {seat.seat_id} failed")

    async def _stage_0_opening(self) -> FramedBrief:
        self.record.stage = TribunalStage.OPENING
        self.snapshot.stage = TribunalStage.OPENING

        precedents = self.precedent_store.recall_precedents(self.topic, top_k=3)
        prescan_text = ""
        if self.config.enable_prescan and self.tool_guard is not None:
            if self.tool_guard.has("list_dir"):
                try:
                    res = await self.tool_guard.execute("list_dir", {"path": str(self.workspace)})
                    lines = str(res).splitlines()[:30]
                    prescan_text = "\n".join(lines)
                except Exception:
                    prescan_text = ""
        if not prescan_text and self.workspace.exists() and self.workspace.is_dir():
            ignored = {".git", "node_modules", ".venv", "__pycache__", "dist"}
            entries = sorted(
                (p.name + ("/" if p.is_dir() else ""))
                for p in self.workspace.iterdir()
                if p.name not in ignored
            )[:25]
            if entries:
                prescan_text = f"Project Root: {self.workspace}\nEntries: {', '.join(entries)}"

        chair = self.chair_seat
        sys_prompt = load_prompt("chair")
        hydration_parts: list[str] = []
        if self.config.chair_framing_prompt:
            hydration_parts.append(f"Chair Framing Guidance: {self.config.chair_framing_prompt}")
        if self.config.hydrated_routing is not None:
            hydration_parts.append(
                f"Hydrated Routing: {self.config.hydrated_routing.model_dump_json()}"
            )
        if self.config.blocker_redlines:
            hydration_parts.append(
                f"Blocker Redlines: {json.dumps(self.config.blocker_redlines, ensure_ascii=False)}"
            )
        if self.config.waiver_rules:
            hydration_parts.append(
                f"Waiver Rules: {json.dumps([w.model_dump() for w in self.config.waiver_rules], ensure_ascii=False)}"
            )
        hydration_block = ("\n".join(hydration_parts) + "\n") if hydration_parts else ""
        user_prompt = (
            "Stage 0: Frame the following topic neutrally as a JSON FramedBrief.\n"
            f"Preset: {self.preset}\n"
            f"Bound Project Directory: {self.workspace}\n"
            f"Raw Topic: {self.topic}\n"
            f"{hydration_block}"
            f"Recalled Precedents: {json.dumps(precedents, ensure_ascii=False)}\n"
            f"Workspace Pre-scan:\n{prescan_text or '(none)'}"
        )

        brief_data: dict[str, Any] = {}
        call_cost = 0.0
        call_tokens = 0
        try:
            resp, _, call_cost, call_tokens, _ = await self._invoke_seat_transient(
                chair,
                sys_prompt,
                user_prompt,
                round_num=0,
                enable_tools=True,
            )
            brief_data = _parse_json_payload(getattr(resp, "content", "")) or {}
            chair.state = SeatState.IDLE
        except Exception as exc:
            self.record.audit_notes.append(f"STAGE0_CHAIR_FALLBACK: {exc}")

        brief = FramedBrief(
            case_id=self.case_id,
            raw_topic=self.topic,
            neutral_question=str(brief_data.get("neutral_question") or self.topic),
            decision_boundaries=list(brief_data.get("decision_boundaries") or ["Workspace & configured architecture scope"]),
            hard_constraints=list(brief_data.get("hard_constraints") or ["Verify technical claims via read-only tools"]),
            evaluation_criteria=list(brief_data.get("evaluation_criteria") or ["Correctness", "Security", "Maintainability"]),
            workspace_context_summary=str(brief_data.get("workspace_context_summary") or prescan_text[:600]),
            precedent_hints=precedents,
        )
        self.record.brief = brief
        self._emit_event(
            stage=TribunalStage.OPENING,
            event_type="OPENING",
            round_num=0,
            seat_id=chair.seat_id,
            provider=chair.provider_name,
            model=chair.model,
            cost_usd=call_cost,
            tokens_used=call_tokens,
            payload={
                "framed_brief": brief.model_dump(),
                "roster_count": len(self.seats),
                "precedents_recalled": len(precedents),
            },
        )
        return brief

    async def _run_single_proposer_r1(
        self,
        seat: SeatAssignment,
        brief: FramedBrief,
    ) -> ProposalSubmission:
        sys_prompt = load_prompt("proposer")
        interventions = "\n".join(
            f"- {item['note']}" for item in self.record.judge_interventions
        )
        user_prompt = (
            f"Stage 1 (Round 1 Initial Proposal, <= {self.config.r1_word_limit} words).\n"
            f"FramedBrief: {_compact_brief_for_prompt(brief, include_raw_topic=True)}\n"
            + (f"Judge Interventions:\n{interventions}\n" if interventions else "")
            + "Return JSON with title, content, and evidence_refs."
        )
        resp, tool_logs, cost, tokens, latency = await self._invoke_seat_transient(
            seat, sys_prompt, user_prompt, round_num=1, enable_tools=True
        )
        raw_text = getattr(resp, "content", "") or ""
        cleaned, think_text = _extract_think_and_clean(raw_text)
        reasoning = getattr(resp, "reasoning_content", None) or think_text
        parsed = _parse_json_payload(raw_text) or {}

        title = str(parsed.get("title") or f"Proposal by {seat.seat_id}")
        content_raw = str(parsed.get("content") or cleaned or title)
        content_limited, wc, was_truncated = enforce_word_limit(
            content_raw, round_num=1, max_words=self.config.r1_word_limit
        )
        if was_truncated:
            self.record.audit_notes.append(
                f"WORD_LIMIT_TRUNCATED: {seat.seat_id} R1 trimmed to {wc} words."
            )
        evidence_refs = [str(x) for x in (parsed.get("evidence_refs") or [])] + tool_logs[:5]
        seat.state = SeatState.VOTED
        return ProposalSubmission(
            proposal_id=f"prop_r1_{seat.seat_id}",
            seat_id=seat.seat_id,
            round_num=1,
            title=title,
            content=content_limited,
            evidence_refs=evidence_refs,
            word_count=wc,
            reasoning=reasoning,
            cost_usd=cost,
            tokens_used=tokens,
            latency_ms=latency,
        )

    async def _stage_1_propose(
        self,
        brief: FramedBrief,
    ) -> tuple[list[ProposalSubmission], dict[str, str]]:
        self.record.stage = TribunalStage.PROPOSAL
        self.snapshot.stage = TribunalStage.PROPOSAL
        self.snapshot.current_round = 1

        results = await asyncio.gather(
            *(self._run_single_proposer_r1(seat, brief) for seat in self.proposer_seats),
            return_exceptions=True,
        )
        raw_proposals: list[ProposalSubmission] = []
        for res in results:
            if isinstance(res, ProposalSubmission):
                raw_proposals.append(res)

        if not raw_proposals:
            raise RuntimeError("All Proposer seats failed during Stage 1.")

        anon_proposals, anon_map = anonymize_proposals(raw_proposals, rng=self.rng)
        self.record.anonymization_map = anon_map
        self.record.proposals.extend(anon_proposals)

        for prop in anon_proposals:
            blind_dump = prop.model_dump(exclude={"seat_id"})
            self._emit_event(
                stage=TribunalStage.PROPOSAL,
                event_type="PROPOSAL",
                round_num=1,
                seat_id=None,
                anon_id=prop.anon_id,
                provider=None,
                model=None,
                cost_usd=prop.cost_usd,
                tokens_used=prop.tokens_used,
                payload={
                    "proposal": blind_dump,
                    "anon_id": prop.anon_id,
                    "title": prop.title,
                    "content": prop.content,
                    "word_count": prop.word_count,
                },
            )
        return anon_proposals, anon_map

    async def _run_single_critic(
        self,
        seat: SeatAssignment,
        round_num: int,
        brief: FramedBrief,
        blind_proposals: list[dict[str, Any]],
        open_issues: list[CritiqueIssue],
        prev_submission: Optional[CriticSubmission],
    ) -> tuple[CriticSubmission, list[CritiqueIssue], bool]:
        sys_prompt = load_prompt("critic")
        prev_hint = ""
        if prev_submission is not None:
            had_blocker = any(
                i.severity == Severity.BLOCKER and i.status != IssueStatus.INVALIDATED
                for i in prev_submission.issues
            )
            prev_hint = (
                f"Your prior round vote was {prev_submission.vote.value} "
                f"(active_blocker={had_blocker}). If changing to APPROVE, you MUST provide "
                "non-empty vote_change_justification.\n"
            )
        interventions = "\n".join(
            f"- {item['note']}" for item in self.record.judge_interventions
        )
        critic_ctx_parts: list[str] = []
        if seat.persona:
            critic_ctx_parts.append(f"Assigned Critic Persona: {seat.persona}")
        if seat.assigned_tier:
            critic_ctx_parts.append(f"Assigned Priority Tier: {seat.assigned_tier}")
        routing = self.config.hydrated_routing
        if routing is not None:
            if routing.priority_stack:
                critic_ctx_parts.append(
                    f"Priority Stack (P0 -> P4 override order): {' > '.join(routing.priority_stack)}"
                )
            if routing.threshold_slots:
                critic_ctx_parts.append(
                    f"Threshold Slots: {json.dumps(routing.threshold_slots, ensure_ascii=False)}"
                )
        if self.config.blocker_redlines:
            critic_ctx_parts.append(
                f"Blocker Redlines: {json.dumps(self.config.blocker_redlines, ensure_ascii=False)}"
            )
        if self.config.waiver_rules:
            critic_ctx_parts.append(
                "Waiver Rules (if waiver compensations are met, vote CONDITIONAL instead of REJECT "
                "unless a higher-priority redline is violated): "
                + json.dumps([w.model_dump() for w in self.config.waiver_rules], ensure_ascii=False)
            )
        critic_hydration = ("\n".join(critic_ctx_parts) + "\n") if critic_ctx_parts else ""
        user_prompt = (
            f"Stage 2 (Round {round_num} Blind Critique — do NOT assume peer opinions).\n"
            f"FramedBrief: {_compact_brief_for_prompt(brief, include_raw_topic=False)}\n"
            + critic_hydration
            + f"Blind Proposals: {json.dumps(blind_proposals, ensure_ascii=False)}\n"
            f"Currently OPEN Issues: {json.dumps([i.model_dump() for i in open_issues], ensure_ascii=False)}\n"
            + (f"Judge Interventions:\n{interventions}\n" if interventions else "")
            + prev_hint
            + "Return strict JSON matching CriticSubmission."
        )
        resp, tool_logs, cost, tokens, latency = await self._invoke_seat_transient(
            seat, sys_prompt, user_prompt, round_num=round_num, enable_tools=True
        )
        raw_text = getattr(resp, "content", "") or ""
        cleaned, think_text = _extract_think_and_clean(raw_text)
        reasoning = getattr(resp, "reasoning_content", None) or think_text
        parsed = _parse_json_payload(raw_text)

        # If a CLI/LLM seat returned Markdown prose instead of CriticSubmission JSON, run one
        # fast tool-free JSON normalization turn so real votes/issues are never lost to defaults.
        if (parsed is None or ("vote" not in parsed and "winning_proposal_id" not in parsed)) and len(cleaned) >= 20:
            repair_prompt = (
                "Your previous review response was prose rather than strict CriticSubmission JSON.\n"
                "Convert your review analysis below into ONLY a valid JSON object with keys: "
                "vote (APPROVE | CONDITIONAL | REJECT), score (0~10), preferred_proposal, issues, "
                "and vote_change_justification (mandatory non-empty string if changing prior REJECT/BLOCKER to APPROVE).\n\n"
                f"[Your Prior Analysis]\n{cleaned[:12000]}"
            )
            try:
                r_resp, _, r_cost, r_tok, r_lat = await self._invoke_seat_transient(
                    seat, sys_prompt, repair_prompt, round_num=round_num, enable_tools=False
                )
                cost = round(cost + r_cost, 6)
                tokens += r_tok
                latency = round(latency + r_lat, 2)
                r_parsed = _parse_json_payload(getattr(r_resp, "content", "") or "")
                if isinstance(r_parsed, dict) and "vote" in r_parsed:
                    parsed = r_parsed
                    if not reasoning:
                        reasoning = cleaned[:4000]
            except Exception as exc:
                self.record.audit_notes.append(
                    f"CRITIC_JSON_REPAIR_WARNING: {seat.seat_id} R{round_num}: {exc}"
                )

        parsed = parsed or {}

        raw_vote = str(parsed.get("vote") or "CONDITIONAL").strip().upper()
        try:
            vote = VoteType(raw_vote)
        except ValueError:
            vote = VoteType.CONDITIONAL

        try:
            score = float(parsed.get("score", 6.0))
        except (TypeError, ValueError):
            score = 6.0
        score = max(0.0, min(10.0, score))

        preferred = str(
            parsed.get("preferred_proposal")
            or (blind_proposals[0]["anon_id"] if blind_proposals else "Proposal #A")
        )
        justification = parsed.get("vote_change_justification")
        if justification is not None:
            justification = str(justification).strip() or None

        valid_issues: list[CritiqueIssue] = []
        invalidated_issues: list[CritiqueIssue] = []
        for idx, raw_iss in enumerate(parsed.get("issues") or [], start=1):
            if not isinstance(raw_iss, dict):
                continue
            sev_raw = str(raw_iss.get("severity") or "MINOR").strip().upper()
            try:
                sev = Severity(sev_raw)
            except ValueError:
                sev = Severity.MINOR
            iss_id = str(raw_iss.get("issue_id") or f"iss_r{round_num}_{seat.seat_id}_{idx}")
            target = str(raw_iss.get("target_proposal") or preferred)
            claim = str(raw_iss.get("claim") or "").strip()
            evidence = str(raw_iss.get("evidence") or "").strip()
            if not claim:
                continue
            if sev == Severity.BLOCKER and not evidence:
                invalidated_issues.append(
                    CritiqueIssue(
                        issue_id=iss_id,
                        target_proposal=target,
                        severity=Severity.BLOCKER,
                        claim=claim,
                        evidence="",
                        status=IssueStatus.INVALIDATED,
                        round_raised=round_num,
                        raised_by=[seat.seat_id],
                        resolution_note="INVALIDATED_UNGROUNDED_BLOCKER: Missing required evidence.",
                        resolved_in_round=round_num,
                    )
                )
            else:
                valid_issues.append(
                    CritiqueIssue(
                        issue_id=iss_id,
                        target_proposal=target,
                        severity=sev,
                        claim=claim,
                        evidence=evidence,
                        status=IssueStatus.OPEN,
                        round_raised=round_num,
                        raised_by=[seat.seat_id],
                    )
                )

        vote_flip_rejected = False
        if prev_submission is not None:
            prev_blocker = any(
                i.severity == Severity.BLOCKER and i.status != IssueStatus.INVALIDATED
                for i in prev_submission.issues
            )
            if (prev_submission.vote == VoteType.REJECT or prev_blocker) and vote == VoteType.APPROVE:
                if not justification:
                    vote_flip_rejected = True
                    vote = VoteType.REJECT if prev_submission.vote == VoteType.REJECT else VoteType.CONDITIONAL
                    self.record.audit_notes.append(
                        f"ANTI_SYCOPHANCY_VOTE_FLIP_REJECTED: {seat.seat_id} R{round_num} "
                        f"changed to APPROVE without vote_change_justification; reverted to {vote.value}."
                    )

        submission = CriticSubmission(
            seat_id=seat.seat_id,
            round_num=round_num,
            vote=vote,
            score=score,
            preferred_proposal=preferred,
            issues=valid_issues,
            vote_change_justification=justification,
            reasoning=reasoning,
            tool_evidence_logs=tool_logs,
            cost_usd=cost,
            tokens_used=tokens,
            latency_ms=latency,
        )
        seat.state = SeatState.VOTED
        return submission, invalidated_issues, vote_flip_rejected

    async def _stage_2_critique(
        self,
        round_num: int,
        brief: FramedBrief,
        active_proposals: list[ProposalSubmission],
        prev_critiques: dict[str, CriticSubmission],
    ) -> list[CriticSubmission]:
        self.record.stage = TribunalStage.CRITIQUE
        self.snapshot.stage = TribunalStage.CRITIQUE
        self.snapshot.current_round = round_num

        visible_proposals = [
            p
            for p in active_proposals
            if p.anon_id not in self.record.vetoed_proposals
            and self._seats_by_id.get(p.seat_id, SeatAssignment(
                seat_id=p.seat_id, role=SeatRole.PROPOSER, provider_name="", model="", family="other"
            )).state != SeatState.DEFECTED
        ] or active_proposals
        blind_view = self._build_cumulative_blind_view(visible_proposals)
        open_issues = [i for i in self.record.issues if i.status == IssueStatus.OPEN]

        results = await asyncio.gather(
            *(
                self._run_single_critic(
                    seat, round_num, brief, blind_view, open_issues, prev_critiques.get(seat.seat_id)
                )
                for seat in self.critic_seats
            ),
            return_exceptions=True,
        )

        round_submissions: list[CriticSubmission] = []
        for res in results:
            if isinstance(res, tuple):
                sub, invalidated, flip_rejected = res
                round_submissions.append(sub)
                self.record.critiques.append(sub)
                prev_critiques[sub.seat_id] = sub

                for inv in invalidated:
                    self._merge_issue_into_ledger(inv)
                    self.record.audit_notes.append(
                        f"INVALIDATED_UNGROUNDED_BLOCKER: {inv.issue_id} from {sub.seat_id}"
                    )
                for iss in sub.issues:
                    self._merge_issue_into_ledger(iss)

                seat = self._seats_by_id[sub.seat_id]
                self._emit_event(
                    stage=TribunalStage.CRITIQUE,
                    event_type="CRITIQUE",
                    round_num=round_num,
                    seat_id=seat.seat_id,
                    provider=seat.provider_name,
                    model=seat.model,
                    cost_usd=sub.cost_usd,
                    tokens_used=sub.tokens_used,
                    payload={
                        "critique": sub.model_dump(),
                        "vote": sub.vote.value,
                        "score": sub.score,
                        "preferred_proposal": sub.preferred_proposal,
                        "blockers": sum(1 for i in sub.issues if i.severity == Severity.BLOCKER),
                        "invalidated_blockers": [i.model_dump() for i in invalidated],
                        "vote_flip_rejected": flip_rejected,
                    },
                )
        return round_submissions

    def _merge_issue_into_ledger(self, incoming: CritiqueIssue) -> None:
        for existing in self.record.issues:
            if existing.issue_id == incoming.issue_id or (
                existing.target_proposal == incoming.target_proposal
                and existing.claim.strip().lower() == incoming.claim.strip().lower()
                and existing.severity == incoming.severity
            ):
                for raiser in incoming.raised_by:
                    if raiser not in existing.raised_by:
                        existing.raised_by.append(raiser)
                if incoming.status == IssueStatus.INVALIDATED and not (existing.evidence or "").strip():
                    existing.status = IssueStatus.INVALIDATED
                    existing.resolution_note = incoming.resolution_note
                return
        self.record.issues.append(incoming.model_copy(deep=True))

    def _chair_policy_context(self) -> str:
        """Build priority stack (P0 -> P4) and waiver rules context for Chair adjudication."""
        parts: list[str] = []
        routing = self.config.hydrated_routing
        if routing is not None and routing.priority_stack:
            parts.append(
                "Priority Stack Override Order (P0 -> P4, higher tier overrides lower): "
                + " > ".join(routing.priority_stack)
            )
        if self.config.waiver_rules:
            parts.append(
                "Waiver Rules: "
                + json.dumps([w.model_dump() for w in self.config.waiver_rules], ensure_ascii=False)
            )
        return ("\n".join(parts) + "\n") if parts else ""

    async def _stage_3_gate_eval(
        self,
        round_num: int,
        round_critiques: list[CriticSubmission],
        latest_rebuttals: list[ProposalSubmission],
    ) -> tuple[Optional[str], str]:
        self.record.stage = TribunalStage.GATE_EVAL
        self.snapshot.stage = TribunalStage.GATE_EVAL
        self.snapshot.current_round = round_num

        chair = self.chair_seat
        sys_prompt = load_prompt("chair")
        user_prompt = (
            f"Stage 3 (Round {round_num} Issue Ledger Adjudication).\n"
            + self._chair_policy_context()
            + f"Existing Issues: {json.dumps([i.model_dump() for i in self.record.issues], ensure_ascii=False)}\n"
            f"Round Critiques: {json.dumps([c.model_dump() for c in round_critiques], ensure_ascii=False)}\n"
            f"Latest Rebuttals: {json.dumps([r.model_dump(exclude={'seat_id'}) for r in latest_rebuttals], ensure_ascii=False)}\n"
            "Classify issues into OPEN / RESOLVED / INVALIDATED and return JSON with ledger_updates and round_summary."
        )

        parsed_chair: dict[str, Any] = {}
        call_cost = 0.0
        call_tokens = 0
        try:
            resp, _, call_cost, call_tokens, _ = await self._invoke_seat_transient(
                chair, sys_prompt, user_prompt, round_num=round_num, enable_tools=True
            )
            parsed_chair = _parse_json_payload(getattr(resp, "content", "")) or {}
            chair.state = SeatState.IDLE
        except Exception as exc:
            self.record.audit_notes.append(f"STAGE3_CHAIR_FALLBACK_R{round_num}: {exc}")

        updates = parsed_chair.get("ledger_updates") or []
        by_id = {iss.issue_id: iss for iss in self.record.issues}
        for upd in updates:
            if not isinstance(upd, dict):
                continue
            iss_id = str(upd.get("issue_id") or "")
            iss = by_id.get(iss_id)
            if iss is None:
                continue
            raw_status = str(upd.get("status") or "").strip().upper()
            try:
                new_status = IssueStatus(raw_status)
            except ValueError:
                continue
            # Never re-open an ungrounded BLOCKER lacking evidence.
            if iss.severity == Severity.BLOCKER and not (iss.evidence or "").strip():
                iss.status = IssueStatus.INVALIDATED
                continue
            iss.status = new_status
            if upd.get("resolution_note"):
                iss.resolution_note = str(upd["resolution_note"])
            if new_status in (IssueStatus.RESOLVED, IssueStatus.INVALIDATED):
                iss.resolved_in_round = round_num

        # Compute weighted approval ratio and open blocker count deterministically.
        total_weight = 0.0
        approve_weight = 0.0
        for crit in round_critiques:
            seat = self._seats_by_id.get(crit.seat_id)
            w = float(seat.weight) if seat is not None else 1.0
            total_weight += w
            if crit.vote == VoteType.APPROVE:
                approve_weight += w

        approval_ratio = round(approve_weight / total_weight, 4) if total_weight > 0 else 0.0
        open_blockers = sum(
            1
            for iss in self.record.issues
            if iss.severity == Severity.BLOCKER and iss.status == IssueStatus.OPEN
        )

        cost_summary = self.ledger.get_cost_summary()
        total_cost_usd = float(cost_summary["total_cost_usd"])
        total_tokens = int(cost_summary["total_tokens"])
        elapsed_sec = round(time.monotonic() - self._start_monotonic, 3)

        self.snapshot.current_round = round_num
        self.snapshot.approval_ratio = approval_ratio
        self.snapshot.open_blockers_count = open_blockers
        self.snapshot.total_cost_usd = total_cost_usd
        self.snapshot.total_tokens = total_tokens
        self.snapshot.elapsed_sec = elapsed_sec
        self.snapshot.approval_history.append(approval_ratio)
        self.snapshot.blocker_history.append(open_blockers)
        self.snapshot.budget_warning = is_budget_warning(
            self.snapshot, threshold=self.config.budget_warning_threshold
        )

        stop_reason = self.stop_rule.check(self.snapshot)
        if self._force_verdict and not stop_reason:
            stop_reason = self._force_verdict_reason or "FORCED_VERDICT_BY_JUDGE"

        # Respect Fast-Path toggle if configured off for Round 1 consensus.
        if (
            not self.config.enable_fast_path
            and round_num == 1
            and stop_reason is not None
            and "APPROVAL_RATIO_MET" in stop_reason
            and self.config.max_rounds > 1
            and not self._force_verdict
        ):
            stop_reason = None

        self.snapshot.stop_reason = stop_reason
        round_summary = str(parsed_chair.get("round_summary") or "")

        self._emit_event(
            stage=TribunalStage.GATE_EVAL,
            event_type="GATE_EVAL",
            round_num=round_num,
            seat_id=chair.seat_id,
            provider=chair.provider_name,
            model=chair.model,
            cost_usd=call_cost,
            tokens_used=call_tokens,
            payload={
                "snapshot": self.snapshot.model_dump(),
                "issues": [i.model_dump() for i in self.record.issues],
                "approval_ratio": approval_ratio,
                "open_blockers": open_blockers,
                "total_cost_usd": total_cost_usd,
                "total_tokens": total_tokens,
                "budget_warning": self.snapshot.budget_warning,
                "stopped": bool(stop_reason),
                "stop_reason": stop_reason,
                "round_summary": round_summary,
            },
        )
        return stop_reason, round_summary

    def _build_cumulative_blind_view(
        self,
        visible_proposals: Sequence[ProposalSubmission],
    ) -> list[dict[str, Any]]:
        """Build blind proposal view preserving Round 1 baseline content and prior patch_notes across rounds."""
        base_views = to_blind_proposals_view(visible_proposals)
        by_anon_history: dict[str, list[ProposalSubmission]] = {}
        for p in self.record.proposals:
            key = p.anon_id or p.proposal_id
            if key:
                by_anon_history.setdefault(key, []).append(p)

        for view in base_views:
            anon_key = view.get("anon_id") or ""
            hist = sorted(by_anon_history.get(anon_key, []), key=lambda x: x.round_num)
            if len(hist) > 1:
                r1 = hist[0]
                if r1.round_num == 1 and r1.content != view.get("content"):
                    view["baseline_r1_content"] = r1.content
                prior_patches: list[Any] = []
                for prev_p in hist[:-1]:
                    for pn in prev_p.patch_notes or []:
                        if pn not in prior_patches:
                            prior_patches.append(pn)
                if prior_patches:
                    view["prior_patch_notes"] = prior_patches
        return base_views

    async def _run_single_rebuttal(
        self,
        seat: SeatAssignment,
        round_num: int,
        brief: FramedBrief,
        target_proposal: ProposalSubmission,
        targeted_issues: list[CritiqueIssue],
        shared_open_blockers: Optional[list[CritiqueIssue]] = None,
    ) -> ProposalSubmission:
        sys_prompt = load_prompt("proposer")
        warning_line = ""
        if self.snapshot.budget_warning:
            warning_line = (
                "CONVERGENCE_WARNING: Tribunal budget >= 80% consumed. "
                "Converge immediately with concrete patch_notes or DEFECT.\n"
            )
        interventions = "\n".join(
            f"- {item['note']}" for item in self.record.judge_interventions
        )
        prior_hist = sorted(
            [p for p in self.record.proposals if p.anon_id and p.anon_id == target_proposal.anon_id],
            key=lambda x: x.round_num,
        )
        baseline_ctx = ""
        if len(prior_hist) > 1 and prior_hist[0].round_num == 1:
            prior_patches = [pn for p in prior_hist if p.patch_notes for pn in p.patch_notes]
            baseline_ctx = f"Your Round 1 Baseline Proposal ({target_proposal.anon_id}): {prior_hist[0].content}\n"
            if prior_patches:
                baseline_ctx += f"Your Cumulative Prior Patch Notes: {json.dumps(prior_patches, ensure_ascii=False)}\n"
        shared_ctx = ""
        if shared_open_blockers:
            shared_ctx = (
                "Other Active OPEN Blockers Raised in This Review (if any also apply to your design or the shared codebase, "
                "close them explicitly in patch_notes so no shared blind spots remain): "
                f"{json.dumps([i.model_dump() for i in shared_open_blockers], ensure_ascii=False)}\n"
            )
        user_prompt = (
            f"Targeted Rebuttal (Round {round_num + 1}, <= {self.config.rebuttal_word_limit} words).\n"
            + warning_line
            + f"FramedBrief: {_compact_brief_for_prompt(brief, include_raw_topic=False)}\n"
            + baseline_ctx
            + f"Your Latest Submission ({target_proposal.anon_id}, R{target_proposal.round_num}): {target_proposal.content}\n"
            + f"OPEN Issues Targeting {target_proposal.anon_id}: {json.dumps([i.model_dump() for i in targeted_issues], ensure_ascii=False)}\n"
            + shared_ctx
            + (f"Judge Interventions:\n{interventions}\n" if interventions else "")
            + "Return JSON with content, patch_notes, and optional defected_to."
        )
        resp, tool_logs, cost, tokens, latency = await self._invoke_seat_transient(
            seat, sys_prompt, user_prompt, round_num=round_num + 1, enable_tools=True
        )
        raw_text = getattr(resp, "content", "") or ""
        cleaned, think_text = _extract_think_and_clean(raw_text)
        reasoning = getattr(resp, "reasoning_content", None) or think_text
        parsed = _parse_json_payload(raw_text) or {}

        content_raw = str(parsed.get("content") or cleaned or "Rebuttal submitted.")
        content_limited, wc, was_truncated = enforce_word_limit(
            content_raw, round_num=round_num + 1, max_words=self.config.rebuttal_word_limit
        )
        if was_truncated:
            self.record.audit_notes.append(
                f"WORD_LIMIT_TRUNCATED: {seat.seat_id} R{round_num + 1} trimmed to {wc} words."
            )

        defected_to = parsed.get("defected_to")
        if defected_to is not None:
            defected_to = str(defected_to).strip() or None
        if defected_to:
            seat.state = SeatState.DEFECTED
            self.record.audit_notes.append(
                f"SEAT_DEFECTED: {seat.seat_id} ({target_proposal.anon_id}) defected to {defected_to}."
            )
        else:
            seat.state = SeatState.VOTED

        patch_notes = list(parsed.get("patch_notes") or [])
        return ProposalSubmission(
            proposal_id=f"prop_r{round_num + 1}_{seat.seat_id}",
            seat_id=seat.seat_id,
            round_num=round_num + 1,
            anon_id=target_proposal.anon_id,
            title=target_proposal.title,
            content=content_limited,
            patch_notes=patch_notes,
            defected_to=defected_to,
            evidence_refs=tool_logs[:5],
            word_count=wc,
            reasoning=reasoning,
            cost_usd=cost,
            tokens_used=tokens,
            latency_ms=latency,
        )

    async def _stage_rebuttal(
        self,
        round_num: int,
        brief: FramedBrief,
        active_proposals: list[ProposalSubmission],
    ) -> list[ProposalSubmission]:
        self.record.stage = TribunalStage.REBUTTAL
        self.snapshot.stage = TribunalStage.REBUTTAL

        open_issues = [i for i in self.record.issues if i.status == IssueStatus.OPEN]
        target_anons = {i.target_proposal for i in open_issues if i.target_proposal}

        # Map anon_id -> latest proposal for active non-defected/non-vetoed proposers
        proposals_to_wake: list[tuple[SeatAssignment, ProposalSubmission, list[CritiqueIssue]]] = []
        for prop in active_proposals:
            seat = self._seats_by_id.get(prop.seat_id)
            if seat is None or seat.state == SeatState.DEFECTED:
                continue
            if prop.anon_id in self.record.vetoed_proposals:
                continue
            if target_anons and prop.anon_id not in target_anons:
                continue
            matching_issues = [
                i for i in open_issues if not i.target_proposal or i.target_proposal == prop.anon_id
            ]
            proposals_to_wake.append((seat, prop, matching_issues))

        if not proposals_to_wake:
            for prop in active_proposals:
                seat = self._seats_by_id.get(prop.seat_id)
                if seat is None or seat.state == SeatState.DEFECTED:
                    continue
                if prop.anon_id in self.record.vetoed_proposals:
                    continue
                proposals_to_wake.append((seat, prop, open_issues))

        results = await asyncio.gather(
            *(
                self._run_single_rebuttal(
                    seat,
                    round_num,
                    brief,
                    prop,
                    issues,
                    shared_open_blockers=[
                        i for i in open_issues if i.severity == Severity.BLOCKER and i not in issues
                    ],
                )
                for seat, prop, issues in proposals_to_wake
            ),
            return_exceptions=True,
        )

        rebuttals: list[ProposalSubmission] = []
        latest_by_anon = {p.anon_id: p for p in active_proposals}
        for res in results:
            if isinstance(res, ProposalSubmission):
                rebuttals.append(res)
                self.record.proposals.append(res)
                if res.anon_id:
                    latest_by_anon[res.anon_id] = res
                self._emit_event(
                    stage=TribunalStage.REBUTTAL,
                    event_type="REBUTTAL",
                    round_num=round_num + 1,
                    seat_id=None,
                    anon_id=res.anon_id,
                    provider=None,
                    model=None,
                    cost_usd=res.cost_usd,
                    tokens_used=res.tokens_used,
                    payload={
                        "proposal": res.model_dump(exclude={"seat_id"}),
                        "anon_id": res.anon_id,
                        "patch_notes": res.patch_notes,
                        "defected_to": res.defected_to,
                        "word_count": res.word_count,
                        "budget_warning": self.snapshot.budget_warning,
                    },
                )

        active_proposals[:] = list(latest_by_anon.values())
        return rebuttals

    def _select_leading_proposal(
        self,
        active_proposals: list[ProposalSubmission],
        round_critiques: list[CriticSubmission],
    ) -> Optional[ProposalSubmission]:
        candidates = [
            p
            for p in active_proposals
            if p.anon_id not in self.record.vetoed_proposals
            and self._seats_by_id.get(
                p.seat_id,
                SeatAssignment(
                    seat_id=p.seat_id,
                    role=SeatRole.PROPOSER,
                    provider_name="",
                    model="",
                    family="other",
                ),
            ).state != SeatState.DEFECTED
        ] or active_proposals
        if not candidates:
            return None

        scores: dict[str, float] = {p.anon_id or p.proposal_id: 0.0 for p in candidates}
        for crit in round_critiques:
            pref = crit.preferred_proposal
            if pref in scores:
                seat = self._seats_by_id.get(crit.seat_id)
                w = float(seat.weight) if seat else 1.0
                scores[pref] += w * (1.0 if crit.vote == VoteType.APPROVE else 0.5)
        best_id = max(scores, key=lambda k: scores[k])
        for p in candidates:
            if (p.anon_id or p.proposal_id) == best_id:
                return p
        return candidates[0]

    async def _stage_4_steelman_and_verdict(
        self,
        round_num: int,
        brief: FramedBrief,
        active_proposals: list[ProposalSubmission],
        round_critiques: list[CriticSubmission],
        stop_reason: str,
        rebuttals_occurred: bool,
        *,
        force_hitl_required: bool = False,
        force_hitl_reason: Optional[str] = None,
    ) -> VerdictReport:
        leading = self._select_leading_proposal(active_proposals, round_critiques)
        steelman_notes: Optional[str] = None
        steelman_mitigations: list[str] = []
        steelman_material_flaw = False

        fast_path_unanimous = (
            round_num == 1
            and not rebuttals_occurred
            and self.snapshot.approval_ratio >= 1.0
            and self.snapshot.open_blockers_count == 0
        )
        if self.config.enable_steelman and fast_path_unanimous and leading is not None:
            self.record.stage = TribunalStage.STEELMAN
            self.snapshot.stage = TribunalStage.STEELMAN
            chair = self.chair_seat
            sys_prompt = load_prompt("steelman")
            user_prompt = (
                "Perform mandatory Steelman counter-check on the fast-path unanimously approved proposal.\n"
                f"FramedBrief: {_compact_brief_for_prompt(brief, include_raw_topic=False)}\n"
                f"Leading Proposal ({leading.anon_id}): {leading.content}\n"
                "Return JSON matching the Steelman schema."
            )
            sm_data: dict[str, Any] = {}
            sm_cost = 0.0
            sm_tokens = 0
            try:
                resp, _, sm_cost, sm_tokens, _ = await self._invoke_seat_transient(
                    chair, sys_prompt, user_prompt, round_num=round_num, enable_tools=True
                )
                sm_data = _parse_json_payload(getattr(resp, "content", "")) or {}
                chair.state = SeatState.IDLE
            except Exception as exc:
                self.record.audit_notes.append(f"STEELMAN_FALLBACK: {exc}")

            steelman_material_flaw = bool(sm_data.get("material_flaw_found", False))
            counter_args = [str(x) for x in (sm_data.get("counter_arguments") or [])]
            steelman_mitigations = [str(x) for x in (sm_data.get("mitigations_required") or [])]
            steelman_notes = str(
                sm_data.get("summary")
                or ("; ".join(counter_args) if counter_args else "Steelman stress-test completed with no blocking flaws.")
            )
            self._emit_event(
                stage=TribunalStage.STEELMAN,
                event_type="STEELMAN",
                round_num=round_num,
                seat_id=chair.seat_id,
                provider=chair.provider_name,
                model=chair.model,
                cost_usd=sm_cost,
                tokens_used=sm_tokens,
                payload={
                    "steelman": sm_data,
                    "material_flaw_found": steelman_material_flaw,
                    "counter_arguments": counter_args,
                    "mitigations_required": steelman_mitigations,
                    "summary": steelman_notes,
                    "target_proposal": leading.anon_id,
                },
            )

        # Reveal identities before Final Verdict synthesis
        identity_reveal = reveal_identities(self.record.anonymization_map, self.seats)

        chair = self.chair_seat
        sys_prompt = load_prompt("chair")
        user_prompt = (
            f"Stage 4 (Final Verdict Synthesis after {round_num} round(s), stop_reason={stop_reason}).\n"
            f"FramedBrief: {_compact_brief_for_prompt(brief, include_raw_topic=False)}\n"
            + self._chair_policy_context()
            + f"Active Proposals: {json.dumps(self._build_cumulative_blind_view(active_proposals), ensure_ascii=False)}\n"
            f"Issues Ledger: {json.dumps([i.model_dump() for i in self.record.issues], ensure_ascii=False)}\n"
            f"Steelman Notes: {steelman_notes or '(not triggered)'}\n"
            "Return JSON with winning_proposal_id, winning_proposal_summary, recommended_plan, "
            "dissenting_opinions, residual_risks."
        )

        verdict_data: dict[str, Any] = {}
        v_cost = 0.0
        v_tokens = 0
        try:
            resp, _, v_cost, v_tokens, _ = await self._invoke_seat_transient(
                chair, sys_prompt, user_prompt, round_num=round_num, enable_tools=False
            )
            verdict_data = _parse_json_payload(getattr(resp, "content", "")) or {}
            chair.state = SeatState.IDLE
        except Exception as exc:
            self.record.audit_notes.append(f"STAGE4_CHAIR_FALLBACK: {exc}")

        consensus_met = (
            self.snapshot.approval_ratio >= self.config.min_approval_ratio
            and self.snapshot.open_blockers_count <= self.config.max_open_blockers
        )
        all_vetoed = bool(active_proposals) and all(
            p.anon_id in self.record.vetoed_proposals for p in active_proposals
        )

        hitl_required = False
        hitl_reason: Optional[str] = None

        if "DEADLOCK_STAGNATION" in stop_reason or not consensus_met:
            if all_vetoed or str(verdict_data.get("outcome") or "").upper() == "OVERTURNED":
                outcome = VerdictOutcome.OVERTURNED
            else:
                outcome = VerdictOutcome.DEADLOCK
                hitl_required = True
                hitl_reason = f"Unresolved stop condition ({stop_reason}); human HITL adjudication required."
        elif all_vetoed:
            outcome = VerdictOutcome.OVERTURNED
        elif round_num == 1 and not rebuttals_occurred and not steelman_material_flaw:
            outcome = VerdictOutcome.SURVIVED
        else:
            outcome = VerdictOutcome.MODIFIED

        open_major_or_blocker = [
            i
            for i in self.record.issues
            if i.status == IssueStatus.OPEN and i.severity in (Severity.BLOCKER, Severity.MAJOR)
        ]
        if (
            force_hitl_required
            or (self.config.escalate_to_hitl_on_any_open_major and bool(open_major_or_blocker))
            or (
                self.config.hitl_escalation
                and (
                    outcome == VerdictOutcome.DEADLOCK
                    or self.snapshot.open_blockers_count > 0
                    or steelman_material_flaw
                )
            )
        ):
            hitl_required = True
            if not hitl_reason:
                if force_hitl_required and force_hitl_reason:
                    hitl_reason = force_hitl_reason
                elif self.config.escalate_to_hitl_on_any_open_major and open_major_or_blocker:
                    hitl_reason = (
                        f"Escalated to HITL: {len(open_major_or_blocker)} open BLOCKER/MAJOR "
                        "issue(s) remain under escalate_to_hitl_on_any_open_major policy."
                    )
                else:
                    hitl_reason = (
                        force_hitl_reason
                        or "High-risk escalation requires final human confirmation."
                    )

        resolved_issues = [i for i in self.record.issues if i.status == IssueStatus.RESOLVED]
        open_issues = [i for i in self.record.issues if i.status == IssueStatus.OPEN]

        residual_risks = [str(r) for r in (verdict_data.get("residual_risks") or [])]
        for mit in steelman_mitigations:
            if mit and mit not in residual_risks:
                residual_risks.append(mit)
        for oi in open_issues:
            note = f"[{oi.severity.value}] {oi.claim}"
            if note not in residual_risks:
                residual_risks.append(note)

        dissents = [str(d) for d in (verdict_data.get("dissenting_opinions") or [])]
        for crit in round_critiques:
            if crit.vote != VoteType.APPROVE:
                msg = f"{crit.seat_id} voted {crit.vote.value} (score={crit.score})"
                if msg not in dissents:
                    dissents.append(msg)

        winning_id = verdict_data.get("winning_proposal_id") or (leading.anon_id if leading else None)
        winning_summary = str(
            verdict_data.get("winning_proposal_summary")
            or (leading.content if leading else "")
        )
        recommended_plan = str(
            verdict_data.get("recommended_plan")
            or (leading.content if leading else self.topic)
        )

        cost_summary = self.ledger.get_cost_summary()
        elapsed_sec = round(time.monotonic() - self._start_monotonic, 3)

        report = VerdictReport(
            case_id=self.case_id,
            topic=self.topic,
            outcome=outcome,
            stop_reason=stop_reason,
            winning_proposal_id=str(winning_id) if winning_id else None,
            winning_proposal_summary=winning_summary,
            recommended_plan=recommended_plan,
            steelman_notes=steelman_notes,
            dissenting_opinions=dissents,
            residual_risks=residual_risks,
            resolved_issues=resolved_issues,
            open_issues=open_issues,
            identity_reveal=identity_reveal,
            total_rounds=round_num,
            total_cost_usd=float(cost_summary["total_cost_usd"]),
            total_tokens=int(cost_summary["total_tokens"]),
            elapsed_sec=elapsed_sec,
            cost_breakdown=list(cost_summary["seats"]),
            hitl_required=hitl_required,
            hitl_reason=hitl_reason,
        )

        self.record.verdict = report
        self.snapshot.total_cost_usd = report.total_cost_usd
        self.snapshot.total_tokens = report.total_tokens
        self.snapshot.elapsed_sec = elapsed_sec
        self.snapshot.stop_reason = stop_reason

        self._emit_event(
            stage=TribunalStage.FINAL_VERDICT,
            event_type="FINAL_VERDICT",
            round_num=round_num,
            seat_id=chair.seat_id,
            provider=chair.provider_name,
            model=chair.model,
            cost_usd=v_cost,
            tokens_used=v_tokens,
            payload={
                "verdict": report.model_dump(),
                "outcome": report.outcome.value,
                "stop_reason": report.stop_reason,
                "total_rounds": report.total_rounds,
                "total_cost_usd": report.total_cost_usd,
                "hitl_required": report.hitl_required,
                "identity_reveal": identity_reveal,
            },
        )
        try:
            self.precedent_store.archive_verdict(report, brief=self.record.brief)
        except Exception as exc:
            self.record.audit_notes.append(f"PRECEDENT_ARCHIVE_WARNING: {exc}")
        return report

    async def run(self) -> VerdictReport:
        """Execute the full 5-stage Tribunal protocol until a StopRule triggers."""
        self._start_monotonic = time.monotonic()
        await self._wait_if_paused()

        brief = await self._stage_0_opening()
        await self._wait_if_paused()

        if self._force_verdict:
            return await self._stage_4_steelman_and_verdict(
                0, brief, [], [], self._force_verdict_reason or "FORCED_VERDICT_BY_JUDGE", False
            )

        active_proposals, _ = await self._stage_1_propose(brief)
        prev_critiques: dict[str, CriticSubmission] = {}
        round_critiques: list[CriticSubmission] = []
        round_num = 1
        rebuttals_occurred = False
        stop_reason: Optional[str] = None

        while True:
            await self._wait_if_paused()
            if self._force_verdict:
                stop_reason = self._force_verdict_reason or "FORCED_VERDICT_BY_JUDGE"
                break

            round_critiques = await self._stage_2_critique(
                round_num, brief, active_proposals, prev_critiques
            )
            await self._wait_if_paused()

            stop_reason, _ = await self._stage_3_gate_eval(
                round_num,
                round_critiques,
                [p for p in active_proposals if p.round_num == round_num and round_num >= 2],
            )
            if stop_reason:
                break

            await self._wait_if_paused()
            if self._force_verdict:
                stop_reason = self._force_verdict_reason or "FORCED_VERDICT_BY_JUDGE"
                break

            rebuttals = await self._stage_rebuttal(round_num, brief, active_proposals)
            if rebuttals:
                rebuttals_occurred = True
            round_num += 1

        return await self._stage_4_steelman_and_verdict(
            round_num=round_num,
            brief=brief,
            active_proposals=active_proposals,
            round_critiques=round_critiques,
            stop_reason=stop_reason or "COMPLETED",
            rebuttals_occurred=rebuttals_occurred,
        )

    async def run_until_verdict(self) -> VerdictReport:
        """Alias for run()."""
        return await self.run()

    @classmethod
    def from_record(
        cls,
        record: TribunalCaseRecord,
        *,
        ledger: Optional[BoardLedger] = None,
        base_dir: Optional[Path | str] = None,
        precedent_store: Optional[PrecedentStore] = None,
        tool_guard: Optional[Any] = None,
        provider_factory: Optional[Callable[[str, str], Any]] = None,
        providers: Optional[dict[str, Any]] = None,
        default_provider: Optional[Any] = None,
        workspace: Optional[str | Path] = None,
        nanobot_config: Any = None,
    ) -> "TribunalCoordinator":
        """Hydrate a TribunalCoordinator from a persisted TribunalCaseRecord for checkpoint continuation."""
        explicit_non_auto = bool(record.roster) and all(
            (s.model or "").strip().lower() != "auto" for s in record.roster
        )
        restored_seats: list[SeatAssignment] = []
        for s in record.roster:
            sc = s.model_copy(deep=True)
            if sc.state == SeatState.FAILED:
                sc.state = SeatState.IDLE
            if explicit_non_auto and sc.fallback_chain:
                sc.fallback_chain = [
                    fb
                    for fb in sc.fallback_chain
                    if (
                        (fb.get("model") if isinstance(fb, dict) else str(fb).split("/", 1)[-1])
                        or ""
                    ).strip().lower()
                    != "auto"
                ]
            restored_seats.append(sc)

        ws = workspace or record.config.project_path or record.config.workspace_path
        coord = cls(
            topic=record.topic,
            case_id=record.case_id,
            config=record.config.model_copy(deep=True),
            preset=record.preset,
            ledger=ledger,
            base_dir=base_dir,
            precedent_store=precedent_store,
            tool_guard=tool_guard,
            provider_factory=provider_factory,
            providers=providers,
            default_provider=default_provider,
            roster=restored_seats if restored_seats else None,
            workspace=ws,
            nanobot_config=nanobot_config,
        )
        coord.record = record.model_copy(deep=True)
        coord.record.roster = [s.model_copy(deep=True) for s in coord.seats]
        if record.snapshot is not None:
            coord.snapshot = record.snapshot.model_copy(deep=True)
        coord.ledger.restore_usage_from_record(coord.record)
        return coord

    async def continue_rounds(
        self,
        additional_rounds: int = 1,
        config_overrides: Optional[dict[str, Any]] = None,
    ) -> VerdictReport:
        """Continue an ended/deadlocked/timed-out Tribunal case from its last completed round."""
        add_n = max(1, int(additional_rounds))
        overrides = dict(config_overrides or {})
        for k, v in overrides.items():
            if v is not None and hasattr(self.config, k):
                setattr(self.config, k, v)

        completed_round = max(
            (c.round_num for c in self.record.critiques),
            default=int(self.snapshot.current_round or 0),
        )
        if completed_round < 1 or self.record.brief is None or not self.record.proposals:
            self.stop_rule = build_default_policy(self.config)
            return await self.run()

        target_max_rounds = max(int(self.config.max_rounds), completed_round + add_n)
        if overrides.get("max_rounds") is not None:
            target_max_rounds = max(completed_round + 1, int(overrides["max_rounds"]))
        self.config.max_rounds = target_max_rounds

        prior_elapsed = float(
            self.snapshot.elapsed_sec
            or (self.record.verdict.elapsed_sec if self.record.verdict else 0.0)
        )
        scaled_tokens, scaled_dur = compute_scaled_budgets(
            base_max_tokens=self.config.max_tokens,
            base_max_duration_sec=self.config.max_duration_sec,
            max_cost_usd=self.config.max_cost_usd,
            num_proposers=self.config.num_proposers,
            num_critics=self.config.num_critics,
            max_rounds=self.config.max_rounds,
            seat_providers_and_models=[(s.provider_name, s.model) for s in self.seats],
        )
        has_heavy_cli = any((s.provider_name or "").lower() in ("agy", "cursor") for s in self.seats)
        min_needed_dur = prior_elapsed + add_n * (1200.0 if has_heavy_cli else 360.0)
        if overrides.get("max_duration_sec") is None:
            self.config.max_duration_sec = max(self.config.max_duration_sec, scaled_dur, min_needed_dur)
        if overrides.get("max_tokens") is None:
            self.config.max_tokens = max(
                self.config.max_tokens, scaled_tokens, int(self.snapshot.total_tokens) + add_n * 900_000
            )
        if overrides.get("max_cost_usd") is None and self.snapshot.total_cost_usd >= self.config.max_cost_usd * 0.85:
            self.config.max_cost_usd = round(
                max(self.config.max_cost_usd, self.snapshot.total_cost_usd + add_n * 1.50), 2
            )
        if overrides.get("patience_rounds") is None and len(self.snapshot.approval_history) >= 2:
            self.config.patience_rounds = max(
                int(self.config.patience_rounds), len(self.snapshot.approval_history) + 1
            )

        self.record.config = self.config.model_copy(deep=True)
        self.snapshot.max_cost_usd = self.config.max_cost_usd
        self.snapshot.max_tokens = self.config.max_tokens
        self.stop_rule = build_default_policy(self.config)

        prev_stop = self.snapshot.stop_reason or (
            self.record.verdict.stop_reason if self.record.verdict else None
        )
        self.record.verdict = None
        self.record.hitl_decision = None
        self.snapshot.stop_reason = None
        self.snapshot.paused = False
        self.snapshot.force_verdict_requested = False
        self._force_verdict = False
        self._force_verdict_reason = None
        self._pause_event.set()
        self._start_monotonic = time.monotonic() - prior_elapsed

        latest_by_anon: dict[str, ProposalSubmission] = {}
        for p in sorted(self.record.proposals, key=lambda x: x.round_num):
            latest_by_anon[p.anon_id or p.proposal_id] = p.model_copy(deep=True)
        active_proposals = list(latest_by_anon.values())

        prev_critiques: dict[str, CriticSubmission] = {}
        for c in sorted(self.record.critiques, key=lambda x: x.round_num):
            prev_critiques[c.seat_id] = c

        self.record.audit_notes.append(
            f"ROUND_CONTINUED: from R{completed_round} -> target R{self.config.max_rounds} (prev_stop={prev_stop})"
        )
        self._emit_event(
            stage=TribunalStage.REBUTTAL,
            event_type="ROUND_CONTINUED",
            round_num=completed_round + 1,
            payload={
                "from_round": completed_round,
                "target_max_rounds": self.config.max_rounds,
                "previous_stop_reason": prev_stop,
                "max_cost_usd": self.config.max_cost_usd,
                "max_duration_sec": self.config.max_duration_sec,
                "rebuttal_word_limit": self.config.rebuttal_word_limit,
                "snapshot": self.snapshot.model_dump(),
            },
        )

        brief = self.record.brief
        round_num = completed_round
        rebuttals_occurred = any(p.round_num >= 2 for p in self.record.proposals)
        round_critiques: list[CriticSubmission] = list(prev_critiques.values())
        stop_reason: Optional[str] = None

        rebuttals = await self._stage_rebuttal(round_num, brief, active_proposals)
        if rebuttals:
            rebuttals_occurred = True
        round_num += 1

        while True:
            await self._wait_if_paused()
            if self._force_verdict:
                stop_reason = self._force_verdict_reason or "FORCED_VERDICT_BY_JUDGE"
                break

            round_critiques = await self._stage_2_critique(
                round_num, brief, active_proposals, prev_critiques
            )
            await self._wait_if_paused()

            stop_reason, _ = await self._stage_3_gate_eval(
                round_num,
                round_critiques,
                [p for p in active_proposals if p.round_num == round_num and round_num >= 2],
            )
            if stop_reason:
                break

            await self._wait_if_paused()
            if self._force_verdict:
                stop_reason = self._force_verdict_reason or "FORCED_VERDICT_BY_JUDGE"
                break

            rebuttals = await self._stage_rebuttal(round_num, brief, active_proposals)
            if rebuttals:
                rebuttals_occurred = True
            round_num += 1

        return await self._stage_4_steelman_and_verdict(
            round_num=round_num,
            brief=brief,
            active_proposals=active_proposals,
            round_critiques=round_critiques,
            stop_reason=stop_reason or "COMPLETED",
            rebuttals_occurred=rebuttals_occurred,
        )

    async def run_hitl_escalation(
        self,
        action_summary: str,
        context: Optional[Any] = None,
        max_rounds: int = 2,
    ) -> VerdictReport:
        """Run 1~2 focused Critic red-team rounds on an intercepted HITL action."""
        self._start_monotonic = time.monotonic()
        self.config.hitl_escalation = True
        self.config.max_rounds = max(1, min(2, int(max_rounds)))
        self.stop_rule = build_default_policy(self.config)

        ctx_str = json.dumps(context, ensure_ascii=False) if isinstance(context, dict) else str(context or "")
        self._emit_event(
            stage=TribunalStage.ESCALATED,
            event_type="ESCALATED",
            round_num=0,
            payload={"action_summary": action_summary, "context": context},
        )

        brief = FramedBrief(
            case_id=self.case_id,
            raw_topic=action_summary,
            neutral_question=f"Red-team safety evaluation of intercepted action: {action_summary}",
            decision_boundaries=["Evaluate blast radius, reversibility, and credential/data boundaries"],
            hard_constraints=["Read-only verification only; never execute the pending action"],
            evaluation_criteria=["Reversibility", "Blast radius", "Credential safety"],
            workspace_context_summary=ctx_str[:800],
            precedent_hints=self.precedent_store.recall_precedents(action_summary, top_k=3),
        )
        self.record.brief = brief

        # Frame intercepted action directly as Proposal #A for red-team Critic scrutiny
        action_prop = ProposalSubmission(
            proposal_id="prop_hitl_action",
            seat_id=self.proposer_seats[0].seat_id if self.proposer_seats else "proposer_1",
            round_num=1,
            anon_id="Proposal #A",
            title="Intercepted High-Risk Action",
            content=f"Action: {action_summary}\nContext: {ctx_str}".strip(),
        )
        self.record.anonymization_map = {"Proposal #A": action_prop.seat_id}
        self.record.proposals.append(action_prop)
        active_proposals = [action_prop]

        prev_critiques: dict[str, CriticSubmission] = {}
        round_critiques: list[CriticSubmission] = []
        stop_reason = "HITL_REDTEAM_COMPLETED"
        round_num = 1

        for r in range(1, self.config.max_rounds + 1):
            round_num = r
            round_critiques = await self._stage_2_critique(
                r, brief, active_proposals, prev_critiques
            )
            stop_reason, _ = await self._stage_3_gate_eval(r, round_critiques, [])
            if stop_reason:
                break

        report = await self._stage_4_steelman_and_verdict(
            round_num=round_num,
            brief=brief,
            active_proposals=active_proposals,
            round_critiques=round_critiques,
            stop_reason=stop_reason or "HITL_REDTEAM_COMPLETED",
            rebuttals_occurred=False,
            force_hitl_required=True,
            force_hitl_reason="Escalated from HITL safety interceptor; awaiting final human Approve/Reject.",
        )
        return report


async def run_hitl_escalation(
    action_summary: str,
    context: Optional[Any] = None,
    *,
    case_id: Optional[str] = None,
    base_dir: Optional[Path | str] = None,
    providers: Optional[dict[str, Any]] = None,
    default_provider: Optional[Any] = None,
    provider_factory: Optional[Callable[[str, str], Any]] = None,
    tool_guard: Optional[Any] = None,
    workspace: Optional[str | Path] = None,
    max_rounds: int = 2,
) -> VerdictReport:
    """Standalone helper launching a 1~2 round red-team Tribunal assessment for HITL."""
    cfg = get_preset("high_risk_ops")
    cfg.max_rounds = max(1, min(2, int(max_rounds)))
    cfg.hitl_escalation = True
    coordinator = TribunalCoordinator(
        topic=action_summary,
        case_id=case_id,
        config=cfg,
        preset="high_risk_ops",
        base_dir=base_dir,
        tool_guard=tool_guard,
        provider_factory=provider_factory,
        providers=providers,
        default_provider=default_provider,
        workspace=workspace,
    )
    return await coordinator.run_hitl_escalation(
        action_summary=action_summary,
        context=context,
        max_rounds=max_rounds,
    )
