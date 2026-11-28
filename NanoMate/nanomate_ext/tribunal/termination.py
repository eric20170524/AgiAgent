"""Composable deterministic termination algebra for NanoMate Tribunal."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import Optional, Union

from nanomate_ext.tribunal.schemas import TribunalConfig, TribunalStateSnapshot


class StopRule(ABC):
    """Abstract base class for composable deterministic stopping rules."""

    @abstractmethod
    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        """Evaluate state; return non-empty reason string to stop, else None."""
        raise NotImplementedError

    def __or__(self, other: "StopRule") -> "AnyStopRule":
        rules: list[StopRule] = []
        for item in (self, other):
            if isinstance(item, AnyStopRule):
                rules.extend(item.rules)
            else:
                rules.append(item)
        return AnyStopRule(rules)

    def __and__(self, other: "StopRule") -> "AllStopRule":
        rules: list[StopRule] = []
        for item in (self, other):
            if isinstance(item, AllStopRule):
                rules.extend(item.rules)
            else:
                rules.append(item)
        return AllStopRule(rules)


class AnyStopRule(StopRule):
    """Logical OR combinator: stops when any child rule triggers."""

    def __init__(
        self,
        rules: Union[Sequence[StopRule], StopRule],
        *more_rules: StopRule,
    ) -> None:
        if isinstance(rules, StopRule):
            self.rules: list[StopRule] = [rules, *more_rules]
        else:
            self.rules = [*rules, *more_rules]

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        for rule in self.rules:
            reason = rule.check(state)
            if reason:
                return reason
        return None


class AllStopRule(StopRule):
    """Logical AND combinator: stops only when all child rules trigger."""

    def __init__(
        self,
        rules: Union[Sequence[StopRule], StopRule],
        *more_rules: StopRule,
    ) -> None:
        if isinstance(rules, StopRule):
            self.rules: list[StopRule] = [rules, *more_rules]
        else:
            self.rules = [*rules, *more_rules]

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        if not self.rules:
            return None
        reasons: list[str] = []
        for rule in self.rules:
            reason = rule.check(state)
            if not reason:
                return None
            reasons.append(reason)
        return " & ".join(reasons)


class MaxRoundsStop(StopRule):
    """Hard circuit breaker triggered when current_round reaches max_rounds."""

    def __init__(self, max_rounds: int = 3) -> None:
        self.max_rounds = max(1, int(max_rounds))

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        if state.current_round >= self.max_rounds:
            return f"MAX_ROUNDS_REACHED({state.current_round}/{self.max_rounds})"
        return None


class BudgetCapStop(StopRule):
    """Hard circuit breaker enforcing USD cost and token budget caps."""

    def __init__(
        self,
        max_cost_usd: float = 0.50,
        max_tokens: Optional[int] = 80000,
    ) -> None:
        self.max_cost_usd = float(max_cost_usd)
        self.max_tokens = int(max_tokens) if max_tokens is not None else None

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        if self.max_cost_usd > 0 and state.total_cost_usd >= self.max_cost_usd:
            return (
                f"BUDGET_CAP_REACHED(${state.total_cost_usd:.4f}/${self.max_cost_usd:.4f})"
            )
        if self.max_tokens is not None and self.max_tokens > 0:
            if state.total_tokens >= self.max_tokens:
                return f"TOKEN_CAP_REACHED({state.total_tokens}/{self.max_tokens})"
        return None


def is_budget_warning(
    state: TribunalStateSnapshot,
    threshold: float = 0.8,
    max_cost_usd: Optional[float] = None,
    max_tokens: Optional[int] = None,
) -> bool:
    """Return True when cumulative cost or tokens reach threshold (default 80%) of cap."""
    cost_cap = max_cost_usd if max_cost_usd is not None else state.max_cost_usd
    token_cap = max_tokens if max_tokens is not None else state.max_tokens
    if cost_cap > 0 and state.total_cost_usd >= cost_cap * threshold:
        return True
    if token_cap > 0 and state.total_tokens >= token_cap * threshold:
        return True
    return False


class WallClockTimeout(StopRule):
    """Hard circuit breaker triggered when elapsed duration meets or exceeds limit."""

    def __init__(self, max_duration_sec: float = 180.0) -> None:
        self.max_duration_sec = float(max_duration_sec)

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        if self.max_duration_sec > 0 and state.elapsed_sec >= self.max_duration_sec:
            return f"WALL_CLOCK_TIMEOUT({state.elapsed_sec:.1f}s/{self.max_duration_sec:.1f}s)"
        return None


class ApprovalRatioGate(StopRule):
    """Consensus gate requiring weighted critic approval ratio >= min_ratio."""

    def __init__(self, min_ratio: float = 0.75) -> None:
        self.min_ratio = float(min_ratio)

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        if state.approval_ratio >= self.min_ratio:
            return f"APPROVAL_RATIO_MET({state.approval_ratio:.0%}>={self.min_ratio:.0%})"
        return None


class ZeroBlockerGate(StopRule):
    """Consensus gate requiring open BLOCKER issues <= max_open_blockers (default 0)."""

    def __init__(self, max_open_blockers: int = 0) -> None:
        self.max_open_blockers = max(0, int(max_open_blockers))

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        if state.open_blockers_count <= self.max_open_blockers:
            return "ZERO_OPEN_BLOCKERS"
        return None


class DeltaStagnationStop(StopRule):
    """Stagnation breaker triggering DEADLOCK when approval and blockers stall."""

    def __init__(self, patience_rounds: int = 2) -> None:
        self.patience_rounds = max(2, int(patience_rounds))

    def check(self, state: TribunalStateSnapshot) -> Optional[str]:
        window = self.patience_rounds
        if len(state.approval_history) < window or len(state.blocker_history) < window:
            return None
        recent_approvals = state.approval_history[-window:]
        recent_blockers = state.blocker_history[-window:]
        for idx in range(1, window):
            if recent_approvals[idx] > recent_approvals[idx - 1]:
                return None
            if recent_blockers[idx] < recent_blockers[idx - 1]:
                return None
        return "DEADLOCK_STAGNATION_DETECTED"


def build_default_policy(config: Optional[TribunalConfig] = None) -> StopRule:
    """Assemble standard Tribunal policy: HardCircuitBreaker | ConsensusGate | Stagnation."""
    cfg = config or TribunalConfig()
    return (
        MaxRoundsStop(cfg.max_rounds)
        | BudgetCapStop(max_cost_usd=cfg.max_cost_usd, max_tokens=cfg.max_tokens)
        | WallClockTimeout(max_duration_sec=cfg.max_duration_sec)
        | (
            ApprovalRatioGate(cfg.min_approval_ratio)
            & ZeroBlockerGate(cfg.max_open_blockers)
        )
        | DeltaStagnationStop(patience_rounds=cfg.patience_rounds)
    )
