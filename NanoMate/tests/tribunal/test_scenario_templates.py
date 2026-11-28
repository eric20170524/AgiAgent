"""Tests for 12-preset scenario_templates.yaml hydration, roster routing, coordinator injection, and API."""

from __future__ import annotations

import asyncio, importlib.util, json, sys, tempfile, types, unittest
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for _p in (ROOT_DIR, ROOT_DIR / "backend", ROOT_DIR / "nanobot_core"):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

_inj = importlib.util.find_spec("pydantic_settings") is None
if _inj:
    import pydantic

    sys.modules["pydantic_settings"] = types.SimpleNamespace(BaseSettings=pydantic.BaseModel)  # type: ignore[assignment]
try:
    import main as backend_main  # noqa: E402
finally:
    if _inj:
        sys.modules.pop("pydantic_settings", None)

from fastapi.testclient import TestClient  # noqa: E402
from app.services.tribunal_service import TribunalService, get_tribunal_service  # noqa: E402
from nanomate_ext.tribunal.coordinator import TribunalCoordinator  # noqa: E402
from nanomate_ext.tribunal.presets import get_preset, list_preset_groups, list_presets  # noqa: E402
from nanomate_ext.tribunal.roster_router import RosterRouter  # noqa: E402
from nanomate_ext.tribunal.sandbox_guard import READONLY_TOOL_WHITELIST  # noqa: E402

EXPECTED_SPECS = {
    "default": (2, 2, 3, 0.35, 0.75, True, False, False),
    "architecture_review": (2, 3, 4, 0.65, 0.75, False, False, False),
    "high_risk_ops": (1, 3, 2, 0.40, 1.00, False, True, True),
    "tech_selection": (3, 2, 3, 0.50, 0.75, False, False, False),
    "game_minigame_hybrid": (2, 3, 3, 0.45, 0.75, False, False, False),
    "game_indie_buyout": (2, 3, 3, 0.50, 0.75, False, False, False),
    "game_live_gaas": (2, 3, 4, 0.65, 0.75, False, False, False),
    "game_multiplayer_pvp": (2, 3, 4, 0.60, 0.75, False, False, False),
    "game_aaa_production": (2, 3, 4, 0.75, 0.75, False, False, False),
    "game_economy_numeric": (2, 2, 3, 0.50, 0.80, False, False, False),
    "game_level_performance": (2, 2, 3, 0.45, 0.75, False, False, False),
    "game_compliance_ai_gate": (1, 3, 2, 0.45, 1.00, False, True, True),
}


@dataclass
class _Resp:
    content: str
    tool_calls: list[Any] = field(default_factory=list)
    finish_reason: str = "stop"
    usage: dict[str, int] = field(default_factory=lambda: {"prompt_tokens": 20, "completion_tokens": 10})
    reasoning_content: Optional[str] = None


class _Provider:
    def __init__(self, with_major: bool = False) -> None:
        self.with_major = with_major
        self.prompts: list[str] = []

    async def chat_with_retry(self, messages: list[dict[str, Any]], **kwargs: Any) -> _Resp:
        txt = messages[-1]["content"]
        self.prompts.append(txt)
        if "Stage 0:" in txt:
            return _Resp(json.dumps({"neutral_question": "Q", "decision_boundaries": [], "hard_constraints": [], "evaluation_criteria": ["Safety"]}))
        if "Stage 1" in txt:
            return _Resp(json.dumps({"title": "Plan", "content": "Safe plan", "evidence_refs": []}))
        if "Stage 2" in txt:
            issues = [{"issue_id": "maj_1", "target_proposal": "Proposal #A", "severity": "MAJOR", "claim": "AI cost near cap", "evidence": "budget:1"}] if self.with_major else []
            return _Resp(json.dumps({"vote": "APPROVE", "score": 8.0, "preferred_proposal": "Proposal #A", "issues": issues}))
        if "Stage 3" in txt:
            return _Resp(json.dumps({"ledger_updates": [], "round_summary": "Done"}))
        if "Steelman" in txt:
            return _Resp(json.dumps({"material_flaw_found": False, "counter_arguments": [], "mitigations_required": [], "summary": "OK"}))
        if "Stage 4" in txt:
            return _Resp(json.dumps({"winning_proposal_id": "Proposal #A", "winning_proposal_summary": "Plan", "recommended_plan": "Ship"}))
        return _Resp("{}")


