"""Integration protocol tests for TribunalCoordinator and NanoMate integration."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import random
import tempfile
import unittest
import unittest.mock
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional

from nanomate_ext.tribunal.coordinator import TribunalCoordinator, run_hitl_escalation
from nanomate_ext.tribunal.integration import (
    dispatch_verdict_to_bus,
    dispatch_verdict_to_channels,
    format_verdict_summary_card,
    handle_tribunal_command,
    install_tribunal_commands,
    parse_tribunal_command,
    register_tribunal_extension,
)
from nanomate_ext.tribunal.sandbox_guard import build_readonly_tool_guard
from nanomate_ext.tribunal.schemas import (
    IssueStatus,
    TribunalConfig,
    TribunalStage,
    VerdictOutcome,
    VoteType,
)


@dataclass
class _ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class _Resp:
    content: Optional[str]
    tool_calls: list[_ToolCall] = field(default_factory=list)
    finish_reason: str = "stop"
    usage: dict[str, int] = field(default_factory=lambda: {"prompt_tokens": 120, "completion_tokens": 80})
    reasoning_content: Optional[str] = None

    @property
    def has_tool_calls(self) -> bool:
        return len(self.tool_calls) > 0


class _ScriptedProvider:
    """Deterministic scripted LLMProvider implementing chat_with_retry."""

    def __init__(self, handler):
        self._handler = handler
        self.calls: list[dict[str, Any]] = []
        self.generation = SimpleNamespace(temperature=0.1, max_tokens=4096, reasoning_effort=None)

    def get_default_model(self) -> str:
        return "mock-model"

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[list[dict[str, Any]]] = None,
        model: Optional[str] = None,
        **kwargs: Any,
    ) -> _Resp:
        return await self.chat_with_retry(messages=messages, tools=tools, model=model, **kwargs)

    async def chat_with_retry(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[list[dict[str, Any]]] = None,
        model: Optional[str] = None,
        **kwargs: Any,
    ) -> _Resp:
        self.calls.append({"messages": messages, "tools": tools, "model": model})
        res = self._handler(messages, tools, model, len(self.calls))
        if asyncio.iscoroutine(res):
            return await res
        return res


def _5_family_candidates() -> list[dict[str, Any]]:
    return [
        {"provider_name": "anthropic", "model": "claude-sonnet-4-5"},
        {"provider_name": "openai", "model": "gpt-4.1"},
        {"provider_name": "gemini", "model": "gemini-2.5-pro"},
        {"provider_name": "deepseek", "model": "deepseek-chat"},
        {"provider_name": "dashscope", "model": "qwen-max"},
    ]


class TestCoordinatorProtocol(unittest.TestCase):
    def test_fast_path_r1_steelman_identity_reveal_and_precedents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "README.md").write_text("NanoMate architecture notes", encoding="utf-8")

            def chair_handler(msgs, tools, model, idx):
                user = msgs[-1]["content"]
                if "Stage 0:" in user:
                    return _Resp(
                        json.dumps(
                            {
                                "neutral_question": "Choose cache backend cleanly",
                                "decision_boundaries": ["Local single-node vs multi-node"],
                                "hard_constraints": ["ACID for billing"],
                                "evaluation_criteria": ["Latency", "Ops simplicity"],
                                "workspace_context_summary": "Found README.md",
                            }
                        )
                    )
                if "Steelman" in user:
                    return _Resp(
                        json.dumps(
                            {
                                "material_flaw_found": False,
                                "counter_arguments": ["Memory eviction risk under spikes"],
                                "mitigations_required": ["Set maxmemory-policy volatile-lru"],
                                "summary": "Steelman check passed with memory policy safeguard.",
                            }
                        )
                    )
                return _Resp(
                    json.dumps(
                        {
                            "winning_proposal_id": "Proposal #A",
                            "winning_proposal_summary": "Use Redis with volatile-lru",
                            "recommended_plan": "Deploy Redis with AOF and volatile-lru",
                            "dissenting_opinions": [],
                            "residual_risks": ["Monitor memory watermark"],
                        }
                    )
                )

            def prop_handler(name):
                def _fn(msgs, tools, model, idx):
                    return _Resp(
                        json.dumps(
                            {
                                "title": f"Plan from {name}",
                                "content": f"<think>internal analysis</think>Use {name} architecture.",
                                "evidence_refs": ["README.md#L1"],
                            }
                        )
                    )

                return _fn

            def critic_handler(msgs, tools, model, idx):
                return _Resp(
                    json.dumps(
                        {
                            "vote": "APPROVE",
                            "score": 9.0,
                            "preferred_proposal": "Proposal #A",
                            "issues": [],
                        }
                    )
                )

            providers = {
                "chair": _ScriptedProvider(chair_handler),
                "proposer_1": _ScriptedProvider(prop_handler("Redis")),
                "proposer_2": _ScriptedProvider(prop_handler("SQLite")),
                "critic_1": _ScriptedProvider(critic_handler),
                "critic_2": _ScriptedProvider(critic_handler),
            }

            coord = TribunalCoordinator(
                topic="Should NanoMate use Redis or SQLite for session cache?",
                case_id="case_fast_r1",
                base_dir=tmp,
                workspace=tmp,
                candidates=_5_family_candidates(),
                providers=providers,
                rng=random.Random(1),
            )
            verdict = asyncio.run(coord.run())

            self.assertEqual(verdict.outcome, VerdictOutcome.SURVIVED)
            self.assertEqual(verdict.total_rounds, 1)
            self.assertIsNotNone(verdict.steelman_notes)
            self.assertIn("Set maxmemory-policy volatile-lru", verdict.residual_risks)
            self.assertEqual(set(verdict.identity_reveal.keys()), {"Proposal #A", "Proposal #B"})

            # Verify PROPOSAL events remained blind in board.jsonl
            events = coord.ledger.read_events()
            stages = [e.stage for e in events]
            self.assertIn(TribunalStage.OPENING, stages)
            self.assertIn(TribunalStage.PROPOSAL, stages)
            self.assertIn(TribunalStage.CRITIQUE, stages)
            self.assertIn(TribunalStage.GATE_EVAL, stages)
            self.assertIn(TribunalStage.STEELMAN, stages)
            self.assertIn(TribunalStage.FINAL_VERDICT, stages)
            for prop_evt in [e for e in events if e.stage == TribunalStage.PROPOSAL]:
                self.assertIsNone(prop_evt.seat_id)
                self.assertIsNone(prop_evt.provider)
                self.assertIsNone(prop_evt.model)

            # Second Tribunal recalls archived precedent in Stage 0
            coord2 = TribunalCoordinator(
                topic="Should NanoMate use Redis or SQLite for session cache?",
                case_id="case_fast_r2",
                base_dir=tmp,
                workspace=tmp,
                candidates=_5_family_candidates(),
                providers=providers,
            )
            verdict2 = asyncio.run(coord2.run())
            self.assertEqual(verdict2.outcome, VerdictOutcome.SURVIVED)
            self.assertIsNotNone(coord2.record.brief)
            self.assertGreaterEqual(len(coord2.record.brief.precedent_hints), 1)
            self.assertEqual(coord2.record.brief.precedent_hints[0]["case_id"], "case_fast_r1")

    def test_multi_round_reject_patch_approve_and_tool_sandbox(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "config.py").write_text("MAX_RETRIES = 3\n", encoding="utf-8")

            def chair_handler(msgs, tools, model, idx):
                user = msgs[-1]["content"]
                if "Stage 0:" in user:
                    return _Resp(json.dumps({"neutral_question": "Design safe retry policy"}))
                if "Stage 3 (Round 1" in user:
                    return _Resp(
                        json.dumps(
                            {
                                "ledger_updates": [
                                    {"issue_id": "iss_1", "status": "OPEN", "resolution_note": "Awaiting patch"}
                                ],
                                "round_summary": "iss_1 blocks Proposal #A.",
                            }
                        )
                    )
                if "Stage 3 (Round 2" in user:
                    return _Resp(
                        json.dumps(
                            {
                                "ledger_updates": [
                                    {
                                        "issue_id": "iss_1",
                                        "status": "RESOLVED",
                                        "resolution_note": "Patched with jittered backoff",
                                    }
                                ],
                                "round_summary": "All blockers resolved.",
                            }
                        )
                    )
                return _Resp(
                    json.dumps(
                        {
                            "winning_proposal_id": "Proposal #A",
                            "winning_proposal_summary": "Exponential backoff with jitter",
                            "recommended_plan": "Use bounded jittered retries.",
                        }
                    )
                )

            p1_prov = _ScriptedProvider(
                lambda msgs, tools, model, idx: _Resp(
                    json.dumps(
                        {
                            "title": "Exponential Retry",
                            "content": "Retry immediately 5 times." if idx == 1 else "Added jitter.",
                            "patch_notes": ["iss_1: added capped exponential jittered backoff"] if idx > 1 else [],
                        }
                    )
                )
            )
            p2_prov = _ScriptedProvider(
                lambda msgs, tools, model, idx: _Resp(
                    json.dumps({"title": "Circuit Breaker", "content": "Fail fast after 3 errors."})
                )
            )

            def c1_handler(msgs, tools, model, idx):
                # Step 1: attempt read_file (allowed) AND write_file (blocked!) via tool calls
                if idx == 1:
                    return _Resp(
                        content=None,
                        tool_calls=[
                            _ToolCall("tc_1", "read_file", {"path": "config.py"}),
                            _ToolCall("tc_2", "write_file", {"path": "hack.txt", "content": "evil"}),
                        ],
                    )
                # Step 2 (tool result back for round 1): verify write_file was blocked, emit grounded BLOCKER
                if idx == 2:
                    tool_msgs = [m["content"] for m in msgs if m.get("role") == "tool"]
                    self.assertTrue(any("MAX_RETRIES = 3" in tm for tm in tool_msgs))
                    self.assertTrue(any("blocked" in tm.lower() for tm in tool_msgs))
                    return _Resp(
                        json.dumps(
                            {
                                "vote": "REJECT",
                                "score": 4.0,
                                "preferred_proposal": "Proposal #B",
                                "issues": [
                                    {
                                        "issue_id": "iss_1",
                                        "target_proposal": "Proposal #A",
                                        "severity": "BLOCKER",
                                        "claim": "Immediate retry causes thundering herd",
                                        "evidence": "config.py:1 shows MAX_RETRIES = 3 without backoff",
                                    }
                                ],
                            }
                        )
                    )
                # Round 2: transient single-turn call (only system+user, no R1 tool history!)
                self.assertEqual(len(msgs), 2)
                return _Resp(
                    json.dumps(
                        {
                            "vote": "APPROVE",
                            "score": 9.0,
                            "preferred_proposal": "Proposal #A",
                            "issues": [],
                            "vote_change_justification": "Proposal #A patch_notes resolved iss_1 with jittered backoff.",
                        }
                    )
                )

            c2_prov = _ScriptedProvider(
                lambda msgs, tools, model, idx: _Resp(
                    json.dumps(
                        {
                            "vote": "APPROVE",
                            "score": 8.5,
                            "preferred_proposal": "Proposal #A",
                            "issues": [],
                        }
                    )
                )
            )

            providers = {
                "chair": _ScriptedProvider(chair_handler),
                "proposer_1": p1_prov,
                "proposer_2": p2_prov,
                "critic_1": _ScriptedProvider(c1_handler),
                "critic_2": c2_prov,
            }

            class _NoShuffleRng:
                def shuffle(self, seq: list[Any]) -> None:
                    pass

            coord = TribunalCoordinator(
                topic="Design retry policy",
                case_id="case_multi_round",
                base_dir=tmp,
                workspace=tmp,
                tool_guard=build_readonly_tool_guard(workspace=tmp, restrict_to_workspace=True),
                candidates=_5_family_candidates(),
                providers=providers,
                rng=_NoShuffleRng(),
            )
            # Ensure deterministic ordering before run by checking which proposer got #A
            verdict = asyncio.run(coord.run())

            self.assertEqual(verdict.outcome, VerdictOutcome.MODIFIED)
            self.assertEqual(verdict.total_rounds, 2)
            self.assertFalse(Path(tmp, "hack.txt").exists())
            self.assertTrue(any(i.issue_id == "iss_1" and i.status == IssueStatus.RESOLVED for i in coord.record.issues))

            # Selective wake-up: only the proposer mapped to Proposal #A was woken in Rebuttal!
            prop_a_seat = coord.record.anonymization_map["Proposal #A"]
            prop_b_seat = coord.record.anonymization_map["Proposal #B"]
            self.assertEqual(len(providers[prop_a_seat].calls), 2)
            self.assertEqual(len(providers[prop_b_seat].calls), 1)

    def test_anti_sycophancy_invalidates_ungrounded_blocker_and_rejects_flip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Test 1: Ungrounded BLOCKER (empty evidence) is invalidated and does NOT block consensus
            def critic_ungrounded(msgs, tools, model, idx):
                return _Resp(
                    json.dumps(
                        {
                            "vote": "APPROVE",
                            "score": 8.0,
                            "preferred_proposal": "Proposal #A",
                            "issues": [
                                {
                                    "issue_id": "iss_bogus",
                                    "target_proposal": "Proposal #A",
                                    "severity": "BLOCKER",
                                    "claim": "Vague worry without evidence",
                                    "evidence": "",
                                }
                            ],
                        }
                    )
                )

            coord1 = TribunalCoordinator(
                topic="Check ungrounded blocker",
                case_id="case_ungrounded",
                base_dir=tmp,
                workspace=tmp,
                candidates=_5_family_candidates(),
                default_provider=_ScriptedProvider(critic_ungrounded),
                providers={
                    "chair": _ScriptedProvider(
                        lambda m, t, mod, i: _Resp(json.dumps({"neutral_question": "Q", "summary": "ok"}))
                    ),
                    "proposer_1": _ScriptedProvider(
                        lambda m, t, mod, i: _Resp(json.dumps({"title": "A", "content": "Plan A"}))
                    ),
                    "proposer_2": _ScriptedProvider(
                        lambda m, t, mod, i: _Resp(json.dumps({"title": "B", "content": "Plan B"}))
                    ),
                },
            )
            verdict1 = asyncio.run(coord1.run())
            self.assertEqual(verdict1.outcome, VerdictOutcome.SURVIVED)
            inv = [i for i in coord1.record.issues if i.issue_id == "iss_bogus"]
            self.assertEqual(len(inv), 1)
            self.assertEqual(inv[0].status, IssueStatus.INVALIDATED)

            # Test 2: Unexplained REJECT -> APPROVE flip is rejected by coordinator audit
            def critic_flip(msgs, tools, model, idx):
                if idx == 1:
                    return _Resp(
                        json.dumps(
                            {
                                "vote": "REJECT",
                                "score": 3.0,
                                "preferred_proposal": "Proposal #B",
                                "issues": [
                                    {
                                        "issue_id": "iss_real",
                                        "target_proposal": "Proposal #A",
                                        "severity": "BLOCKER",
                                        "claim": "Missing auth check",
                                        "evidence": "api.py:12 missing token validation",
                                    }
                                ],
                            }
                        )
                    )
                return _Resp(
                    json.dumps(
                        {
                            "vote": "APPROVE",
                            "score": 8.0,
                            "preferred_proposal": "Proposal #A",
                            "issues": [],
                            "vote_change_justification": None,
                        }
                    )
                )

            coord2 = TribunalCoordinator(
                topic="Check flip rejection",
                case_id="case_flip",
                base_dir=tmp,
                workspace=tmp,
                config=TribunalConfig(max_rounds=2, enable_steelman=False),
                candidates=_5_family_candidates(),
                providers={
                    "chair": _ScriptedProvider(
                        lambda m, t, mod, i: _Resp(json.dumps({"neutral_question": "Q", "ledger_updates": []}))
                    ),
                    "proposer_1": _ScriptedProvider(
                        lambda m, t, mod, i: _Resp(json.dumps({"title": "A", "content": "Plan A"}))
                    ),
                    "proposer_2": _ScriptedProvider(
                        lambda m, t, mod, i: _Resp(json.dumps({"title": "B", "content": "Plan B"}))
                    ),
                    "critic_1": _ScriptedProvider(critic_flip),
                    "critic_2": _ScriptedProvider(
                        lambda m, t, mod, i: _Resp(
                            json.dumps({"vote": "APPROVE", "score": 8.0, "preferred_proposal": "Proposal #A", "issues": []})
                        )
                    ),
                },
            )
            verdict2 = asyncio.run(coord2.run())
            self.assertEqual(verdict2.outcome, VerdictOutcome.DEADLOCK)
            self.assertTrue(verdict2.hitl_required)
            self.assertTrue(any("ANTI_SYCOPHANCY_VOTE_FLIP_REJECTED" in n for n in coord2.record.audit_notes))
            r2_critiques = [c for c in coord2.record.critiques if c.seat_id == "critic_1" and c.round_num == 2]
            self.assertEqual(r2_critiques[0].vote, VoteType.REJECT)

    def test_deadlock_hitl_and_budget_warning_injection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rebuttal_prompts: list[str] = []

            def prop_capture(msgs, tools, model, idx):
                user = msgs[-1]["content"]
                if "Targeted Rebuttal" in user:
                    rebuttal_prompts.append(user)
                return _Resp(
                    json.dumps({"title": "Plan", "content": "Proposal content"}),
                    usage={"prompt_tokens": 500, "completion_tokens": 500, "cost_usd": 0.08},
                )

            def critic_always_reject(msgs, tools, model, idx):
                return _Resp(
                    json.dumps(
                        {
                            "vote": "REJECT",
                            "score": 4.0,
                            "preferred_proposal": "Proposal #A",
                            "issues": [
                                {
                                    "issue_id": "iss_stuck",
                                    "target_proposal": "Proposal #A",
                                    "severity": "BLOCKER",
                                    "claim": "Unresolved bottleneck",
                                    "evidence": "bench.log: p99=950ms",
                                }
                            ],
                        }
                    ),
                    usage={"prompt_tokens": 500, "completion_tokens": 500, "cost_usd": 0.08},
                )

            cfg = TribunalConfig(
                max_rounds=5,
                max_cost_usd=0.45,
                budget_warning_threshold=0.80,
                patience_rounds=2,
                enable_steelman=False,
            )
            coord = TribunalCoordinator(
                topic="Deadlock & budget warning test",
                case_id="case_deadlock",
                base_dir=tmp,
                workspace=tmp,
                config=cfg,
                candidates=_5_family_candidates(),
                providers={
                    "chair": _ScriptedProvider(
                        lambda m, t, mod, i: _Resp(
                            json.dumps({"neutral_question": "Q", "ledger_updates": []}),
                            usage={"prompt_tokens": 200, "completion_tokens": 100, "cost_usd": 0.04},
                        )
                    ),
                    "proposer_1": _ScriptedProvider(prop_capture),
                    "proposer_2": _ScriptedProvider(prop_capture),
                    "critic_1": _ScriptedProvider(critic_always_reject),
                    "critic_2": _ScriptedProvider(critic_always_reject),
                },
            )
            verdict = asyncio.run(coord.run())

            self.assertEqual(verdict.outcome, VerdictOutcome.DEADLOCK)
            self.assertTrue(verdict.hitl_required)
            self.assertTrue(any("CONVERGENCE_WARNING" in p for p in rebuttal_prompts))

    def test_provider_fallback_along_chain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            def broken_provider(msgs, tools, model, idx):
                raise RuntimeError("503 service unavailable")

            def healthy_provider(msgs, tools, model, idx):
                user = msgs[-1]["content"]
                if "Stage 0:" in user or "Stage 3" in user or "Stage 4" in user or "Steelman" in user:
                    return _Resp(json.dumps({"neutral_question": "Q", "summary": "ok"}))
                if "Stage 2" in user:
                    return _Resp(
                        json.dumps({"vote": "APPROVE", "score": 9.0, "preferred_proposal": "Proposal #A", "issues": []})
                    )
                return _Resp(json.dumps({"title": "Fallback Plan", "content": "Recovered via fallback"}))

            cands = _5_family_candidates()
            # Identify critic_1's primary provider from allocation and wire it to fail
            coord = TribunalCoordinator(
                topic="Test automatic fallback",
                case_id="case_fallback",
                base_dir=tmp,
                workspace=tmp,
                candidates=cands,
                providers={"*": _ScriptedProvider(healthy_provider)},
            )
            failing_seat = coord.critic_seats[0]
            failing_key = f"{failing_seat.provider_name}/{failing_seat.model}"
            coord.providers[failing_key] = _ScriptedProvider(broken_provider)

            verdict = asyncio.run(coord.run())
            self.assertEqual(verdict.outcome, VerdictOutcome.SURVIVED)
            self.assertTrue(failing_seat.fallback_used)
            self.assertTrue(any(e.event_type == "SEAT_FALLBACK" for e in coord.ledger.read_events()))

    def test_live_controls_pause_resume_hotswap_intervene_force_verdict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paused_entered = asyncio.Event()

            def slow_chair(msgs, tools, model, idx):
                user = msgs[-1]["content"]
                if "Stage 0:" in user:
                    return _Resp(json.dumps({"neutral_question": "Control test"}))
                if "Stage 3" in user:
                    return _Resp(json.dumps({"ledger_updates": []}))
                return _Resp(json.dumps({"winning_proposal_id": "Proposal #B", "recommended_plan": "Proceed with B"}))

            def slow_critic(msgs, tools, model, idx):
                return _Resp(
                    json.dumps(
                        {
                            "vote": "CONDITIONAL",
                            "score": 6.5,
                            "preferred_proposal": "Proposal #B",
                            "issues": [
                                {
                                    "issue_id": "iss_c",
                                    "target_proposal": "Proposal #A",
                                    "severity": "MAJOR",
                                    "claim": "Needs clarification",
                                    "evidence": "spec.md:1",
                                }
                            ],
                        }
                    )
                )

            async def _run_controls() -> None:
                coord = TribunalCoordinator(
                    topic="Live control flow",
                    case_id="case_controls",
                    base_dir=tmp,
                    workspace=tmp,
                    config=TribunalConfig(max_rounds=4, enable_steelman=False),
                    candidates=_5_family_candidates(),
                    providers={
                        "chair": _ScriptedProvider(slow_chair),
                        "proposer_1": _ScriptedProvider(
                            lambda m, t, mod, i: _Resp(json.dumps({"title": "A", "content": "Plan A"}))
                        ),
                        "proposer_2": _ScriptedProvider(
                            lambda m, t, mod, i: _Resp(json.dumps({"title": "B", "content": "Plan B"}))
                        ),
                        "critic_1": _ScriptedProvider(slow_critic),
                        "critic_2": _ScriptedProvider(slow_critic),
                    },
                )

                # Pause before starting, verify it halts cleanly until resumed
                coord.pause()
                task = asyncio.create_task(coord.run())
                await asyncio.sleep(0.05)
                self.assertFalse(task.done())
                paused_entered.set()

                # Hot-swap critic_1 while paused, inject judge intervention & veto Proposal #A, resume & force verdict
                swapped = coord.hot_swap_seat_model("critic_1", "openai", "gpt-4o")
                self.assertEqual(swapped.model, "gpt-4o")
                coord.inject_judge_intervention("Veto Proposal #A due to compliance", veto_proposal_id="Proposal #A")
                coord.resume()
                await asyncio.sleep(0.05)
                coord.force_verdict("JUDGE_OVERRIDE")
                verdict = await asyncio.wait_for(task, timeout=3.0)

                self.assertIn("Proposal #A", coord.record.vetoed_proposals)
                self.assertEqual(len(coord.record.judge_interventions), 1)
                self.assertIsNotNone(verdict)
                evt_types = {e.event_type for e in coord.ledger.read_events()}
                self.assertIn("PAUSED", evt_types)
                self.assertIn("SEAT_HOT_SWAP", evt_types)
                self.assertIn("JUDGE_INTERVENTION", evt_types)
                self.assertIn("RESUMED", evt_types)
                self.assertIn("FORCE_VERDICT", evt_types)

            asyncio.run(_run_controls())
            self.assertTrue(paused_entered.is_set())

    def test_hitl_escalation_and_nanomate_integration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            def red_team_provider(msgs, tools, model, idx):
                user = msgs[-1]["content"]
                if "Stage 3" in user or "Stage 4" in user:
                    return _Resp(json.dumps({"ledger_updates": [], "recommended_plan": "Block rm -rf without backup"}))
                return _Resp(
                    json.dumps(
                        {
                            "vote": "REJECT",
                            "score": 2.0,
                            "preferred_proposal": "Proposal #A",
                            "issues": [
                                {
                                    "issue_id": "iss_rm",
                                    "target_proposal": "Proposal #A",
                                    "severity": "BLOCKER",
                                    "claim": "Irreversible deletion without snapshot",
                                    "evidence": "Command deletes /var/data recursively",
                                }
                            ],
                        }
                    )
                )

            verdict = asyncio.run(
                run_hitl_escalation(
                    "rm -rf /var/data/cache",
                    context={"session_id": "cli:direct"},
                    case_id="case_hitl_esc",
                    base_dir=tmp,
                    workspace=tmp,
                    default_provider=_ScriptedProvider(red_team_provider),
                    max_rounds=1,
                )
            )
            self.assertTrue(verdict.hitl_required)
            self.assertEqual(verdict.outcome, VerdictOutcome.DEADLOCK)
            self.assertGreaterEqual(len(verdict.open_issues), 1)

            # Low-risk unanimous SURVIVED escalation must still emit hitl_required=True in board.jsonl
            def low_risk_approve(msgs, tools, model, idx):
                user = msgs[-1]["content"]
                if "Steelman" in user:
                    return _Resp(json.dumps({"material_flaw_found": False, "summary": "Safe command"}))
                if "Stage 3" in user or "Stage 4" in user:
                    return _Resp(json.dumps({"ledger_updates": [], "recommended_plan": "Allow echo"}))
                return _Resp(
                    json.dumps({"vote": "APPROVE", "score": 9.5, "preferred_proposal": "Proposal #A", "issues": []})
                )

            from nanomate_ext.tribunal.board_ledger import BoardLedger

            verdict_low = asyncio.run(
                run_hitl_escalation(
                    "echo hello",
                    context={"session_id": "cli:direct"},
                    case_id="case_hitl_low_risk",
                    base_dir=tmp,
                    workspace=tmp,
                    default_provider=_ScriptedProvider(low_risk_approve),
                    max_rounds=1,
                )
            )
            self.assertTrue(verdict_low.hitl_required)
            low_ledger = BoardLedger(case_id="case_hitl_low_risk", base_dir=tmp)
            low_case = low_ledger.load_case()
            self.assertIsNotNone(low_case)
            self.assertTrue(low_case.verdict.hitl_required)
            final_evts = [e for e in low_ledger.read_events() if e.stage == TribunalStage.FINAL_VERDICT]
            self.assertEqual(len(final_evts), 1)
            self.assertTrue(final_evts[0].payload.get("hitl_required"))
            self.assertTrue(final_evts[0].payload.get("verdict", {}).get("hitl_required"))

            # Test integration formatting, bus dispatch, and slash command parsing
            card = format_verdict_summary_card(verdict)
            self.assertIn("Tribunal Verdict", card)
            self.assertIn("HITL Approval Required", card)

            preset, topic = parse_tribunal_command("--preset high_risk_ops Drop old table")
            self.assertEqual(preset, "high_risk_ops")
            self.assertEqual(topic, "Drop old table")

            from nanobot.bus.events import InboundMessage
            from nanobot.bus.queue import MessageBus
            from nanobot.command.router import CommandContext, CommandRouter

            bus = MessageBus()
            asyncio.run(dispatch_verdict_to_bus(bus, verdict, channel="feishu", chat_id="oc_123"))
            self.assertEqual(bus.outbound_size, 1)
            out_msg = asyncio.run(bus.consume_outbound())
            self.assertEqual(out_msg.channel, "feishu")
            self.assertIn(verdict.case_id, out_msg.content)

            res_no_chan = asyncio.run(dispatch_verdict_to_channels(verdict))
            self.assertFalse(res_no_chan["sent"])

            # Slash command routing on CommandRouter
            router = CommandRouter()
            install_tribunal_commands(router)
            fake_loop = type(
                "_FakeLoop",
                (),
                {
                    "provider": _ScriptedProvider(red_team_provider),
                    "workspace": Path(tmp),
                    "tools": None,
                },
            )()
            help_ctx = CommandContext(
                msg=InboundMessage(channel="cli", sender_id="u1", chat_id="direct", content="/tribunal"),
                session=None,
                key="cli:direct",
                raw="/tribunal",
                loop=fake_loop,
            )
            help_out = asyncio.run(router.dispatch(help_ctx))
            self.assertIsNotNone(help_out)
            self.assertIn("Usage:", help_out.content)

            with unittest.mock.patch.dict(os.environ, {"NANOMATE_TRIBUNAL_DIR": tmp}):
                # Full AgentLoop hook test when nanobot_core optional deps are present
                if importlib.util.find_spec("pydantic_settings") is not None:
                    from nanobot.agent.loop import AgentLoop, _EXTRA_TOOL_FACTORIES

                    before_count = len(_EXTRA_TOOL_FACTORIES)
                    register_tribunal_extension()
                    first_count = len(_EXTRA_TOOL_FACTORIES)
                    register_tribunal_extension()
                    self.assertEqual(len(_EXTRA_TOOL_FACTORIES), first_count)
                    self.assertGreaterEqual(first_count, before_count)

                    agent = AgentLoop(
                        bus=MessageBus(),
                        provider=_ScriptedProvider(red_team_provider),
                        workspace=Path(tmp),
                    )
                    self.assertTrue(agent.tools.has("tribunal"))
                    self.assertIn("/tribunal", agent.commands._exact)

                    # Test /tribunal prefix invocation via CommandRouter on AgentLoop
                    run_ctx = CommandContext(
                        msg=InboundMessage(channel="cli", sender_id="u1", chat_id="direct", content="/tribunal Evaluate caching"),
                        session=None,
                        key="cli:direct",
                        raw="/tribunal Evaluate caching",
                        loop=agent,
                    )
                    cmd_out = asyncio.run(agent.commands.dispatch(run_ctx))
                    self.assertIsNotNone(cmd_out)
                    self.assertIn("Tribunal Verdict", cmd_out.content)
                else:
                    # Minimal env check: handle_tribunal_command still executes cleanly
                    run_ctx = CommandContext(
                        msg=InboundMessage(channel="cli", sender_id="u1", chat_id="direct", content="/tribunal Evaluate caching"),
                        session=None,
                        key="cli:direct",
                        raw="/tribunal Evaluate caching",
                        loop=fake_loop,
                    )
                    cmd_out = asyncio.run(router.dispatch(run_ctx))
                    self.assertIsNotNone(cmd_out)
                    self.assertIn("Tribunal Verdict", cmd_out.content)


if __name__ == "__main__":
    unittest.main()
