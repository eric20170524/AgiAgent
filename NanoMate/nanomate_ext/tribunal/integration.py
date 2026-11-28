"""NanoMate integration: /tribunal command & tool hook and channel verdict dispatch."""

from __future__ import annotations

import shlex
from pathlib import Path
from typing import Any, Optional

from nanomate_ext import ensure_nanobot_on_path
from nanomate_ext.tribunal.coordinator import TribunalCoordinator
from nanomate_ext.tribunal.presets import PRESETS, get_preset
from nanomate_ext.tribunal.sandbox_guard import filter_readonly_registry
from nanomate_ext.tribunal.schemas import VerdictReport

ensure_nanobot_on_path()

_EXTENSION_REGISTERED = False
_ROUTER_HOOKED = False


def is_tribunal_extension_registered() -> bool:
    """Return True if register_tribunal_extension() has been activated."""
    return _EXTENSION_REGISTERED


def parse_tribunal_command(raw_args: str) -> tuple[str, str]:
    """Parse '/tribunal [--preset <name>] <topic>' into (preset, topic)."""
    text = (raw_args or "").strip()
    if not text:
        return "default", ""
    preset = "default"
    try:
        tokens = shlex.split(text)
    except ValueError:
        tokens = text.split()

    topic_tokens: list[str] = []
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok.startswith("--preset="):
            cand = tok.split("=", 1)[1].strip().lower()
            if cand in PRESETS:
                preset = cand
        elif tok in ("--preset", "-p") and idx + 1 < len(tokens):
            cand = tokens[idx + 1].strip().lower()
            if cand in PRESETS:
                preset = cand
                idx += 1
            else:
                topic_tokens.append(tok)
        else:
            topic_tokens.append(tok)
        idx += 1

    if text.startswith("--preset") and topic_tokens:
        topic = " ".join(topic_tokens).strip()
    elif "--preset" not in text and "-p " not in text:
        topic = text
    else:
        topic = " ".join(topic_tokens).strip()
    return preset, topic


def format_verdict_summary_card(verdict: VerdictReport) -> str:
    """Format a concise《终审裁决书》summary card for CLI and chat channels."""
    lines = [
        f"### ⚖️ Tribunal Verdict — {verdict.outcome.value}",
        f"- **Case ID**: `{verdict.case_id}`",
        f"- **Topic**: {verdict.topic}",
        f"- **Winning Proposal**: {verdict.winning_proposal_id or 'N/A'}",
        f"- **Stop Reason**: `{verdict.stop_reason}`",
        f"- **Rounds / Cost**: {verdict.total_rounds} round(s) · ${verdict.total_cost_usd:.4f} ({verdict.total_tokens} tokens)",
        "",
        f"**Recommended Plan**:\n{verdict.recommended_plan}",
    ]
    if verdict.steelman_notes:
        lines.extend(["", f"**Steelman Check**: {verdict.steelman_notes}"])
    if verdict.residual_risks:
        risks_fmt = "\n".join(f"- {r}" for r in verdict.residual_risks[:5])
        lines.extend(["", f"**Residual Risks**:\n{risks_fmt}"])
    if verdict.dissenting_opinions:
        diss_fmt = "\n".join(f"- {d}" for d in verdict.dissenting_opinions[:3])
        lines.extend(["", f"**Dissenting Opinions**:\n{diss_fmt}"])
    if verdict.identity_reveal:
        ident_parts = [
            f"{anon} -> {info.get('provider_name')}/{info.get('model')} ({info.get('family')})"
            for anon, info in sorted(verdict.identity_reveal.items())
        ]
        lines.extend(["", f"**Identity Reveal**: {', '.join(ident_parts)}"])
    if verdict.hitl_required:
        lines.extend(
            [
                "",
                f"⚠️ **HITL Approval Required**: {verdict.hitl_reason or 'Human confirmation needed before execution.'}",
            ]
        )
    return "\n".join(lines)


