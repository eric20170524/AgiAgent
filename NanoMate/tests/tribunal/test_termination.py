"""Unit tests for composable algebraic Tribunal termination rules."""

from __future__ import annotations

import unittest

from nanomate_ext.tribunal.schemas import TribunalConfig, TribunalStateSnapshot
from nanomate_ext.tribunal.termination import (
    AllStopRule,
    AnyStopRule,
    ApprovalRatioGate,
    BudgetCapStop,
    DeltaStagnationStop,
    MaxRoundsStop,
    WallClockTimeout,
    ZeroBlockerGate,
    build_default_policy,
    is_budget_warning,
)


class TestTerminationAlgebra(unittest.TestCase):
    def _snap(self, **overrides) -> TribunalStateSnapshot:
        base = dict(
            case_id="case_term",
            current_round=1,
            total_cost_usd=0.05,
            total_tokens=2000,
            elapsed_sec=10.0,
            approval_ratio=0.5,
            open_blockers_count=1,
            approval_history=[0.5],
            blocker_history=[1],
            max_cost_usd=0.50,
            max_tokens=80000,
        )
        base.update(overrides)
        return TribunalStateSnapshot(**base)

    def test_or_and_and_combinators(self) -> None:
        rule = MaxRoundsStop(3) | (ApprovalRatioGate(0.75) & ZeroBlockerGate())
        self.assertIsInstance(rule, AnyStopRule)

        # Round 1, approval 0.80, but 1 open blocker -> AND gate does NOT fire
        self.assertIsNone(rule.check(self._snap(current_round=1, approval_ratio=0.80, open_blockers_count=1)))

        # Round 1, approval 0.60, 0 blockers -> approval too low
        self.assertIsNone(rule.check(self._snap(current_round=1, approval_ratio=0.60, open_blockers_count=0)))

        # Round 1, approval 0.80, 0 blockers -> AND gate fires
        reason = rule.check(self._snap(current_round=1, approval_ratio=0.80, open_blockers_count=0))
        self.assertIsNotNone(reason)
        self.assertIn("APPROVAL_RATIO_MET", reason)
        self.assertIn("ZERO_OPEN_BLOCKERS", reason)

        # Flattening associativity for | and &
        chained_or = MaxRoundsStop(3) | BudgetCapStop(0.5) | WallClockTimeout(60)
        self.assertEqual(len(chained_or.rules), 3)
        chained_and = ApprovalRatioGate(0.75) & ZeroBlockerGate() & MaxRoundsStop(2)
        self.assertIsInstance(chained_and, AllStopRule)
        self.assertEqual(len(chained_and.rules), 3)

    def test_max_rounds_stop(self) -> None:
        rule = MaxRoundsStop(max_rounds=3)
        self.assertIsNone(rule.check(self._snap(current_round=2)))
        reason = rule.check(self._snap(current_round=3))
        self.assertIsNotNone(reason)
        self.assertIn("MAX_ROUNDS_REACHED(3/3)", reason)

    def test_budget_cap_and_80_percent_warning(self) -> None:
        rule = BudgetCapStop(max_cost_usd=0.50, max_tokens=10000)
        low = self._snap(total_cost_usd=0.20, total_tokens=4000, max_cost_usd=0.50, max_tokens=10000)
        self.assertIsNone(rule.check(low))
        self.assertFalse(is_budget_warning(low, threshold=0.8))

        warn_cost = self._snap(total_cost_usd=0.40, total_tokens=4000, max_cost_usd=0.50, max_tokens=10000)
        self.assertIsNone(rule.check(warn_cost))
        self.assertTrue(is_budget_warning(warn_cost, threshold=0.8))

        warn_tok = self._snap(total_cost_usd=0.10, total_tokens=8000, max_cost_usd=0.50, max_tokens=10000)
        self.assertTrue(is_budget_warning(warn_tok, threshold=0.8))

        hit_cost = self._snap(total_cost_usd=0.50, total_tokens=4000)
        self.assertIn("BUDGET_CAP_REACHED", rule.check(hit_cost))

        hit_tok = self._snap(total_cost_usd=0.10, total_tokens=10000)
        self.assertIn("TOKEN_CAP_REACHED", rule.check(hit_tok))

    def test_wall_clock_timeout(self) -> None:
        rule = WallClockTimeout(max_duration_sec=180.0)
        self.assertIsNone(rule.check(self._snap(elapsed_sec=179.9)))
        reason = rule.check(self._snap(elapsed_sec=180.0))
        self.assertIsNotNone(reason)
        self.assertIn("WALL_CLOCK_TIMEOUT", reason)

    def test_delta_stagnation_stop(self) -> None:
        rule = DeltaStagnationStop(patience_rounds=2)
        # Single round -> cannot detect stagnation
        self.assertIsNone(rule.check(self._snap(approval_history=[0.5], blocker_history=[2])))

        # Approval improved -> no stagnation
        self.assertIsNone(rule.check(self._snap(approval_history=[0.25, 0.50], blocker_history=[2, 2])))

        # Blockers dropped -> no stagnation
        self.assertIsNone(rule.check(self._snap(approval_history=[0.50, 0.50], blocker_history=[2, 1])))

        # No improvement in approval AND no drop in blockers -> DEADLOCK
        reason = rule.check(self._snap(approval_history=[0.50, 0.50], blocker_history=[1, 1]))
        self.assertEqual(reason, "DEADLOCK_STAGNATION_DETECTED")

    def test_build_default_policy(self) -> None:
        cfg = TribunalConfig(
            max_rounds=4,
            max_cost_usd=1.0,
            max_tokens=50000,
            max_duration_sec=120.0,
            min_approval_ratio=0.75,
            max_open_blockers=0,
            patience_rounds=2,
        )
        policy = build_default_policy(cfg)
        self.assertIsNone(
            policy.check(
                self._snap(
                    current_round=2,
                    total_cost_usd=0.2,
                    total_tokens=1000,
                    elapsed_sec=30.0,
                    approval_ratio=0.5,
                    open_blockers_count=1,
                    approval_history=[0.25, 0.5],
                    blocker_history=[2, 1],
                )
            )
        )
        self.assertIn(
            "APPROVAL_RATIO_MET",
            policy.check(
                self._snap(
                    current_round=2,
                    approval_ratio=0.75,
                    open_blockers_count=0,
                    approval_history=[0.25, 0.75],
                    blocker_history=[1, 0],
                )
            ),
        )


if __name__ == "__main__":
    unittest.main()
