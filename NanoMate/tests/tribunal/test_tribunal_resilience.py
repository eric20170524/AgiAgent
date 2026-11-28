"""Unit tests for Tribunal budget scaling, CLI resilience, fallback scoping, and DSML tool parsing."""

from __future__ import annotations

import asyncio
import json
import tempfile
import time
import unittest
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
from unittest.mock import patch

from nanomate_ext.tribunal.cli_providers import (
    AgyCLIProvider,
    CursorCLIProvider,
    _is_transient_cli_error,
    _render_messages_to_prompt,
    recommended_cli_timeout,
)
from nanomate_ext.tribunal.coordinator import (
    TribunalCoordinator,
    _compact_brief_for_prompt,
    _extract_think_and_clean,
    _parse_dsml_tool_calls,
)
from nanomate_ext.tribunal.presets import PrecedentStore
from nanomate_ext.tribunal.roster_router import allocate_roster
from nanomate_ext.tribunal.sandbox_guard import build_readonly_tool_guard
from nanomate_ext.tribunal.schemas import (
    FramedBrief,
    SeatModelSpec,
    TribunalConfig,
    VerdictOutcome,
    VerdictReport,
    compute_scaled_budgets,
)
from nanomate_ext.tribunal.termination import BudgetCapStop, TribunalStateSnapshot


@dataclass
class _MockResp:
    content: Optional[str]
    tool_calls: list[Any] = field(default_factory=list)
    finish_reason: str = "stop"
    usage: dict[str, int] = field(
        default_factory=lambda: {"prompt_tokens": 200, "completion_tokens": 100}
    )
    reasoning_content: Optional[str] = None


class _ScriptedProvider:
    def __init__(self, handler, *, is_cli_provider: bool = False, timeout_sec: float = 180.0):
        self._handler = handler
        self.is_cli_provider = is_cli_provider
        self.timeout_sec = timeout_sec
        self.calls: list[dict[str, Any]] = []

    def resolve_timeout_for_model(self, model: Optional[str] = None) -> float:
        return recommended_cli_timeout(model, default_sec=self.timeout_sec)

    async def chat_with_retry(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[list[dict[str, Any]]] = None,
        model: Optional[str] = None,
        **kwargs: Any,
    ) -> _MockResp:
        self.calls.append({"messages": list(messages), "tools": tools, "model": model})
        res = self._handler(messages, tools, model, len(self.calls))
        if asyncio.iscoroutine(res):
            return await res
        return res