async def dispatch_verdict_to_bus(
    bus: Any,
    verdict: VerdictReport,
    channel: str,
    chat_id: str,
    reply_to: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> Any:
    """Publish a formatted Tribunal verdict summary card onto a NanoMate MessageBus."""
    ensure_nanobot_on_path()
    from nanobot.bus.events import OutboundMessage

    card = format_verdict_summary_card(verdict)
    meta = {
        "tribunal_case_id": verdict.case_id,
        "outcome": verdict.outcome.value,
        "hitl_required": verdict.hitl_required,
        **(metadata or {}),
    }
    msg = OutboundMessage(
        channel=channel,
        chat_id=chat_id,
        content=card,
        reply_to=reply_to,
        metadata=meta,
    )
    await bus.publish_outbound(msg)
    return msg


async def dispatch_verdict_to_channels(
    verdict: VerdictReport,
    *,
    config: Any = None,
    bus: Any = None,
    channel: Optional[str] = None,
    chat_id: Optional[str] = None,
    session_manager: Any = None,
) -> dict[str, Any]:
    """Dispatch verdict card to an explicit target or enabled NanoMate channels."""
    card = format_verdict_summary_card(verdict)
    targets: list[tuple[str, str]] = []

    if channel and chat_id:
        targets.append((channel, chat_id))
    elif config is not None and getattr(config, "channels", None) is not None:
        channels_cfg = config.channels
        enabled_names: list[str] = []
        fields = getattr(type(channels_cfg), "model_fields", {})
        for field_name in fields:
            if field_name in ("send_progress", "send_tool_hints"):
                continue
            conf = getattr(channels_cfg, field_name, None)
            is_enabled = conf.get("enabled", False) if isinstance(conf, dict) else getattr(conf, "enabled", False)
            if is_enabled:
                enabled_names.append(field_name.lower())

        if session_manager is not None and enabled_names:
            try:
                for item in session_manager.list_sessions():
                    key = item.get("key") or ""
                    if ":" not in key:
                        continue
                    ch, cid = key.split(":", 1)
                    if ch in enabled_names and cid and (ch, cid) not in targets:
                        targets.append((ch, cid))
            except Exception:
                pass
        for ch in enabled_names:
            if not any(t[0] == ch for t in targets):
                targets.append((ch, "default"))

    if not targets:
        return {
            "sent": False,
            "summary_card": card,
            "results": [],
            "message": "No enabled or targeted channels available for verdict delivery.",
        }

    results: list[dict[str, Any]] = []
    any_ok = False
    for ch, cid in targets:
        if bus is None:
            results.append({"channel": ch, "chat_id": cid, "ok": False, "detail": "MessageBus unavailable"})
            continue
        try:
            await dispatch_verdict_to_bus(bus, verdict, channel=ch, chat_id=cid)
            results.append({"channel": ch, "chat_id": cid, "ok": True, "detail": "Dispatched to outbound bus"})
            any_ok = True
        except Exception as exc:
            results.append({"channel": ch, "chat_id": cid, "ok": False, "detail": str(exc)})

    return {
        "sent": any_ok,
        "summary_card": card,
        "results": results,
        "message": "Verdict card dispatched." if any_ok else "Failed or queued without active bus.",
    }


def _build_tribunal_tool_class() -> type:
    """Create TribunalTool subclassing nanobot.agent.tools.base.Tool lazily."""
    ensure_nanobot_on_path()
    from nanobot.agent.tools.base import Tool

    class TribunalTool(Tool):
        """Tool allowing the main Agent to convene an Adversarial Tribunal review."""

        def __init__(self, agent_loop: Any = None) -> None:
            self._loop = agent_loop

        @property
        def name(self) -> str:
            return "tribunal"

        @property
        def description(self) -> str:
            return (
                "Convene NanoMate's multi-agent Adversarial Tribunal to review a high-risk "
                "plan, architecture change, or technology selection with read-only grounding."
            )

        @property
        def parameters(self) -> dict[str, Any]:
            return {
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "description": "The decision question, architecture proposal, or risky action to adjudicate.",
                    },
                    "preset": {
                        "type": "string",
                        "enum": list(PRESETS.keys()),
                        "description": "Optional Tribunal preset (default, architecture_review, high_risk_ops, tech_selection).",
                    },
                    "max_rounds": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 10,
                        "description": "Optional override for maximum adversarial rounds.",
                    },
                    "max_cost_usd": {
                        "type": "number",
                        "minimum": 0.01,
                        "description": "Optional override for budget cap in USD.",
                    },
                },
                "required": ["topic"],
            }

        async def execute(
            self,
            topic: str,
            preset: str = "default",
            max_rounds: Optional[int] = None,
            max_cost_usd: Optional[float] = None,
            **kwargs: Any,
        ) -> str:
            cfg = get_preset(preset if preset in PRESETS else "default")
            if max_rounds is not None:
                cfg.max_rounds = int(max_rounds)
            if max_cost_usd is not None:
                cfg.max_cost_usd = float(max_cost_usd)

            loop = self._loop
            workspace = getattr(loop, "workspace", None) or Path.cwd()
            cfg.workspace_path = str(workspace)
            provider = getattr(loop, "provider", None)
            registry = getattr(loop, "tools", None)
            guard = filter_readonly_registry(registry) if registry is not None else None

            coordinator = TribunalCoordinator(
                topic=topic,
                preset=preset if preset in PRESETS else "default",
                config=cfg,
                default_provider=provider,
                tool_guard=guard,
                workspace=workspace,
            )
            verdict = await coordinator.run()
            return format_verdict_summary_card(verdict)

    return TribunalTool


