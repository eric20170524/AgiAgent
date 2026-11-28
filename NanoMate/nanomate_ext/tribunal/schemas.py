"""Pydantic v2 contracts, enums, and word-count utilities for NanoMate Tribunal."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, model_validator

MAX_WORDS_ROUND_1 = 350
MAX_WORDS_REBUTTAL = 150

_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_NON_CJK_WORD_RE = re.compile(r"[A-Za-z0-9_'-]+")


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO8601 Z format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def word_limit_for_round(round_num: int) -> int:
    """Return strict word-count cap for a given round (350 for R1, 150 for R2+)."""
    return MAX_WORDS_ROUND_1 if round_num <= 1 else MAX_WORDS_REBUTTAL


def count_words(text: str) -> int:
    """Count words for English/mixed text (whitespace tokens, plus CJK char count)."""
    if not text or not text.strip():
        return 0
    if _CJK_CHAR_RE.search(text):
        cjk_count = len(_CJK_CHAR_RE.findall(text))
        stripped = _CJK_CHAR_RE.sub(" ", text)
        latin_count = len(_NON_CJK_WORD_RE.findall(stripped))
        return cjk_count + latin_count
    return len(text.split())


def within_word_limit(
    text: str,
    round_num: int = 1,
    max_words: int | None = None,
) -> bool:
    """Check whether text satisfies the round's word limit."""
    limit = max_words if max_words is not None else word_limit_for_round(round_num)
    return count_words(text) <= limit


def truncate_to_word_limit(text: str, max_words: int) -> str:
    """Truncate text to at most max_words words/tokens while preserving readability."""
    if max_words <= 0 or not text:
        return ""
    if count_words(text) <= max_words:
        return text
    if _CJK_CHAR_RE.search(text):
        tokens = re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9_'-]+|\s+|[^\s\w]", text)
        out: list[str] = []
        counted = 0
        for tok in tokens:
            is_word = bool(_CJK_CHAR_RE.match(tok) or _NON_CJK_WORD_RE.match(tok))
            if is_word and counted >= max_words:
                break
            out.append(tok)
            if is_word:
                counted += 1
        return "".join(out).rstrip() + "…"
    words = text.split()
    return " ".join(words[:max_words]) + "…"


def enforce_word_limit(
    text: str,
    round_num: int = 1,
    max_words: int | None = None,
) -> tuple[str, int, bool]:
    """Enforce round word limit, returning (text, final_word_count, was_truncated)."""
    limit = max_words if max_words is not None else word_limit_for_round(round_num)
    current = count_words(text)
    if current <= limit:
        return text, current, False
    truncated = truncate_to_word_limit(text, limit)
    return truncated, count_words(truncated), True


class VoteType(str, Enum):
    """Critic vote options."""

    APPROVE = "APPROVE"
    CONDITIONAL = "CONDITIONAL"
    REJECT = "REJECT"


class Severity(str, Enum):
    """Critique issue severity levels."""

    BLOCKER = "BLOCKER"
    MAJOR = "MAJOR"
    MINOR = "MINOR"


class IssueStatus(str, Enum):
    """Lifecycle status of an issue in the Chair's ledger."""

    OPEN = "OPEN"
    RESOLVED = "RESOLVED"
    INVALIDATED = "INVALIDATED"


class VerdictOutcome(str, Enum):
    """Final Tribunal verdict classification."""

    SURVIVED = "SURVIVED"
    MODIFIED = "MODIFIED"
    OVERTURNED = "OVERTURNED"
    DEADLOCK = "DEADLOCK"


class SeatRole(str, Enum):
    """Participant roles in the Tribunal."""

    CHAIR = "CHAIR"
    PROPOSER = "PROPOSER"
    CRITIC = "CRITIC"


class TribunalStage(str, Enum):
    """State machine stages of a Tribunal case."""

    OPENING = "OPENING"
    PROPOSAL = "PROPOSAL"
    CRITIQUE = "CRITIQUE"
    GATE_EVAL = "GATE_EVAL"
    REBUTTAL = "REBUTTAL"
    STEELMAN = "STEELMAN"
    FINAL_VERDICT = "FINAL_VERDICT"
    PAUSED = "PAUSED"
    ESCALATED = "ESCALATED"


