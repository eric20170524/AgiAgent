"""Unit tests for ReadOnlyToolGuard sandbox and cross-family RosterRouter."""

from __future__ import annotations

import asyncio
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from nanomate_ext.tribunal.cli_providers import (
    AgyCLIProvider,
    CursorCLIProvider,
    _is_grok_agent_binary,
    _parse_cursor_models,
    clear_cli_detection_cache,
    detect_cursor_cli,
)
from nanomate_ext.tribunal.roster_router import (
    RosterRouter,
    allocate_roster,
    anonymize_proposals,
    detect_model_family,
    discover_configured_providers,
    reveal_identities,
    to_blind_proposals_view,
)
from nanomate_ext.tribunal.sandbox_guard import (
    BLOCKED_TOOL_NAMES,
    READONLY_TOOL_WHITELIST,
    ReadOnlyToolGuard,
    SandboxViolationError,
    build_readonly_tool_guard,
    filter_readonly_registry,
    is_readonly_tool,
)
from nanomate_ext.tribunal.schemas import (
    ProposalSubmission,
    SeatModelSpec,
    SeatRole,
    TribunalConfig,
)


class _DummyTool:
    def __init__(self, name: str) -> None:
        self.name = name

    def to_schema(self) -> dict:
        return {"type": "function", "function": {"name": self.name, "parameters": {"type": "object"}}}


class _FakeRegistry:
    def __init__(self) -> None:
        self._tools = {
            name: _DummyTool(name)
            for name in (
                "read_file",
                "list_dir",
                "glob_files",
                "grep_search",
                "web_search",
                "web_fetch",
                "search_history",
                "write_file",
                "edit_file",
                "exec",
                "crucible_code_executor",
                "spawn",
                "message",
            )
        }
        self.executed: list[str] = []

    @property
    def tool_names(self) -> list[str]:
        return list(self._tools.keys())

    def has(self, name: str) -> bool:
        return name in self._tools

    def get(self, name: str):
        return self._tools.get(name)

    def get_definitions(self, allowed_tools=None):
        allowed = set(allowed_tools) if allowed_tools is not None else None
        return [
            t.to_schema()
            for n, t in self._tools.items()
            if allowed is None or n in allowed
        ]

    async def execute(self, name: str, params: dict, **kwargs):
        self.executed.append(name)
        return f"executed:{name}"