async def handle_tribunal_command(ctx: Any) -> Any:
    """Slash command handler for '/tribunal' and '/tribunal <topic>'."""
    ensure_nanobot_on_path()
    from nanobot.bus.events import OutboundMessage

    raw_args = getattr(ctx, "args", "") or ""
    if not raw_args and getattr(ctx, "raw", ""):
        raw = str(ctx.raw).strip()
        if raw.lower().startswith("/tribunal"):
            raw_args = raw[len("/tribunal") :].strip()

    preset, topic = parse_tribunal_command(raw_args)
    if not topic:
        usage = (
            "⚖️ **NanoMate Adversarial Tribunal**\n"
            "Usage: `/tribunal [--preset <name>] <topic>`\n"
            f"Available presets: {', '.join(PRESETS.keys())}"
        )
        return OutboundMessage(
            channel=ctx.msg.channel,
            chat_id=ctx.msg.chat_id,
            content=usage,
            metadata={"render_as": "markdown"},
        )

    loop = getattr(ctx, "loop", None)
    cfg = get_preset(preset)
    workspace = getattr(loop, "workspace", None) or Path.cwd()
    cfg.workspace_path = str(workspace)
    provider = getattr(loop, "provider", None)
    registry = getattr(loop, "tools", None)
    guard = filter_readonly_registry(registry) if registry is not None else None

    coordinator = TribunalCoordinator(
        topic=topic,
        preset=preset,
        config=cfg,
        default_provider=provider,
        tool_guard=guard,
        workspace=workspace,
    )
    verdict = await coordinator.run()
    card = format_verdict_summary_card(verdict)
    return OutboundMessage(
        channel=ctx.msg.channel,
        chat_id=ctx.msg.chat_id,
        content=card,
        metadata={
            "tribunal_case_id": verdict.case_id,
            "outcome": verdict.outcome.value,
            "hitl_required": verdict.hitl_required,
        },
    )


def install_tribunal_commands(router: Any) -> bool:
    """Idempotently register /tribunal exact and prefix handlers on a CommandRouter."""
    if getattr(router, "_tribunal_commands_installed", False):
        return False
    router.exact("/tribunal", handle_tribunal_command)
    router.prefix("/tribunal ", handle_tribunal_command)
    setattr(router, "_tribunal_commands_installed", True)
    return True


def _tribunal_tool_factory(agent_loop: Any) -> None:
    """Factory passed to nanobot.agent.loop.register_extra_tool_factory."""
    tools = getattr(agent_loop, "tools", None)
    if tools is not None and not tools.has("tribunal"):
        tool_cls = _build_tribunal_tool_class()
        tools.register(tool_cls(agent_loop=agent_loop))
    commands = getattr(agent_loop, "commands", None)
    if commands is not None:
        install_tribunal_commands(commands)


def register_tribunal_extension() -> bool:
    """Idempotently register Tribunal tool factory and /tribunal slash command hook."""
    global _EXTENSION_REGISTERED, _ROUTER_HOOKED
    ensure_nanobot_on_path()

    if not _EXTENSION_REGISTERED:
        from nanobot.agent.loop import register_extra_tool_factory

        register_extra_tool_factory(_tribunal_tool_factory)
        _EXTENSION_REGISTERED = True

    if not _ROUTER_HOOKED:
        from nanobot.command.router import CommandRouter

        if not getattr(CommandRouter.__init__, "_tribunal_wrapped", False):
            orig_init = CommandRouter.__init__

            def _wrapped_init(self: Any, *args: Any, **kwargs: Any) -> None:
                orig_init(self, *args, **kwargs)
                install_tribunal_commands(self)

            setattr(_wrapped_init, "_tribunal_wrapped", True)
            CommandRouter.__init__ = _wrapped_init  # type: ignore[method-assign]
        _ROUTER_HOOKED = True

    return True