class SeatState(str, Enum):
    """Runtime execution state of an assigned seat."""

    IDLE = "IDLE"
    THINKING = "THINKING"
    VOTED = "VOTED"
    FAILED = "FAILED"
    DEFECTED = "DEFECTED"


class CritiqueIssue(BaseModel):
    """An individual issue raised by a Critic against an anonymized proposal."""

    issue_id: str
    target_proposal: str = Field(description="Anonymized proposal label, e.g. Proposal #A")
    severity: Severity
    claim: str
    evidence: str = Field(
        default="",
        description="Read-only evidence (file/line, config key, or reasoning chain)",
    )
    status: IssueStatus = IssueStatus.OPEN
    round_raised: int = 1
    raised_by: list[str] = Field(default_factory=list)
    resolution_note: Optional[str] = None
    resolved_in_round: Optional[int] = None


class ProposalSubmission(BaseModel):
    """A proposal or rebuttal submitted by a Proposer seat."""

    proposal_id: str = ""
    seat_id: str
    round_num: int = 1
    anon_id: Optional[str] = None
    title: str = ""
    content: str
    patch_notes: list[Union[str, dict[str, Any]]] = Field(default_factory=list)
    defected_to: Optional[str] = None
    evidence_refs: list[str] = Field(default_factory=list)
    word_count: int = 0
    reasoning: Optional[str] = None
    cost_usd: float = 0.0
    tokens_used: int = 0
    latency_ms: float = 0.0

    @model_validator(mode="after")
    def _populate_word_count(self) -> "ProposalSubmission":
        if self.word_count <= 0 and self.content:
            self.word_count = count_words(self.content)
        return self


class CriticSubmission(BaseModel):
    """Structured Critic review with anti-sycophancy invariants."""

    seat_id: str
    round_num: int = 1
    vote: VoteType
    score: float = Field(ge=0.0, le=10.0)
    preferred_proposal: str = ""
    issues: list[CritiqueIssue] = Field(default_factory=list)
    vote_change_justification: Optional[str] = None
    reasoning: Optional[str] = None
    tool_evidence_logs: list[str] = Field(default_factory=list)
    cost_usd: float = 0.0
    tokens_used: int = 0
    latency_ms: float = 0.0
    previous_vote: Optional[VoteType] = Field(default=None, exclude=True)
    previous_had_blocker: bool = Field(default=False, exclude=True)

    @model_validator(mode="after")
    def _enforce_anti_sycophancy(self, info: ValidationInfo) -> "CriticSubmission":
        for issue in self.issues:
            if issue.severity == Severity.BLOCKER and not (issue.evidence or "").strip():
                raise ValueError(
                    f"BLOCKER issue '{issue.issue_id}' must include non-empty evidence."
                )

        ctx = info.context if isinstance(info.context, dict) else {}
        prev_vote = self.previous_vote or ctx.get("previous_vote")
        prev_blocker = self.previous_had_blocker or bool(ctx.get("previous_had_blocker", False))
        if (prev_vote == VoteType.REJECT or prev_blocker) and self.vote == VoteType.APPROVE:
            if not (self.vote_change_justification or "").strip():
                raise ValueError(
                    "Changing vote from REJECT/BLOCKER to APPROVE requires non-empty "
                    "vote_change_justification."
                )
        return self

    def validate_transition(self, previous: Optional["CriticSubmission"]) -> None:
        """Validate anti-sycophancy transition against a prior round's submission."""
        if previous is None:
            return
        had_blocker = any(
            i.severity == Severity.BLOCKER and i.status != IssueStatus.INVALIDATED
            for i in previous.issues
        )
        if (previous.vote == VoteType.REJECT or had_blocker) and self.vote == VoteType.APPROVE:
            if not (self.vote_change_justification or "").strip():
                raise ValueError(
                    f"Seat '{self.seat_id}' changed from {previous.vote.value}/BLOCKER "
                    "to APPROVE without vote_change_justification."
                )


def validate_anti_sycophancy(
    submission: CriticSubmission,
    previous: Optional[CriticSubmission] = None,
) -> tuple[bool, list[str]]:
    """Audit a CriticSubmission against anti-sycophancy rules without throwing."""
    errors: list[str] = []
    for issue in submission.issues:
        if issue.severity == Severity.BLOCKER and not (issue.evidence or "").strip():
            errors.append(f"BLOCKER issue '{issue.issue_id}' lacks evidence")
    if previous is not None:
        try:
            submission.validate_transition(previous)
        except ValueError as exc:
            errors.append(str(exc))
    return len(errors) == 0, errors