class TestScenarioTemplates(unittest.TestCase):
    def test_catalog_groups_and_all_12_presets(self) -> None:
        groups = list_preset_groups()
        group_ids = [g["group_id"] for g in groups]
        self.assertEqual(group_ids, ["engineering_ops", "game_genre_gdd", "game_specialized_gate"])
        presets = list_presets()
        self.assertEqual({p["name"] for p in presets}, set(EXPECTED_SPECS))
        for item in presets:
            self.assertIn(item["group_id"], group_ids)
        for name, exp in EXPECTED_SPECS.items():
            c = get_preset(name)
            actual = (c.num_proposers, c.num_critics, c.max_rounds, c.max_cost_usd, c.min_approval_ratio, c.enable_fast_path, c.hitl_escalation, c.escalate_to_hitl_on_any_open_major)
            self.assertEqual(actual, exp, f"Mismatch for preset {name}")

    def test_roster_router_hydrates_critic_metadata_and_readonly_tools(self) -> None:
        cfg = get_preset("game_compliance_ai_gate")
        alloc = RosterRouter().allocate(
            tribunal_config=cfg,
            candidates=[{"provider_name": "openai", "model": "gpt-4.1", "family": "openai"}],
        )
        critics = [s for s in alloc.seats if s.seat_id.startswith("critic_")]
        self.assertEqual(len(critics), 3)
        for seat in critics:
            self.assertTrue(seat.persona and seat.assigned_tier and seat.allowed_tools)
            self.assertTrue(set(seat.allowed_tools).issubset(READONLY_TOOL_WHITELIST))
        self.assertEqual(critics[2].assigned_tier, "P2_UNIT_ECONOMICS")
        self.assertIn("grep_search", critics[2].allowed_tools)

    def test_coordinator_hydration_injection_and_open_major_hitl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p1 = _Provider(with_major=False)
            coord1 = TribunalCoordinator(topic="Review minigame GDD", preset="game_minigame_hybrid", base_dir=tmp, default_provider=p1, workspace=tmp)
            asyncio.run(coord1.run())
            s0, s2 = next(x for x in p1.prompts if "Stage 0:" in x), next(x for x in p1.prompts if "Stage 2" in x)
            for token in ("Chair Framing Guidance:", "CONSTRAINED_MINIGAME_WEB", "Waiver Rules:"):
                self.assertIn(token, s0)
            for token in ("Priority Stack", "Waiver Rules"):
                self.assertIn(token, s2)

            p2 = _Provider(with_major=True)
            coord2 = TribunalCoordinator(topic="Dual-skin AI cost check", preset="game_compliance_ai_gate", base_dir=tmp, default_provider=p2, workspace=tmp)
            verdict = asyncio.run(coord2.run())
            self.assertTrue(verdict.hitl_required)
            self.assertIn("escalate_to_hitl_on_any_open_major", verdict.hitl_reason or "")

    def test_api_presets_returns_12_presets_and_3_groups(self) -> None:
        fake_cli = MagicMock(gateway_status=MagicMock(return_value={"running": True, "pid": 12345}), gateway_stop=AsyncMock(), agent_stop=AsyncMock())
        with tempfile.TemporaryDirectory() as tmp:
            cfg = SimpleNamespace(workspace_path=Path(tmp), channels=SimpleNamespace(), providers=SimpleNamespace(), agents=SimpleNamespace(defaults=SimpleNamespace(model="openai/gpt-4.1", provider="auto")), tools=SimpleNamespace(exec=SimpleNamespace(enable=True, timeout=60, path_append=""), restrict_to_workspace=True))
            svc = TribunalService(base_dir=Path(tmp), nanobot_config=cfg, default_provider=_Provider())
            orig = dict(backend_main.app.dependency_overrides)
            backend_main.app.dependency_overrides[get_tribunal_service] = lambda: svc
            try:
                with patch("app.services.nanobot.get_cli", return_value=fake_cli), patch("app.services.license_service.check_local_license", return_value=True), TestClient(backend_main.app) as client:
                    resp = client.get("/api/v1/tribunal/presets")
                self.assertEqual(resp.status_code, 200)
                data = resp.json()
                self.assertEqual(len(data["presets"]), 12)
                self.assertEqual([g["group_id"] for g in data["groups"]], ["engineering_ops", "game_genre_gdd", "game_specialized_gate"])
            finally:
                backend_main.app.dependency_overrides = orig


if __name__ == "__main__":
    unittest.main()