class TestTribunalResilience(unittest.TestCase):
    def test_budget_scaling_for_high_cost_cli_multi_round(self) -> None:
        seat_pairs = [
            ("agy", "gemini-4-hydrogen-high"),
            ("agy", "gemini-4-neon-high"),
            ("cursor", "grok-4.7-high"),
            ("agy", "gemini-4-neon-xhigh"),
            ("cursor", "grok-4.7-xhigh"),
            ("agy", "gemini-4-carbon-high"),
        ]
        max_tokens, max_duration = compute_scaled_budgets(
            base_max_tokens=600000,
            base_max_duration_sec=360.0,
            max_cost_usd=3.5,
            num_proposers=2,
            num_critics=3,
            max_rounds=3,
            seat_providers_and_models=seat_pairs,
        )
        # Must NOT prematurely cap tokens before $3.50 spend fuse (~3M+ tokens)
        self.assertGreaterEqual(max_tokens, 3_600_000)
        # Must allow 3 full rounds of high/xhigh CLI reasoning (~3200-3600s)
        self.assertGreaterEqual(max_duration, 3_200.0)
        self.assertEqual(max_duration, 3_600.0)

        # Verify cost cap still acts as the real fuse before token cap
        stop = BudgetCapStop(max_cost_usd=3.5, max_tokens=max_tokens)
        snap_r1 = TribunalStateSnapshot(
            case_id="c1",
            current_round=1,
            total_cost_usd=0.33,
            total_tokens=310_000,
            max_cost_usd=3.5,
            max_tokens=max_tokens,
        )
        self.assertIsNone(stop.check(snap_r1))

        snap_cost_hit = snap_r1.model_copy(update={"total_cost_usd": 3.51, "total_tokens": 2_500_000})
        reason = stop.check(snap_cost_hit)
        self.assertIsNotNone(reason)
        self.assertIn("BUDGET_CAP_REACHED", reason)

    def test_service_build_config_scales_defaults_but_respects_explicit_overrides(self) -> None:
        import sys

        root_dir = Path(__file__).resolve().parents[2]
        backend_dir = root_dir / "backend"
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))
        from app.services.tribunal_service import TribunalService

        with tempfile.TemporaryDirectory() as tmp:
            svc = TribunalService(base_dir=tmp)
            cfg_auto = svc._build_config_for_case(
                preset="game_minigame_hybrid",
                config_overrides={
                    "max_rounds": 3,
                    "max_cost_usd": 3.5,
                    "num_proposers": 2,
                    "num_critics": 3,
                },
                seat_overrides={
                    "chair": {"provider_name": "agy", "model": "gemini-4-hydrogen-high"},
                    "proposer_1": {"provider_name": "agy", "model": "gemini-4-neon-high"},
                    "proposer_2": {"provider_name": "cursor", "model": "grok-4.7-high"},
                    "critic_1": {"provider_name": "agy", "model": "gemini-4-neon-xhigh"},
                    "critic_2": {"provider_name": "cursor", "model": "grok-4.7-xhigh"},
                    "critic_3": {"provider_name": "agy", "model": "gemini-4-carbon-high"},
                },
            )
            self.assertGreaterEqual(cfg_auto.max_tokens, 3_600_000)
            self.assertGreaterEqual(cfg_auto.max_duration_sec, 3_200.0)

            # Explicit user overrides must be respected verbatim
            cfg_explicit = svc._build_config_for_case(
                preset="game_minigame_hybrid",
                config_overrides={
                    "max_rounds": 3,
                    "max_cost_usd": 3.5,
                    "max_tokens": 123456,
                    "max_duration_sec": 222.0,
                },
            )
            self.assertEqual(cfg_explicit.max_tokens, 123456)
            self.assertEqual(cfg_explicit.max_duration_sec, 222.0)

    def test_cli_model_timeouts_and_transient_retry(self) -> None:
        self.assertEqual(recommended_cli_timeout("gemini-4-hydrogen-high"), 300.0)
        self.assertEqual(recommended_cli_timeout("gemini-4-neon-high"), 300.0)
        self.assertEqual(recommended_cli_timeout("gemini-4-carbon-high"), 300.0)
        self.assertEqual(recommended_cli_timeout("grok-4.7-high"), 300.0)
        self.assertEqual(recommended_cli_timeout("gemini-4-neon-xhigh"), 360.0)
        self.assertEqual(recommended_cli_timeout("grok-4.7-xhigh"), 360.0)
        self.assertEqual(recommended_cli_timeout("gemini-3.8-flash-low"), 180.0)

        self.assertTrue(_is_transient_cli_error("Error: [unavailable] connect ETIMEDOUT 198.18.0.29:443"))
        self.assertFalse(_is_transient_cli_error("cursor CLI timed out after 300s"))
        self.assertFalse(
            _is_transient_cli_error("ActionRequiredError: Codex 5.3 is not included in your weekly usage")
        )

        # Verify CursorCLIProvider retries transient ETIMEDOUT and succeeds on second attempt
        attempts = {"n": 0}

        class _FakeProc:
            def __init__(self, rc: int, out: str, err: str) -> None:
                self.returncode = rc
                self._out = out.encode("utf-8")
                self._err = err.encode("utf-8")

            async def communicate(self, input=None):
                return self._out, self._err

        async def _flaky_cursor_exec(*cmd, **kwargs):
            attempts["n"] += 1
            if attempts["n"] == 1:
                return _FakeProc(1, "", "Error: [unavailable] connect ETIMEDOUT 198.18.0.29:443\n")
            return _FakeProc(
                0,
                json.dumps(
                    {
                        "type": "result",
                        "is_error": False,
                        "result": '{"title": "Recovered", "content": "OK"}',
                        "usage": {"inputTokens": 100, "outputTokens": 20},
                    }
                )
                + "\n",
                "",
            )

        with tempfile.TemporaryDirectory() as tmp:
            cur = CursorCLIProvider(default_model="grok-4.7-xhigh", project_path=tmp, binary_path="cursor-agent.exe")
            cur._CLI_RETRY_DELAYS = (0.01, 0.01)
            with patch(
                "nanomate_ext.tribunal.cli_providers.asyncio.create_subprocess_exec",
                side_effect=_flaky_cursor_exec,
            ):
                resp = asyncio.run(cur.chat_with_retry([{"role": "user", "content": "Hi"}]))
            self.assertEqual(attempts["n"], 2)
            self.assertEqual(resp.finish_reason, "stop")
            self.assertIn("Recovered", resp.content or "")

            # Verify AgyCLIProvider passes 360s --print-timeout for xhigh model
            captured_cmds: list[list[str]] = []

            async def _agy_exec(*cmd, **kwargs):
                captured_cmds.append(list(cmd))
                return _FakeProc(
                    0,
                    json.dumps({"status": "SUCCESS", "response": '{"ok": true}', "usage": {"total_tokens": 50}}),
                    "",
                )

            agy = AgyCLIProvider(default_model="gemini-4-neon-xhigh", project_path=tmp, binary_path="agy.exe")
            with patch(
                "nanomate_ext.tribunal.cli_providers.asyncio.create_subprocess_exec",
                side_effect=_agy_exec,
            ):
                resp_agy = asyncio.run(agy.chat_with_retry([{"role": "user", "content": "Hi"}]))
            self.assertEqual(resp_agy.finish_reason, "stop")
            idx = captured_cmds[0].index("--print-timeout")
            self.assertEqual(captured_cmds[0][idx + 1], "360s")

    def test_explicit_agy_cursor_overrides_never_fallback_to_excluded_deepseek(self) -> None:
        cfg = TribunalConfig(
            num_proposers=2,
            num_critics=3,
            seat_overrides={
                "chair": SeatModelSpec(provider_name="agy", model="gemini-4-hydrogen-high"),
                "proposer_1": SeatModelSpec(provider_name="agy", model="gemini-4-neon-high"),
                "proposer_2": SeatModelSpec(provider_name="cursor", model="grok-4.7-high"),
                "critic_1": SeatModelSpec(provider_name="agy", model="gemini-4-neon-xhigh"),
                "critic_2": SeatModelSpec(provider_name="cursor", model="grok-4.7-xhigh"),
                "critic_3": SeatModelSpec(provider_name="agy", model="gemini-4-carbon-high"),
            },
        )
        candidates = [
            {"provider_name": "deepseek", "model": "deepseek-v4-flash", "available": True, "headless_ready": True},
            {"provider_name": "minimax", "model": "minimax/MiniMax-M2.1", "available": True, "headless_ready": True},
            {"provider_name": "vertexai", "model": "gemini-3-flash-preview", "available": True, "headless_ready": True},
            {"provider_name": "agy", "model": "gemini-4-neon-high", "available": True, "headless_ready": True},
            {"provider_name": "cursor", "model": "auto", "available": True, "headless_ready": True},
        ]
        alloc = allocate_roster(tribunal_config=cfg, candidates=candidates)
        self.assertEqual(len(alloc.seats), 6)
        for seat in alloc.seats:
            self.assertIn(seat.provider_name, ("agy", "cursor"))
            fb_providers = {
                fb["provider_name"] if isinstance(fb, dict) else fb.split("/", 1)[0]
                for fb in seat.fallback_chain
            }
            self.assertNotIn("deepseek", fb_providers)
            self.assertNotIn("minimax", fb_providers)
            self.assertNotIn("vertexai", fb_providers)
            self.assertTrue(fb_providers.issubset({"agy", "cursor"}))

    def test_phase4_chair_synthesis_not_starved_after_elapsed_exceeds_max_duration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cli_chair = _ScriptedProvider(
                lambda m, t, mod, i: _MockResp(
                    json.dumps(
                        {
                            "neutral_question": "Q",
                            "ledger_updates": [],
                            "winning_proposal_id": "Proposal #A",
                            "recommended_plan": "Ship converged plan",
                        }
                    )
                ),
                is_cli_provider=True,
                timeout_sec=300.0,
            )
            coord = TribunalCoordinator(
                topic="Verify non-starved Stage 4 synthesis",
                case_id="case_no_starve",
                base_dir=tmp,
                workspace=tmp,
                config=TribunalConfig(max_duration_sec=180.0),
                providers={"*": cli_chair},
            )
            # Simulate wall clock already past max_duration_sec
            coord._start_monotonic = time.monotonic() - 250.0
            eff = coord._effective_timeout(provider=cli_chair, model="gemini-4-hydrogen-high")
            # Must NEVER shrink to 1.0s!
            self.assertGreaterEqual(eff, 300.0)

    def test_deepseek_dsml_xml_parsing_execution_and_sanitization(self) -> None:
        raw_dsml = (
            '<｜｜DSML｜｜ calls>\n'
            '<｜｜DSML｜｜ invoke name="grep_search">\n'
            '<｜｜DSML｜｜ parameter name="path" string="true">docs</｜｜DSML｜｜ parameter>\n'
            '<｜｜DSML｜｜ parameter name="pattern" string="true">DAU|D7</｜｜DSML｜｜ parameter>\n'
            '<｜｜DSML｜｜ parameter name="is_regex" string="false">true</｜｜DSML｜｜ parameter>\n'
            '</｜｜DSML｜｜ invoke>\n'
            '<｜｜DSML｜｜ invoke name="read_file">\n'
            '<｜｜DSML｜｜ parameter name="path" string="true">docs/GDD.md</｜｜DSML｜｜ parameter>\n'
            '<｜｜DSML｜｜ parameter name="limit" string="false">120</｜｜DSML｜｜ parameter>\n'
            '</｜｜DSML｜｜ invoke>\n'
            '</｜｜DSML｜｜ calls>'
        )
        calls, stripped = _parse_dsml_tool_calls(raw_dsml)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].name, "grep_search")
        self.assertEqual(calls[0].arguments["query"], "DAU|D7")
        self.assertTrue(calls[0].arguments["is_regex"])
        self.assertEqual(calls[1].name, "read_file")
        self.assertEqual(calls[1].arguments["path"], "docs/GDD.md")
        self.assertEqual(calls[1].arguments["limit"], 120)
        self.assertEqual(stripped, "")

        # _extract_think_and_clean strips both complete and truncated DSML blocks
        clean, think = _extract_think_and_clean(
            '<think>checking file</think>Clean answer<｜DSML｜function_calls><｜DSML｜invoke name="read_file">'
        )
        self.assertEqual(think, "checking file")
        self.assertEqual(clean, "Clean answer")

        # End-to-end Coordinator test: DeepSeek emits DSML -> tool executes -> clean JSON proposal returned
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "docs"
            docs_dir.mkdir()
            (docs_dir / "GDD.md").write_text("Target DAU = 10000, D7 >= 13%\n", encoding="utf-8")

            def ds_proposer_handler(msgs, tools, model, idx):
                if idx == 1:
                    return _MockResp(
                        '<｜｜DSML｜｜ calls>\n'
                        '<｜｜DSML｜｜ invoke name="read_file">\n'
                        '<｜｜DSML｜｜ parameter name="path" string="true">docs/GDD.md</｜｜DSML｜｜ parameter>\n'
                        '</｜｜DSML｜｜ invoke>\n'
                        '</｜｜DSML｜｜ calls>'
                    )
                # Verify read-only observation reached the model
                last_user = msgs[-1]["content"]
                self.assertIn("Target DAU = 10000", last_user)
                return _MockResp(
                    json.dumps(
                        {
                            "title": "Grounded GDD Plan",
                            "content": "Verified docs/GDD.md specifies DAU=10000 and D7>=13%.",
                            "evidence_refs": ["docs/GDD.md:1"],
                        }
                    )
                )

            def ok_handler(msgs, tools, model, idx):
                txt = msgs[-1]["content"]
                if "Stage 2" in txt:
                    return _MockResp(
                        json.dumps({"vote": "APPROVE", "score": 9.0, "preferred_proposal": "Proposal #A", "issues": []})
                    )
                return _MockResp(
                    json.dumps(
                        {
                            "neutral_question": "Review GDD",
                            "ledger_updates": [],
                            "material_flaw_found": False,
                            "summary": "OK",
                            "winning_proposal_id": "Proposal #A",
                            "recommended_plan": "Proceed with grounded GDD plan",
                        }
                    )
                )

            coord = TribunalCoordinator(
                topic="Review docs/GDD.md DAU plan",
                case_id="case_dsml_e2e",
                base_dir=tmp,
                workspace=tmp,
                config=TribunalConfig(num_proposers=1, num_critics=1, max_rounds=1),
                tool_guard=build_readonly_tool_guard(workspace=tmp, restrict_to_workspace=True),
                providers={
                    "proposer_1": _ScriptedProvider(ds_proposer_handler),
                    "*": _ScriptedProvider(ok_handler),
                },
            )
            verdict = asyncio.run(coord.run())
            self.assertEqual(verdict.outcome, VerdictOutcome.SURVIVED)
            self.assertEqual(len(coord.record.proposals), 1)
            prop_text = coord.record.proposals[0].content
            self.assertNotIn("DSML", prop_text)
            self.assertIn("DAU=10000", prop_text)

    def test_large_precedent_hints_compaction_and_untrimmed_proposals_in_critique_rebuttal(self) -> None:
        huge_blob = "历史评审详细上下文 " * 1200  # ~10,800 chars each
        bloated_brief = FramedBrief(
            case_id="case_bloated",
            raw_topic="评审目标：" + ("详细规范 " * 600),
            neutral_question="评估小游戏 GDD 是否支撑 10,000 DAU",
            decision_boundaries=["仅限只读代码取证"],
            hard_constraints=["微信主包 <= 4MB"],
            evaluation_criteria=["留存", "变现", "工程可行性"],
            workspace_context_summary="h5/game-data.mjs, docs/GDD.md",
            precedent_hints=[
                {
                    "case_id": f"case_old_{i}",
                    "topic": huge_blob,
                    "outcome": "DEADLOCK",
                    "score": 0.8,
                    "summary": huge_blob,
                    "metadata": {"case_id": f"case_old_{i}", "topic": huge_blob, "recommended_plan": huge_blob},
                }
                for i in range(3)
            ],
        )
        # Raw brief would have been > 60,000 chars!
        self.assertGreater(len(bloated_brief.model_dump_json()), 50_000)

        compact_critique_brief = _compact_brief_for_prompt(bloated_brief, include_raw_topic=False)
        self.assertLess(len(compact_critique_brief), 3_000)
        self.assertIn("case_old_0", compact_critique_brief)

        # PrecedentStore compacts even previously bloated entries on recall
        with tempfile.TemporaryDirectory() as tmp:
            store = PrecedentStore(base_dir=tmp)
            store.archive_verdict(
                VerdictReport(
                    case_id="case_prev_huge",
                    topic="小游戏 10000 DAU 评审 " + huge_blob,
                    outcome=VerdictOutcome.MODIFIED,
                    stop_reason="MAX_ROUNDS_REACHED",
                    recommended_plan="核心优化方案 " + huge_blob,
                    residual_risks=["风险 " + huge_blob for _ in range(5)],
                    total_rounds=2,
                    total_cost_usd=0.5,
                )
            )
            hits = store.recall_precedents("小游戏 10000 DAU 评审", top_k=3)
            self.assertEqual(len(hits), 1)
            self.assertLess(len(json.dumps(hits, ensure_ascii=False)), 1_500)

        # Smart middle-trimming in _render_messages_to_prompt preserves BOTH head & tail (proposals/instructions)
        rendered = _render_messages_to_prompt(
            [
                {"role": "system", "content": "SYSTEM_GUARD_HEADER"},
                {
                    "role": "user",
                    "content": (
                        "MIDDLE_AUX_CONTEXT " * 500
                        + "\nBlind Proposals: Proposal #A [CORE_PLAN_ALPHA] Proposal #B [CORE_PLAN_BETA]\n"
                        + "Return strict JSON matching CriticSubmission."
                    ),
                },
            ],
            max_chars=3000,
        )
        self.assertIn("SYSTEM_GUARD_HEADER", rendered)
        self.assertIn("Proposal #A [CORE_PLAN_ALPHA]", rendered)
        self.assertIn("Proposal #B [CORE_PLAN_BETA]", rendered)
        self.assertIn("Return strict JSON matching CriticSubmission.", rendered)

        # End-to-end Coordinator run with bloated precedents verifies Critics & Rebuttal see full proposals
        with tempfile.TemporaryDirectory() as tmp:
            store = PrecedentStore(base_dir=tmp)
            for i in range(3):
                store.archive_verdict(
                    VerdictReport(
                        case_id=f"case_hist_{i}",
                        topic="小游戏 10000 DAU " + ("详细背景 " * 500),
                        outcome=VerdictOutcome.DEADLOCK,
                        stop_reason="MAX_ROUNDS_REACHED",
                        recommended_plan="方案 " + ("细节 " * 500),
                        total_rounds=1,
                        total_cost_usd=0.2,
                    )
                )

            seen_critic_prompts: list[str] = []
            seen_rebuttal_prompts: list[str] = []

            def multi_round_handler(msgs, tools, model, idx):
                txt = msgs[-1]["content"]
                if "Stage 0:" in txt:
                    return _MockResp(json.dumps({"neutral_question": "评估 10000 DAU GDD"}))
                if "Stage 1" in txt:
                    return _MockResp(
                        json.dumps(
                            {
                                "title": "Proposal Alpha",
                                "content": "UNIQUE_PROPOSAL_BODY_TOKEN_98765: 深化前3分钟吞噬连击循环与分包裁剪。",
                                "evidence_refs": ["docs/GDD.md:1"],
                            }
                        )
                    )
                if "Stage 2" in txt:
                    seen_critic_prompts.append(txt)
                    if "Round 1" in txt:
                        return _MockResp(
                            json.dumps(
                                {
                                    "vote": "CONDITIONAL",
                                    "score": 6.5,
                                    "preferred_proposal": "Proposal #A",
                                    "issues": [
                                        {
                                            "issue_id": "iss_r1",
                                            "target_proposal": "Proposal #A",
                                            "severity": "MAJOR",
                                            "claim": "需补充次留验证关卡参数",
                                            "evidence": "docs/GDD.md:10",
                                        }
                                    ],
                                }
                            )
                        )
                    return _MockResp(
                        json.dumps(
                            {
                                "vote": "APPROVE",
                                "score": 8.8,
                                "preferred_proposal": "Proposal #A",
                                "issues": [],
                                "vote_change_justification": "Rebuttal addressed iss_r1.",
                            }
                        )
                    )
                if "Targeted Rebuttal" in txt:
                    seen_rebuttal_prompts.append(txt)
                    return _MockResp(
                        json.dumps(
                            {
                                "content": "已补齐次留验证关卡参数表。",
                                "patch_notes": ["iss_r1: 补齐第1-3关时长与掉落参数"],
                            }
                        )
                    )
                if "Stage 3" in txt:
                    if "Round 2" in txt:
                        return _MockResp(
                            json.dumps(
                                {
                                    "ledger_updates": [{"issue_id": "iss_r1", "status": "RESOLVED"}],
                                    "round_summary": "Converged.",
                                }
                            )
                        )
                    return _MockResp(json.dumps({"ledger_updates": [], "round_summary": "Needs rebuttal."}))
                return _MockResp(
                    json.dumps(
                        {
                            "winning_proposal_id": "Proposal #A",
                            "recommended_plan": "Ship converged GDD",
                        }
                    )
                )

            coord = TribunalCoordinator(
                topic="小游戏 10000 DAU 方案评审",
                case_id="case_untrimmed_proposals",
                base_dir=tmp,
                workspace=tmp,
                config=TribunalConfig(num_proposers=1, num_critics=1, max_rounds=2, enable_steelman=False),
                providers={"*": _ScriptedProvider(multi_round_handler, is_cli_provider=True)},
            )
            verdict = asyncio.run(coord.run())
            self.assertEqual(verdict.outcome, VerdictOutcome.MODIFIED)
            self.assertGreaterEqual(len(seen_critic_prompts), 2)
            self.assertIn("UNIQUE_PROPOSAL_BODY_TOKEN_98765", seen_critic_prompts[0])
            self.assertGreaterEqual(len(seen_rebuttal_prompts), 1)
            self.assertIn("UNIQUE_PROPOSAL_BODY_TOKEN_98765", seen_rebuttal_prompts[0])

    def test_agy_large_prompt_uses_stream_json_stdin_and_retries_sse_eof(self) -> None:
        # SSE EOF error from live run must be recognized as transient
        sse_eof_err = (
            'API error (attempt 1): request failed: '
            'Post "https://daily-cloudcode-pa.googleapis.com/v1internal:streamGenerateContent?alt=sse": EOF'
        )
        self.assertTrue(_is_transient_cli_error(sse_eof_err))

        captured_cmds: list[list[str]] = []
        captured_stdins: list[bytes | None] = []
        attempts = {"n": 0}

        class _FakeProc:
            def __init__(self, rc: int, out: str, err: str) -> None:
                self.returncode = rc
                self._out = out.encode("utf-8")
                self._err = err.encode("utf-8")

            async def communicate(self, input=None):
                captured_stdins.append(input)
                return self._out, self._err

        async def _fake_agy_stream(*cmd, **kwargs):
            captured_cmds.append(list(cmd))
            attempts["n"] += 1
            if attempts["n"] == 1:
                return _FakeProc(1, "", sse_eof_err + "\n")
            ndjson = (
                json.dumps({"event": "init", "conversation_id": "c1"})
                + "\n"
                + json.dumps(
                    {
                        "event": "result",
                        "result": {
                            "status": "SUCCESS",
                            "response": '{"vote": "APPROVE", "score": 9.0, "issues": []}',
                            "usage": {"input_tokens": 5000, "output_tokens": 50, "total_tokens": 5050},
                        },
                    }
                )
                + "\n"
            )
            return _FakeProc(0, ndjson, "")

        with tempfile.TemporaryDirectory() as tmp:
            agy = AgyCLIProvider(default_model="gemini-4-carbon-high", project_path=tmp, binary_path="agy.exe")
            agy._CLI_RETRY_DELAYS = (0.01, 0.01)
            large_user_msg = ("A" * 25_000) + "\nTAIL_PROPOSAL_MARKER_XYZ"
            with patch(
                "nanomate_ext.tribunal.cli_providers.asyncio.create_subprocess_exec",
                side_effect=_fake_agy_stream,
            ):
                resp = asyncio.run(agy.chat_with_retry([{"role": "user", "content": large_user_msg}]))

        self.assertEqual(attempts["n"], 2)
        self.assertEqual(resp.finish_reason, "stop")
        self.assertIn("APPROVE", resp.content or "")
        self.assertEqual(resp.usage.get("total_tokens"), 5050)
        # Must have used stream-json stdin instead of --print= argv
        self.assertIn("--input-format", captured_cmds[0])
        self.assertIn("stream-json", captured_cmds[0])
        self.assertFalse(any(arg.startswith("--print=") for arg in captured_cmds[0]))
        stdin_obj = json.loads((captured_stdins[0] or b"{}").decode("utf-8"))
        self.assertEqual(stdin_obj.get("event"), "user")
        self.assertIn("TAIL_PROPOSAL_MARKER_XYZ", stdin_obj["message"]["content"])

    def test_default_simplified_chinese_language_enforced_across_all_stages(self) -> None:
        from nanomate_ext.tribunal.presets import list_presets

        # Default TribunalConfig and all 12 presets default to zh-CN
        self.assertEqual(TribunalConfig().language, "zh-CN")
        for preset_item in list_presets():
            self.assertEqual(preset_item["config"]["language"], "zh-CN")

        # CLI headless guard also reinforces default Simplified Chinese output policy
        cli_rendered = _render_messages_to_prompt([{"role": "user", "content": "Hello"}])
        self.assertIn("简体中文", cli_rendered)

        # Capture prompts across Stage 0 Opening, Stage 1 Proposal, Stage 2 Critique,
        # Stage 3 Gate Eval, Rebuttal, and Stage 4 Final Verdict
        stage_prompts: dict[str, tuple[str, str]] = {}

        def capture_handler(msgs, tools, model, idx):
            sys_txt = msgs[0]["content"]
            usr_txt = msgs[-1]["content"]
            if "Stage 0:" in usr_txt:
                stage_prompts["opening"] = (sys_txt, usr_txt)
                return _MockResp(json.dumps({"neutral_question": "评审方案"}))
            if "Stage 1" in usr_txt:
                stage_prompts["proposal"] = (sys_txt, usr_txt)
                return _MockResp(json.dumps({"title": "方案A", "content": "初始提案内容"}))
            if "Stage 2" in usr_txt:
                if "Round 1" in usr_txt:
                    stage_prompts["critique_r1"] = (sys_txt, usr_txt)
                    return _MockResp(
                        json.dumps(
                            {
                                "vote": "CONDITIONAL",
                                "score": 6.0,
                                "preferred_proposal": "Proposal #A",
                                "issues": [
                                    {
                                        "issue_id": "iss_cn_1",
                                        "target_proposal": "Proposal #A",
                                        "severity": "MAJOR",
                                        "claim": "缺少回退策略",
                                        "evidence": "config.py:1",
                                    }
                                ],
                            }
                        )
                    )
                stage_prompts["critique_r2"] = (sys_txt, usr_txt)
                return _MockResp(
                    json.dumps(
                        {
                            "vote": "APPROVE",
                            "score": 9.0,
                            "preferred_proposal": "Proposal #A",
                            "issues": [],
                            "vote_change_justification": "已补充回退策略",
                        }
                    )
                )
            if "Targeted Rebuttal" in usr_txt:
                stage_prompts["rebuttal"] = (sys_txt, usr_txt)
                return _MockResp(json.dumps({"content": "补充回退策略", "patch_notes": ["iss_cn_1: 已补齐"]}))
            if "Stage 3" in usr_txt:
                stage_prompts["gate_eval"] = (sys_txt, usr_txt)
                if "Round 2" in usr_txt:
                    return _MockResp(
                        json.dumps(
                            {
                                "ledger_updates": [
                                    {"issue_id": "iss_cn_1", "status": "RESOLVED", "resolution_note": "已解决"}
                                ],
                                "round_summary": "达成一致",
                            }
                        )
                    )
                return _MockResp(json.dumps({"ledger_updates": [], "round_summary": "待修订"}))
            if "Stage 4" in usr_txt:
                stage_prompts["final_verdict"] = (sys_txt, usr_txt)
                return _MockResp(
                    json.dumps({"winning_proposal_id": "Proposal #A", "recommended_plan": "按方案A落地"})
                )
            return _MockResp("{}")

        with tempfile.TemporaryDirectory() as tmp:
            coord = TribunalCoordinator(
                topic="Verify default Chinese output enforcement",
                case_id="case_zh_default",
                base_dir=tmp,
                workspace=tmp,
                config=TribunalConfig(num_proposers=1, num_critics=1, max_rounds=2, enable_steelman=False),
                providers={"*": _ScriptedProvider(capture_handler)},
            )
            verdict = asyncio.run(coord.run())
            self.assertEqual(verdict.outcome, VerdictOutcome.MODIFIED)

        for stage_key in ("opening", "proposal", "critique_r1", "gate_eval", "rebuttal", "final_verdict"):
            self.assertIn(stage_key, stage_prompts, f"Missing stage prompt: {stage_key}")
            sys_txt, usr_txt = stage_prompts[stage_key]
            for blob in (sys_txt, usr_txt):
                self.assertIn("简体中文", blob, f"Missing 简体中文 directive in {stage_key}")
                self.assertIn("zh-CN", blob, f"Missing zh-CN tag in {stage_key}")
                self.assertIn("claim/evidence/resolution_note", blob, f"Missing Issue Ledger fields in {stage_key}")
                self.assertIn("APPROVE", blob, f"Missing enum preservation rule in {stage_key}")

        # Also verify Steelman stage & explicit language override (e.g. en-US)
        steelman_prompts: list[tuple[str, str]] = []

        def fast_path_en_handler(msgs, tools, model, idx):
            sys_txt, usr_txt = msgs[0]["content"], msgs[-1]["content"]
            if "Perform mandatory Steelman" in usr_txt:
                steelman_prompts.append((sys_txt, usr_txt))
                return _MockResp(json.dumps({"material_flaw_found": False, "summary": "OK"}))
            if "Stage 2" in usr_txt:
                return _MockResp(
                    json.dumps({"vote": "APPROVE", "score": 9.0, "preferred_proposal": "Proposal #A", "issues": []})
                )
            return _MockResp(
                json.dumps(
                    {
                        "neutral_question": "Q",
                        "title": "Plan",
                        "content": "Plan content",
                        "ledger_updates": [],
                        "winning_proposal_id": "Proposal #A",
                        "recommended_plan": "Ship",
                    }
                )
            )

        with tempfile.TemporaryDirectory() as tmp:
            coord_en = TribunalCoordinator(
                topic="Explicit English override test",
                case_id="case_en_override",
                base_dir=tmp,
                workspace=tmp,
                config=TribunalConfig(num_proposers=1, num_critics=1, max_rounds=1, language="en-US"),
                providers={"*": _ScriptedProvider(fast_path_en_handler)},
            )
            asyncio.run(coord_en.run())
            self.assertEqual(len(steelman_prompts), 1)
            self.assertIn("Language Policy: en-US", steelman_prompts[0][1])
            self.assertIn("claim/evidence/resolution_note", steelman_prompts[0][1])

    def test_list_cases_returns_enriched_history_metadata_and_legacy_timestamp_fallback(self) -> None:
        import sys

        root_dir = Path(__file__).resolve().parents[2]
        backend_dir = root_dir / "backend"
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))
        from app.services.tribunal_service import TribunalService
        from nanomate_ext.tribunal.schemas import TribunalCaseRecord, TribunalStage

        with tempfile.TemporaryDirectory() as tmp:
            svc = TribunalService(base_dir=tmp)
            # 1. Completed case with verdict + hitl_decision
            rec = TribunalCaseRecord(
                case_id="case_rich_hist",
                topic="微信小游戏 10000 DAU 评审",
                preset="game_minigame_hybrid",
                stage=TribunalStage.FINAL_VERDICT,
                verdict=VerdictReport(
                    case_id="case_rich_hist",
                    topic="微信小游戏 10000 DAU 评审",
                    outcome=VerdictOutcome.MODIFIED,
                    stop_reason="APPROVAL_RATIO_MET(100%>=75%) & ZERO_OPEN_BLOCKERS",
                    winning_proposal_id="Proposal #A",
                    winning_proposal_summary="优先关闭 P0 合规项与 TTFI 优化，再以 CPI<=0.23 开启买量验证。",
                    recommended_plan="分三步落地改造。",
                    total_rounds=2,
                    total_cost_usd=1.42,
                    total_tokens=980000,
                    hitl_required=False,
                ),
                hitl_decision={"decision": "approve", "note": "已批准", "resolved_at": "2026-11-28T10:00:00Z"},
                created_at="2026-11-28T09:00:00Z",
                updated_at="2026-11-28T09:30:00Z",
            )
            svc._get_ledger("case_rich_hist").save_case(rec)

            # 2. Legacy case.json missing created_at / updated_at -> falls back to board.jsonl ts
            legacy_dir = Path(tmp) / "case_legacy_ts"
            legacy_dir.mkdir(parents=True)
            (legacy_dir / "case.json").write_text(
                json.dumps(
                    {
                        "case_id": "case_legacy_ts",
                        "topic": "Legacy case without timestamps",
                        "preset": "default",
                        "stage": "OPENING",
                    }
                ),
                encoding="utf-8",
            )
            (legacy_dir / "board.jsonl").write_text(
                json.dumps(
                    {
                        "seq": 1,
                        "ts": "2026-11-20T08:15:00Z",
                        "case_id": "case_legacy_ts",
                        "stage": "OPENING",
                        "event_type": "OPENING",
                        "payload": {},
                    }
                )
                + "\n",
                encoding="utf-8",
            )

            items = {c["case_id"]: c for c in svc.list_cases()}
            rich = items["case_rich_hist"]
            self.assertEqual(rich["status"], "completed")
            self.assertEqual(rich["outcome"], "MODIFIED")
            self.assertEqual(rich["recommended_winner"], "Proposal #A")
            self.assertIn("优先关闭 P0 合规项", rich["verdict_summary"])
            self.assertEqual(rich["hitl_decision"]["decision"], "approve")
            self.assertEqual(rich["current_round"], 2)
            self.assertEqual(rich["total_cost_usd"], 1.42)
            self.assertEqual(rich["created_at"], "2026-11-28T09:00:00Z")
            self.assertTrue(rich["updated_at"])

            legacy = items["case_legacy_ts"]
            self.assertEqual(legacy["created_at"], "2026-11-20T08:15:00Z")
            self.assertEqual(legacy["updated_at"], "2026-11-20T08:15:00Z")
            self.assertEqual(legacy["status"], "idle")
            self.assertIsNone(legacy["outcome"])
            self.assertIsNone(legacy["recommended_winner"])

    def test_stream_delta_recovery_prose_critic_repair_and_no_auto_fallback(self) -> None:
        from nanomate_ext.tribunal.cli_providers import _extract_agy_stream_text_deltas

        sample_stream = "\n".join(
            [
                json.dumps(
                    {
                        "event": "step_update",
                        "step_update": {
                            "step_type": "agent_response",
                            "text_delta": '{"vote":"APPROVE",',
                        },
                    }
                ),
                json.dumps(
                    {
                        "event": "step_update",
                        "step_update": {
                            "step_type": "agent_response",
                            "text_delta": '"score":9.2,"issues":[]}',
                        },
                    }
                ),
                json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": ""}}),
            ]
        )
        recovered = _extract_agy_stream_text_deltas(sample_stream)
        self.assertEqual(json.loads(recovered)["vote"], "APPROVE")

        cfg = TribunalConfig(
            num_proposers=2,
            num_critics=3,
            seat_overrides={
                "chair": SeatModelSpec(provider_name="agy", model="gemini-4-hydrogen-high"),
                "proposer_1": SeatModelSpec(provider_name="agy", model="gemini-4-neon-high"),
                "proposer_2": SeatModelSpec(provider_name="cursor", model="grok-4.7-high"),
                "critic_1": SeatModelSpec(provider_name="agy", model="gemini-4-neon-xhigh"),
                "critic_2": SeatModelSpec(provider_name="cursor", model="grok-4.7-xhigh"),
                "critic_3": SeatModelSpec(provider_name="agy", model="gemini-4-carbon-high"),
            },
        )
        candidates = [
            {"provider_name": "agy", "model": "gemini-4-neon-high", "available": True, "headless_ready": True},
            {"provider_name": "cursor", "model": "auto", "available": True, "headless_ready": True},
        ]
        alloc = allocate_roster(tribunal_config=cfg, candidates=candidates)
        for s in alloc.seats:
            fb_models = {
                (fb["model"] if isinstance(fb, dict) else fb.split("/", 1)[-1])
                for fb in s.fallback_chain
            }
            self.assertNotIn("auto", fb_models)

        with tempfile.TemporaryDirectory() as tmp:
            def prose_then_json_handler(msgs, tools, mod, idx):
                utxt = msgs[-1]["content"]
                if "Stage 2 (" in utxt:
                    return _MockResp("### 评审意见\n全部阻断项均已解决，建议通过 Proposal #A，评分 9.0。")
                if "Your previous review response was prose" in utxt:
                    return _MockResp(
                        json.dumps(
                            {
                                "vote": "APPROVE",
                                "score": 9.0,
                                "preferred_proposal": "Proposal #A",
                                "issues": [],
                            }
                        )
                    )
                if "Stage 1 (" in utxt:
                    return _MockResp(json.dumps({"title": "Plan", "content": "Solid plan"}))
                return _MockResp(
                    json.dumps(
                        {
                            "neutral_question": "Q",
                            "ledger_updates": [],
                            "winning_proposal_id": "Proposal #A",
                            "recommended_plan": "Done",
                        }
                    )
                )

            coord = TribunalCoordinator(
                topic="Prose critic repair check",
                case_id="case_prose_repair",
                base_dir=tmp,
                workspace=tmp,
                config=TribunalConfig(max_rounds=1, min_approval_ratio=0.75),
                default_provider=_ScriptedProvider(prose_then_json_handler),
                candidates=[
                    {"provider_name": "openai", "model": "gpt-4.1", "available": True, "headless_ready": True},
                    {"provider_name": "anthropic", "model": "claude-sonnet-4-5", "available": True, "headless_ready": True},
                ],
            )
            verdict = asyncio.run(coord.run())
            self.assertEqual(verdict.outcome.value, "SURVIVED")
            self.assertGreaterEqual(coord.snapshot.approval_ratio, 1.0)


if __name__ == "__main__":
    unittest.main()