class FramedBrief(BaseModel):
    """Unbiased Stage 0 framing produced by the Chair."""

    case_id: str
    raw_topic: str
    neutral_question: str
    decision_boundaries: list[str] = Field(default_factory=list)
    hard_constraints: list[str] = Field(default_factory=list)
    evaluation_criteria: list[str] = Field(default_factory=list)
    workspace_context_summary: str = ""
    precedent_hints: list[Union[dict[str, Any], str]] = Field(default_factory=list)


class SeatModelSpec(BaseModel):
    """Explicit provider/model override for a Tribunal role or individual seat."""

    provider_name: str
    model: str = ""
    family: Optional[str] = None


class PresetGroupSpec(BaseModel):
    """Category metadata for grouping Tribunal scenario presets."""

    group_id: str
    group_label: str
    group_label_en: str = ""


class CriticSeatSpec(BaseModel):
    """Scenario-specific persona, priority tier, and read-only tool spec for a Critic seat."""

    id: str
    label: str = ""
    persona: str = ""
    assigned_tier: Optional[str] = None
    tools: list[str] = Field(default_factory=list)


class HydratedRoutingConfig(BaseModel):
    """Multi-axis domain routing, priority stack, and threshold slots for scenario templates."""

    axis1_container: Optional[str] = None
    axis2_monetization: Optional[str] = None
    axis3_topology: Optional[str] = None
    priority_stack: list[str] = Field(default_factory=list)
    threshold_slots: dict[str, Any] = Field(default_factory=dict)


class WaiverRuleSpec(BaseModel):
    """Conditional waiver rule specifying compensations that downgrade REJECT to CONDITIONAL."""

    trigger: str
    required_compensations: list[str] = Field(default_factory=list)


class SeatAssignment(BaseModel):
    """Heterogeneous provider/model assignment for a single Tribunal seat."""

    seat_id: str
    role: SeatRole
    provider_name: str
    model: str
    family: str
    fallback_chain: list[Union[dict[str, str], str]] = Field(default_factory=list)
    weight: float = 1.0
    state: SeatState = SeatState.IDLE
    cost_usd: float = 0.0
    tokens_used: int = 0
    latency_ms: float = 0.0
    fallback_used: bool = False
    last_error: Optional[str] = None
    persona: Optional[str] = None
    assigned_tier: Optional[str] = None
    allowed_tools: list[str] = Field(default_factory=list)


class TribunalConfig(BaseModel):
    """Configuration controlling roster composition and deterministic stop policies."""

    preset: str = "default"
    group_id: str = "engineering_ops"
    ui_hint: str = ""
    chair_framing_prompt: str = ""
    blocker_redlines: list[str] = Field(default_factory=list)
    critic_seat_specs: list[CriticSeatSpec] = Field(default_factory=list)
    hydrated_routing: Optional[HydratedRoutingConfig] = None
    waiver_rules: list[WaiverRuleSpec] = Field(default_factory=list)
    num_proposers: int = Field(default=2, ge=1, le=4)
    num_critics: int = Field(default=2, ge=1, le=4)
    max_rounds: int = Field(default=3, ge=1, le=10)
    max_cost_usd: float = Field(default=0.50, gt=0.0)
    max_tokens: int = Field(default=600000, gt=0)
    max_duration_sec: float = Field(default=360.0, gt=0.0)
    language: str = Field(default="zh-CN")
    min_approval_ratio: float = Field(default=0.75, ge=0.0, le=1.0)
    max_open_blockers: int = Field(default=0, ge=0)
    patience_rounds: int = Field(default=2, ge=1)
    budget_warning_threshold: float = Field(default=0.80, gt=0.0, le=1.0)
    r1_word_limit: int = Field(default=MAX_WORDS_ROUND_1, ge=50)
    rebuttal_word_limit: int = Field(default=MAX_WORDS_REBUTTAL, ge=30)
    enable_fast_path: bool = True
    enable_steelman: bool = True
    enable_prescan: bool = True
    seat_weights: dict[str, float] = Field(default_factory=dict)
    project_path: Optional[str] = None
    workspace_path: Optional[str] = None
    role_overrides: dict[str, SeatModelSpec] = Field(default_factory=dict)
    seat_overrides: dict[str, SeatModelSpec] = Field(default_factory=dict)
    hitl_escalation: bool = False
    escalate_to_hitl_on_any_open_major: bool = False

    @model_validator(mode="after")
    def _sync_project_and_overrides(self) -> "TribunalConfig":
        clean_proj = (self.project_path or "").strip() or None
        clean_ws = (self.workspace_path or "").strip() or None
        resolved = clean_proj or clean_ws
        self.project_path = resolved
        self.workspace_path = resolved
        if self.role_overrides:
            self.role_overrides = {
                str(k).strip().lower(): v for k, v in self.role_overrides.items()
            }
        clean_lang = (self.language or "").strip()
        self.language = clean_lang or "zh-CN"
        return self


