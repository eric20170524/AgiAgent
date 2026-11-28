"""Unit tests for schemas, anti-sycophancy, word limits, board ledger, presets, and precedents."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from nanomate_ext.tribunal.board_ledger import BoardLedger, estimate_cost_usd
from nanomate_ext.tribunal.presets import (
    PRESETS,
    PrecedentStore,
    get_preset,
    list_preset_groups,
    list_presets,
)
from nanomate_ext.tribunal.schemas import (
    CriticSubmission,
    CritiqueIssue,
    FramedBrief,
    ProposalSubmission,
    Severity,
    TribunalCaseRecord,
    TribunalStage,
    VerdictOutcome,
    VerdictReport,
    VoteType,
    count_words,
    enforce_word_limit,
    validate_anti_sycophancy,
    within_word_limit,
)


class TestSchemasAndLedger(unittest.TestCase):
    def test_word_count_and_limits(self) -> None:
        en_350 = " ".join(f"w{i}" for i in range(350))
        en_351 = " ".join(f"w{i}" for i in range(351))
        self.assertEqual(count_words(en_350), 350)
        self.assertTrue(within_word_limit(en_350, round_num=1))
        self.assertFalse(within_word_limit(en_351, round_num=1))

        trimmed, new_count, was_trimmed = enforce_word_limit(en_351, round_num=1)
        self.assertTrue(was_trimmed)
        self.assertEqual(new_count, 350)
        self.assertTrue(within_word_limit(trimmed, round_num=1))

        # Round 2+ rebuttal limit = 150
        reb_160 = " ".join(f"r{i}" for i in range(160))
        self.assertFalse(within_word_limit(reb_160, round_num=2))
        reb_trim, reb_count, reb_was = enforce_word_limit(reb_160, round_num=2)
        self.assertTrue(reb_was)
        self.assertEqual(reb_count, 150)

        # ProposalSubmission auto-populates word_count
        sub = ProposalSubmission(seat_id="proposer_1", round_num=1, content="alpha beta gamma")
        self.assertEqual(sub.word_count, 3)

    def test_anti_sycophancy_rules(self) -> None:
        # 1. BLOCKER without evidence -> ValidationError
        with self.assertRaises(ValidationError):
            CriticSubmission(
                seat_id="critic_1",
                vote=VoteType.REJECT,
                score=4.0,
                preferred_proposal="Proposal #A",
                issues=[
                    CritiqueIssue(
                        issue_id="iss_1",
                        target_proposal="Proposal #A",
                        severity=Severity.BLOCKER,
                        claim="Unsafe migration",
                        evidence="",
                    )
                ],
            )

        # 2. BLOCKER with concrete evidence -> valid
        prev = CriticSubmission(
            seat_id="critic_1",
            round_num=1,
            vote=VoteType.REJECT,
            score=4.5,
            preferred_proposal="Proposal #A",
            issues=[
                CritiqueIssue(
                    issue_id="iss_1",
                    target_proposal="Proposal #A",
                    severity=Severity.BLOCKER,
                    claim="Missing transaction rollback",
                    evidence="db/migrate.py:42 lacks BEGIN/ROLLBACK",
                )
            ],
        )

        # 3. REJECT/BLOCKER -> APPROVE without justification fails validation & transition
        with self.assertRaises(ValidationError):
            CriticSubmission.model_validate(
                {
                    "seat_id": "critic_1",
                    "round_num": 2,
                    "vote": "APPROVE",
                    "score": 8.5,
                    "preferred_proposal": "Proposal #A",
                    "issues": [],
                    "vote_change_justification": None,
                },
                context={"previous_vote": VoteType.REJECT, "previous_had_blocker": True},
            )

        unexplained = CriticSubmission(
            seat_id="critic_1",
            round_num=2,
            vote=VoteType.APPROVE,
            score=8.5,
            preferred_proposal="Proposal #A",
            issues=[],
        )
        ok, errs = validate_anti_sycophancy(unexplained, previous=prev)
        self.assertFalse(ok)
        self.assertTrue(any("vote_change_justification" in e for e in errs))

        # 4. REJECT/BLOCKER -> APPROVE WITH justification passes
        explained = CriticSubmission(
            seat_id="critic_1",
            round_num=2,
            vote=VoteType.APPROVE,
            score=9.0,
            preferred_proposal="Proposal #A",
            issues=[],
            vote_change_justification="Proposer added atomic rollback in patch_notes for iss_1.",
        )
        ok2, errs2 = validate_anti_sycophancy(explained, previous=prev)
        self.assertTrue(ok2)
        self.assertEqual(errs2, [])

    def test_board_ledger_append_replay_cost_and_subscription(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = BoardLedger(case_id="case_ledger_1", base_dir=tmp)
            e1 = ledger.append_event(TribunalStage.OPENING, payload={"step": 1})
            e2 = ledger.append_event(TribunalStage.PROPOSAL, round_num=1, anon_id="Proposal #A")
            e3 = ledger.append_event(TribunalStage.CRITIQUE, round_num=1, seat_id="critic_1")

            self.assertEqual([e1.seq, e2.seq, e3.seq], [1, 2, 3])
            self.assertTrue(ledger.board_path.exists())

            all_events = ledger.read_events(since_seq=0)
            self.assertEqual(len(all_events), 3)
            replayed = ledger.read_events(since_seq=1)
            self.assertEqual([e.seq for e in replayed], [2, 3])

            # Persistence recovery of monotonic seq across fresh BoardLedger instance
            ledger_reopened = BoardLedger(case_id="case_ledger_1", base_dir=tmp)
            e4 = ledger_reopened.append_event(TribunalStage.GATE_EVAL, round_num=1)
            self.assertEqual(e4.seq, 4)

            # Cost accounting
            rec = ledger.record_usage(
                seat_id="critic_1",
                model="claude-sonnet-4-5",
                usage={"prompt_tokens": 1000, "completion_tokens": 500},
                latency_ms=120.5,
            )
            self.assertGreater(rec["cost_usd"], 0.0)
            self.assertEqual(
                rec["cost_usd"],
                estimate_cost_usd("claude-sonnet-4-5", prompt_tokens=1000, completion_tokens=500),
            )
            summary = ledger.get_cost_summary()
            self.assertEqual(summary["total_tokens"], 1500)
            self.assertEqual(len(summary["seats"]), 1)

            # save_case / load_case
            case_rec = TribunalCaseRecord(case_id="case_ledger_1", topic="Redis vs SQLite")
            ledger.save_case(case_rec)
            loaded = ledger.load_case()
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.topic, "Redis vs SQLite")

            # Live async SSE subscription
            async def _sub_test() -> int:
                async with ledger_reopened.subscription() as queue:
                    ledger_reopened.append_event(TribunalStage.FINAL_VERDICT, payload={"outcome": "SURVIVED"})
                    evt = await asyncio.wait_for(queue.get(), timeout=1.0)
                    return evt.seq

            seq_got = asyncio.run(_sub_test())
            self.assertEqual(seq_got, 5)

    def test_presets_and_precedent_store(self) -> None:
        expected_presets = (
            "default",
            "architecture_review",
            "high_risk_ops",
            "tech_selection",
            "game_minigame_hybrid",
            "game_indie_buyout",
            "game_live_gaas",
            "game_multiplayer_pvp",
            "game_aaa_production",
            "game_economy_numeric",
            "game_level_performance",
            "game_compliance_ai_gate",
        )
        for expected in expected_presets:
            self.assertIn(expected, PRESETS)
            cfg = get_preset(expected)
            self.assertEqual(cfg.preset, expected)

        self.assertEqual(get_preset("high_risk_ops").num_critics, 3)
        self.assertEqual(get_preset("high_risk_ops").min_approval_ratio, 1.0)
        self.assertEqual(len(list_presets()), 12)
        self.assertEqual(
            [g["group_id"] for g in list_preset_groups()],
            ["engineering_ops", "game_genre_gdd", "game_specialized_gate"],
        )
        with self.assertRaises(KeyError):
            get_preset("nonexistent_preset")

        with tempfile.TemporaryDirectory() as tmp:
            store = PrecedentStore(base_dir=Path(tmp))
            verdict = VerdictReport(
                case_id="case_prev_1",
                topic="Migrate monolith session store from SQLite to Redis cluster",
                outcome=VerdictOutcome.MODIFIED,
                stop_reason="APPROVAL_RATIO_MET(100%>=75%) & ZERO_OPEN_BLOCKERS",
                recommended_plan="Use Redis with AOF persistence and circuit breaker fallback to SQLite.",
                residual_risks=["Monitor Redis memory fragmentation"],
                total_rounds=2,
                total_cost_usd=0.08,
            )
            brief = FramedBrief(
                case_id="case_prev_1",
                raw_topic=verdict.topic,
                neutral_question="Should session state migrate from SQLite to Redis?",
            )
            store.archive_verdict(verdict, brief=brief)
            hits = store.recall_precedents("Migrate session store from SQLite to Redis", top_k=3)
            self.assertGreaterEqual(len(hits), 1)
            self.assertEqual(hits[0]["case_id"], "case_prev_1")
            self.assertEqual(hits[0]["outcome"], "MODIFIED")


if __name__ == "__main__":
    unittest.main()