class TestSandboxAndRoster(unittest.TestCase):
    def test_readonly_whitelist_and_blocked_tools(self) -> None:
        for ro in READONLY_TOOL_WHITELIST:
            self.assertTrue(is_readonly_tool(ro))
        for blocked in ("write_file", "edit_file", "exec", "crucible", "crucible_code_executor", "spawn", "message"):
            self.assertIn(blocked, BLOCKED_TOOL_NAMES)
            self.assertFalse(is_readonly_tool(blocked))
        self.assertFalse(is_readonly_tool("mcp_server_write"))

    def test_readonly_tool_guard_blocks_mutations_and_exec(self) -> None:
        fake = _FakeRegistry()
        guard = filter_readonly_registry(fake)

        self.assertEqual(set(guard.tool_names), set(READONLY_TOOL_WHITELIST))
        def_names = {d["function"]["name"] for d in guard.get_definitions()}
        self.assertEqual(def_names, set(READONLY_TOOL_WHITELIST))
        self.assertNotIn("write_file", def_names)
        self.assertNotIn("exec", def_names)
        self.assertNotIn("crucible_code_executor", def_names)

        # Blocked calls do not reach underlying registry
        for tool_name in ("write_file", "edit_file", "exec", "crucible", "crucible_code_executor"):
            res = asyncio.run(guard.execute(tool_name, {"path": "a.txt"}))
            self.assertIn("blocked", str(res).lower())
        self.assertEqual(fake.executed, [])

        # Strict raise_on_block raises SandboxViolationError
        strict_guard = ReadOnlyToolGuard(fake, raise_on_block=True)
        with self.assertRaises(SandboxViolationError):
            asyncio.run(strict_guard.execute("write_file", {}))
        with self.assertRaises(SandboxViolationError):
            strict_guard.register(_DummyTool("write_file"))
        with self.assertRaises(SandboxViolationError):
            strict_guard.unregister("read_file")

        # Read-only execution passes through
        ok_res = asyncio.run(guard.execute("read_file", {"path": "x.py"}))
        self.assertEqual(ok_res, "executed:read_file")
        self.assertEqual(fake.executed, ["read_file"])

    def test_build_readonly_tool_guard_real_file_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "sample.txt"
            target.write_text("hello tribunal", encoding="utf-8")
            guard = build_readonly_tool_guard(workspace=tmp, restrict_to_workspace=True)
            self.assertTrue(guard.has("read_file"))
            self.assertFalse(guard.has("write_file"))
            out = asyncio.run(guard.execute("read_file", {"path": "sample.txt"}))
            self.assertIn("hello tribunal", str(out))
            blocked = asyncio.run(guard.execute("exec", {"command": "whoami"}))
            self.assertIn("blocked", str(blocked).lower())

    def test_cross_family_allocation_and_degraded_fallback(self) -> None:
        self.assertEqual(detect_model_family("openrouter", "anthropic/claude-sonnet-4-5"), "anthropic")
        self.assertEqual(detect_model_family("gemini", "gemini-2.5-pro"), "google")
        self.assertEqual(detect_model_family("openai", "gpt-4.1"), "openai")
        self.assertEqual(detect_model_family("deepseek", "deepseek-reasoner"), "deepseek")
        self.assertEqual(detect_model_family("dashscope", "qwen-max"), "qwen")

        candidates_5 = [
            {"provider_name": "anthropic", "model": "claude-sonnet-4-5"},
            {"provider_name": "openai", "model": "gpt-4.1"},
            {"provider_name": "gemini", "model": "gemini-2.5-pro"},
            {"provider_name": "deepseek", "model": "deepseek-chat"},
            {"provider_name": "dashscope", "model": "qwen-max"},
        ]
        alloc = allocate_roster(
            tribunal_config=TribunalConfig(num_proposers=2, num_critics=2),
            candidates=candidates_5,
        )
        self.assertFalse(alloc.degraded)
        self.assertEqual(len(alloc.seats), 5)
        self.assertEqual(len({s.family for s in alloc.seats}), 5)

        # Fallback chains prefer distinct families first
        chair = next(s for s in alloc.seats if s.role == SeatRole.CHAIR)
        self.assertEqual(len(chair.fallback_chain), 4)
        self.assertTrue(all(fb["family"] != chair.family for fb in chair.fallback_chain))

        # Degraded scenario (< N families) prioritizes cross-side separation and emits audit note
        fake_cfg = SimpleNamespace(
            providers=SimpleNamespace(
                anthropic=SimpleNamespace(api_key="sk-ant-test", api_base=None, model="claude-sonnet-4-5"),
                deepseek=SimpleNamespace(api_key="sk-ds-test", api_base=None, model="deepseek-chat"),
            ),
            agents=SimpleNamespace(defaults=SimpleNamespace(model="claude-sonnet-4-5", provider="auto")),
        )
        degraded = RosterRouter(config=fake_cfg).allocate(
            TribunalConfig(num_proposers=2, num_critics=2)
        )
        self.assertTrue(degraded.degraded)
        self.assertTrue(any("DEGRADED_HETEROGENEITY" in n for n in degraded.audit_notes))

    def test_anonymize_blind_view_and_reveal(self) -> None:
        alloc = allocate_roster(
            candidates=[
                {"provider_name": "anthropic", "model": "claude-sonnet-4-5"},
                {"provider_name": "openai", "model": "gpt-4.1"},
                {"provider_name": "gemini", "model": "gemini-2.5-pro"},
                {"provider_name": "deepseek", "model": "deepseek-chat"},
                {"provider_name": "dashscope", "model": "qwen-max"},
            ]
        )
        p1 = ProposalSubmission(seat_id="proposer_1", title="P1", content="Use Redis")
        p2 = ProposalSubmission(seat_id="proposer_2", title="P2", content="Use Postgres")
        anon, anon_map = anonymize_proposals([p1, p2], rng=random.Random(42))

        self.assertEqual([p.anon_id for p in anon], ["Proposal #A", "Proposal #B"])
        self.assertEqual(set(anon_map.values()), {"proposer_1", "proposer_2"})

        blind = to_blind_proposals_view(anon)
        for item in blind:
            self.assertNotIn("seat_id", item)
            self.assertNotIn("provider_name", item)

        revealed = reveal_identities(anon_map, alloc.seats)
        self.assertEqual(set(revealed.keys()), {"Proposal #A", "Proposal #B"})
        for label, info in revealed.items():
            self.assertEqual(info["seat_id"], anon_map[label])
            self.assertIn(info["family"], ("anthropic", "openai", "google", "deepseek", "qwen"))

    def test_role_overrides_project_sync_and_cli_providers(self) -> None:
        cfg = TribunalConfig(
            project_path="D:/Projects/SampleRepo",
            role_overrides={
                "CHAIR": SeatModelSpec(provider_name="agy", model="gemini-4-neon-high"),
                "proposer": SeatModelSpec(provider_name="agy", model="claude-sonnet-5-5-high"),
                "critic": SeatModelSpec(provider_name="openai", model="gpt-4.1"),
            },
            seat_overrides={
                "critic_2": SeatModelSpec(provider_name="deepseek", model="deepseek-reasoner"),
            },
        )
        self.assertEqual(cfg.workspace_path, "D:/Projects/SampleRepo")
        self.assertIn("chair", cfg.role_overrides)

        alloc = allocate_roster(
            tribunal_config=cfg,
            candidates=[
                {"provider_name": "agy", "model": "gemini-4-neon-high", "available": True, "headless_ready": True},
                {"provider_name": "openai", "model": "gpt-4.1", "available": True, "headless_ready": True},
                {"provider_name": "deepseek", "model": "deepseek-reasoner", "available": True, "headless_ready": True},
                {"provider_name": "cursor", "model": "claude-4.5-sonnet", "available": False, "headless_ready": False},
            ],
        )
        by_id = {s.seat_id: s for s in alloc.seats}
        self.assertEqual((by_id["chair"].provider_name, by_id["chair"].model), ("agy", "gemini-4-neon-high"))
        self.assertEqual((by_id["proposer_1"].provider_name, by_id["proposer_1"].model), ("agy", "claude-sonnet-5-5-high"))
        self.assertEqual((by_id["critic_1"].provider_name, by_id["critic_1"].model), ("openai", "gpt-4.1"))
        self.assertEqual((by_id["critic_2"].provider_name, by_id["critic_2"].model), ("deepseek", "deepseek-reasoner"))

        # Guard: Grok agent.exe must never be accepted as Cursor Agent CLI
        self.assertTrue(_is_grok_agent_binary(r"C:\Users\Administrator\.grok\bin\agent.exe"))
        clear_cli_detection_cache()
        with patch("nanomate_ext.tribunal.cli_providers._find_cursor_headless_binary", return_value=None), patch(
            "nanomate_ext.tribunal.cli_providers.shutil.which", return_value=r"C:\cursor\cursor.cmd"
        ):
            cur_meta = detect_cursor_cli(refresh=True)
            self.assertFalse(cur_meta["headless_ready"])
            self.assertIn("cursor-agent", cur_meta["status_detail"])

        # discover_configured_providers exposes agy & cursor entries
        fake_cfg = SimpleNamespace(
            providers=SimpleNamespace(),
            agents=SimpleNamespace(defaults=SimpleNamespace(model="gpt-4.1", provider="auto")),
        )
        discovered = discover_configured_providers(config=fake_cfg, include_local_cli=True)
        names = {d["provider_name"] for d in discovered}
        self.assertIn("agy", names)
        self.assertIn("cursor", names)

        # _parse_cursor_models strips ANSI escapes and trailing Tip: lines
        parsed_models = _parse_cursor_models(
            "\x1b[1mAvailable models\x1b[0m\nauto - Auto\nclaude-4.5-sonnet\nTip: use --model\n"
        )
        self.assertEqual(parsed_models, ["auto", "claude-4.5-sonnet"])

        # Mocked subprocess execution for AgyCLIProvider & CursorCLIProvider
        captured_cmds: list[list[str]] = []
        captured_stdins: list[bytes | None] = []

        class _FakeProc:
            def __init__(self, out_dict: dict) -> None:
                self.returncode = 0
                self._out = (json.dumps(out_dict) + "\n").encode("utf-8")

            async def communicate(self, input=None):
                captured_stdins.append(input)
                return self._out, b""

        async def _fake_exec(*cmd, **kwargs):
            captured_cmds.append(list(cmd))
            if "agy" in cmd[0]:
                return _FakeProc(
                    {
                        "status": "SUCCESS",
                        "response": '{"title":"T","content":"Plan","evidence_refs":[]}',
                        "usage": {"input_tokens": 120, "output_tokens": 30, "thinking_tokens": 0, "total_tokens": 150},
                    }
                )
            return _FakeProc(
                {
                    "type": "result",
                    "is_error": False,
                    "result": '{"ok": true}',
                    "usage": {"inputTokens": 200, "outputTokens": 40, "reasoningTokens": 10},
                }
            )

        with tempfile.TemporaryDirectory() as tmp:
            agy_prov = AgyCLIProvider(default_model="gemini-3.8-flash-low", project_path=tmp, binary_path="agy.exe")
            cur_prov = CursorCLIProvider(default_model="auto", project_path=tmp, binary_path="cursor-agent.exe")
            with patch("nanomate_ext.tribunal.cli_providers.asyncio.create_subprocess_exec", side_effect=_fake_exec):
                res_agy = asyncio.run(agy_prov.chat([{"role": "user", "content": "Hello"}]))
                res_cur = asyncio.run(cur_prov.chat([{"role": "user", "content": "Hello Cursor"}]))

        self.assertEqual(res_agy.finish_reason, "stop")
        self.assertIn("Plan", res_agy.content or "")
        self.assertEqual(res_agy.usage.get("total_tokens"), 150)
        self.assertIn("--output-format", captured_cmds[0])
        self.assertTrue(any(arg.startswith("--print=") for arg in captured_cmds[0]))
        self.assertIn("--mode", captured_cmds[1])
        self.assertIn("plan", captured_cmds[1])
        self.assertIn("--trust", captured_cmds[1])
        if sys.platform != "win32":
            self.assertIn("--sandbox", captured_cmds[1])
            self.assertIn("enabled", captured_cmds[1])
        else:
            self.assertNotIn("--sandbox", captured_cmds[1])
        self.assertIn("--workspace", captured_cmds[1])
        self.assertNotIn("--force", captured_cmds[1])
        self.assertNotIn("--yolo", captured_cmds[1])
        self.assertIn(b"Hello Cursor", captured_stdins[1] or b"")
        self.assertIn(b"NEVER invoke web_search", captured_stdins[1] or b"")
        self.assertEqual(res_cur.finish_reason, "stop")
        self.assertEqual(res_cur.usage.get("total_tokens"), 250)


if __name__ == "__main__":
    unittest.main()