def build_language_directive(language: str = "zh-CN") -> str:
    """Return strict output-language enforcement instructions for Tribunal seats."""
    lang = (language or "zh-CN").strip() or "zh-CN"
    if lang.lower().startswith("zh"):
        return (
            f"[输出语言强约束 | Language Policy: {lang}]\n"
            "所有面向评审者的自然语言文本字段必须使用**简体中文**撰写（覆盖开庭定调、提案正文与标题、"
            "红队质询与争议问题账本 Issue Ledger 的 claim/evidence/resolution_note、反驳修订、反方压力测试、"
            "轮次摘要 round_summary 以及终审裁决的 winning_proposal_summary/recommended_plan/"
            "dissenting_opinions/residual_risks 等全部内容字段）。\n"
            "必须原样保留：JSON 键名、枚举标识（APPROVE / CONDITIONAL / REJECT / BLOCKER / MAJOR / MINOR / "
            "OPEN / RESOLVED / INVALIDATED / Proposal #A 等）、精确代码符号/函数名、配置键与文件路径。"
        )
    return (
        f"[Language Policy: {lang}]\n"
        f"Write all human-readable narrative fields (framing, proposals, critiques, Issue Ledger "
        f"claim/evidence/resolution_note, rebuttals, counter-checks, round summaries, and final verdict) in {lang}. "
        "Preserve exact JSON keys, enum tokens (APPROVE / CONDITIONAL / REJECT / BLOCKER / MAJOR / MINOR / "
        "OPEN / RESOLVED / INVALIDATED / Proposal #A), code identifiers, config keys, and file paths verbatim."
    )


_LOCAL_CLI_NAMES: frozenset[str] = frozenset({"agy", "cursor"})
_HEAVY_REASONING_MARKERS: tuple[str, ...] = (
    "xhigh",
    "-high",
    "-max",
    "thinking",
    "opus",
    "reasoner",
)


def compute_scaled_budgets(
    *,
    base_max_tokens: int,
    base_max_duration_sec: float,
    max_cost_usd: float,
    num_proposers: int,
    num_critics: int,
    max_rounds: int,
    seat_providers_and_models: Optional[list[tuple[str, str]]] = None,
) -> tuple[int, float]:
    """Scale default token and wall-clock caps to match cost cap, seats, rounds, and CLI reasoning tier.

    Keeps ``max_cost_usd`` as the true spend fuse while preventing multi-seat / multi-round
    read-only codebase reviews (especially local CLI high/xhigh models) from prematurely hitting
    a small static token or duration cap after Round 1.
    """
    total_seats = max(1, 1 + int(num_proposers) + int(num_critics))
    rounds = max(1, int(max_rounds))
    pairs = seat_providers_and_models or []
    has_cli = any((p or "").strip().lower() in _LOCAL_CLI_NAMES for p, _ in pairs)
    has_heavy_cli = any(
        (p or "").strip().lower() in _LOCAL_CLI_NAMES
        and any(m in (mod or "").strip().lower() for m in _HEAVY_REASONING_MARKERS)
        for p, mod in pairs
    )

    # At ~$1.0-$1.5 / 1M blended tokens, 1.2M tokens per USD ensures max_cost_usd fires first.
    cost_scaled_tokens = int(max(0.0, float(max_cost_usd)) * 1_200_000)
    per_seat_phase_tokens = 150_000 if has_cli else 60_000
    seat_round_tokens = total_seats * (rounds + 1) * per_seat_phase_tokens
    effective_tokens = max(int(base_max_tokens), cost_scaled_tokens, seat_round_tokens)

    if has_heavy_cli:
        # 3-round high/xhigh CLI reviews can take ~15-18 min/round -> 3600s for 3 rounds
        duration_floor = 420.0 + rounds * 1060.0
    elif has_cli:
        duration_floor = 300.0 + rounds * 420.0
    else:
        duration_floor = 120.0 + rounds * 90.0
    effective_duration = max(float(base_max_duration_sec), duration_floor)
    return effective_tokens, effective_duration


class TribunalStateSnapshot(BaseModel):
    """Deterministic state snapshot evaluated by StopRule operators."""

    case_id: str
    stage: TribunalStage = TribunalStage.OPENING
    current_round: int = 0
    total_cost_usd: float = 0.0
    total_tokens: int = 0
    elapsed_sec: float = 0.0
    approval_ratio: float = 0.0
    open_blockers_count: int = 0
    approval_history: list[float] = Field(default_factory=list)
    blocker_history: list[int] = Field(default_factory=list)
    budget_warning: bool = False
    max_cost_usd: float = 0.50
    max_tokens: int = 600000
    paused: bool = False
    force_verdict_requested: bool = False
    stop_reason: Optional[str] = None


class VerdictReport(BaseModel):
    """Final Stage 4 Tribunal verdict report with identity reveal and cost bill."""

    case_id: str
    topic: str = ""
    outcome: VerdictOutcome
    stop_reason: str
    winning_proposal_id: Optional[str] = None
    winning_proposal_summary: str = ""
    recommended_plan: str = ""
    steelman_notes: Optional[str] = None
    dissenting_opinions: list[str] = Field(default_factory=list)
    residual_risks: list[str] = Field(default_factory=list)
    resolved_issues: list[CritiqueIssue] = Field(default_factory=list)
    open_issues: list[CritiqueIssue] = Field(default_factory=list)
    identity_reveal: dict[str, dict[str, Any]] = Field(default_factory=dict)
    total_rounds: int = 0
    total_cost_usd: float = 0.0
    total_tokens: int = 0
    elapsed_sec: float = 0.0
    cost_breakdown: list[dict[str, Any]] = Field(default_factory=list)
    hitl_required: bool = False
    hitl_reason: Optional[str] = None
    created_at: str = Field(default_factory=utc_now_iso)


class TribunalCaseRecord(BaseModel):
    """Full persisted Tribunal case state."""

    case_id: str
    topic: str
    preset: str = "default"
    stage: TribunalStage = TribunalStage.OPENING
    config: TribunalConfig = Field(default_factory=TribunalConfig)
    brief: Optional[FramedBrief] = None
    roster: list[SeatAssignment] = Field(default_factory=list)
    anonymization_map: dict[str, str] = Field(default_factory=dict)
    proposals: list[ProposalSubmission] = Field(default_factory=list)
    critiques: list[CriticSubmission] = Field(default_factory=list)
    issues: list[CritiqueIssue] = Field(default_factory=list)
    snapshot: Optional[TribunalStateSnapshot] = None
    verdict: Optional[VerdictReport] = None
    judge_interventions: list[dict[str, Any]] = Field(default_factory=list)
    vetoed_proposals: list[str] = Field(default_factory=list)
    hitl_decision: Optional[dict[str, Any]] = None
    audit_notes: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)

    @model_validator(mode="after")
    def _sync_preset_with_config(self) -> "TribunalCaseRecord":
        if self.preset == "default" and self.config.preset != "default":
            self.preset = self.config.preset
        return self


class BoardEvent(BaseModel):
    """Append-only event persisted in board.jsonl and streamed via SSE."""

    model_config = ConfigDict(extra="allow")

    seq: int
    ts: str = Field(default_factory=utc_now_iso)
    case_id: str
    stage: TribunalStage
    event_type: str = ""
    round: Optional[int] = None
    seat_id: Optional[str] = None
    anon_id: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    cost_usd: float = 0.0
    tokens_used: int = 0
    payload: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _default_event_type(self) -> "BoardEvent":
        if not self.event_type:
            self.event_type = self.stage.value
        return self
