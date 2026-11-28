"""Read-only tool sandbox guard wrapping nanobot ToolRegistry without core edits."""

from __future__ import annotations

import importlib.util
import inspect
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

from nanomate_ext import ensure_nanobot_on_path

if TYPE_CHECKING:
    from nanobot.agent.tools.registry import ToolRegistry

READONLY_TOOL_WHITELIST: frozenset[str] = frozenset(
    {
        "read_file",
        "list_dir",
        "glob_files",
        "grep_search",
        "web_search",
        "web_fetch",
        "search_history",
    }
)

BLOCKED_TOOL_NAMES: frozenset[str] = frozenset(
    {
        "write_file",
        "edit_file",
        "exec",
        "execute_command",
        "run_shell_command",
        "run_bash_command",
        "run_cmd",
        "spawn",
        "message",
        "crucible_code_executor",
        "crucible",
        "cron",
        "agentos_task",
        "bootstrap_web_app",
        "save_skill",
        "update_profile",
        "ask_user",
        "ask_human_for_decision",
        "reply_to_agent",
        "run_claude_code",
        "claude_code",
        "run_gemini_cli",
        "gemini_cli",
        "run_playwright_test",
        "verify_web_project",
        "check_gemini_cli_env",
    }
)

_BLOCKED_PREFIXES = (
    "write_",
    "edit_",
    "exec",
    "shell",
    "spawn",
    "message",
    "crucible",
    "mcp_",
    "delete_",
    "remove_",
)


class SandboxViolationError(PermissionError):
    """Raised when a Tribunal seat attempts a disallowed non-readonly tool."""


def is_readonly_tool(
    name: str,
    whitelist: frozenset[str] = READONLY_TOOL_WHITELIST,
) -> bool:
    """Return True strictly if tool name is on the read-only whitelist and unblocked."""
    if not name:
        return False
    normalized = name.strip()
    if normalized in BLOCKED_TOOL_NAMES:
        return False
    if any(normalized.startswith(prefix) for prefix in _BLOCKED_PREFIXES):
        return False
    return normalized in whitelist


class ReadOnlyToolGuard:
    """Non-mutating read-only wrapper around a nanobot ToolRegistry."""

    def __init__(
        self,
        registry: Any,
        whitelist: Optional[frozenset[str] | set[str] | list[str]] = None,
        raise_on_block: bool = False,
    ) -> None:
        self._registry = registry
        self.whitelist: frozenset[str] = (
            frozenset(whitelist) if whitelist is not None else READONLY_TOOL_WHITELIST
        )
        self.raise_on_block = raise_on_block

    def is_allowed(self, name: str) -> bool:
        """Check whether the given tool name is permitted in read-only sandbox."""
        return is_readonly_tool(name, whitelist=self.whitelist)

    def register(self, tool: Any) -> None:
        """Reject mutating registrations of non-readonly tools."""
        tool_name = getattr(tool, "name", "")
        if not self.is_allowed(tool_name):
            raise SandboxViolationError(
                f"Cannot register blocked tool '{tool_name}' in ReadOnlyToolGuard."
            )
        raise SandboxViolationError(
            "ReadOnlyToolGuard is immutable; register tools on underlying registry."
        )

    def unregister(self, name: str) -> None:
        """Prevent mutating the wrapped registry through the read-only guard."""
        raise SandboxViolationError(
            f"ReadOnlyToolGuard is immutable; cannot unregister '{name}'."
        )

    def get(self, name: str) -> Any:
        """Return tool instance only if allowed by the read-only whitelist."""
        if not self.is_allowed(name):
            return None
        return self._registry.get(name)

    def has(self, name: str) -> bool:
        """Return True only if tool exists in underlying registry and is whitelisted."""
        return self.is_allowed(name) and bool(self._registry.has(name))

    @property
    def tool_names(self) -> list[str]:
        """List permitted read-only tool names available in wrapped registry."""
        return [name for name in self._registry.tool_names if self.is_allowed(name)]

    def get_definitions(
        self,
        allowed_tools: list[str] | set[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Return OpenAI tool schemas strictly filtered to the read-only whitelist."""
        effective_allowed = set(self.tool_names)
        if allowed_tools is not None:
            effective_allowed &= set(allowed_tools)
        if not effective_allowed:
            return []
        try:
            sig = inspect.signature(self._registry.get_definitions)
            if "allowed_tools" in sig.parameters:
                return self._registry.get_definitions(allowed_tools=effective_allowed)
        except (TypeError, ValueError):
            pass
        defs = self._registry.get_definitions()
        return [
            d
            for d in defs
            if d.get("function", {}).get("name") in effective_allowed
        ]

    async def execute(
        self,
        name: str,
        params: dict[str, Any],
        bypass_hitl: bool = False,
        allowed_tools: list[str] | set[str] | None = None,
    ) -> Any:
        """Execute a tool only if whitelisted; otherwise block or raise."""
        if not self.is_allowed(name):
            msg = (
                f"Error: Tool '{name}' is blocked by Tribunal ReadOnlyToolGuard "
                f"(read-only sandbox). Allowed tools: {', '.join(sorted(self.whitelist))}"
            )
            if self.raise_on_block:
                raise SandboxViolationError(msg)
            return msg

        effective_allowed = set(self.whitelist)
        if allowed_tools is not None:
            effective_allowed &= set(allowed_tools)
            if name not in effective_allowed:
                msg = f"Error: Tool '{name}' is not in caller's allowed_tools subset."
                if self.raise_on_block:
                    raise SandboxViolationError(msg)
                return msg

        try:
            sig = inspect.signature(self._registry.execute)
            kwargs: dict[str, Any] = {}
            if "bypass_hitl" in sig.parameters:
                kwargs["bypass_hitl"] = bypass_hitl
            if "allowed_tools" in sig.parameters:
                kwargs["allowed_tools"] = effective_allowed
            return await self._registry.execute(name, params, **kwargs)
        except (TypeError, ValueError):
            return await self._registry.execute(name, params)

    def __len__(self) -> int:
        return len(self.tool_names)

    def __contains__(self, name: str) -> bool:
        return self.has(name)


def filter_readonly_registry(
    registry: Any,
    whitelist: Optional[frozenset[str] | set[str] | list[str]] = None,
    raise_on_block: bool = False,
) -> ReadOnlyToolGuard:
    """Wrap a ToolRegistry with ReadOnlyToolGuard without modifying the original."""
    return ReadOnlyToolGuard(
        registry=registry,
        whitelist=whitelist,
        raise_on_block=raise_on_block,
    )


class _SimpleRegistryAdapter:
    """Lightweight registry used when full nanobot_core optional deps are unavailable."""

    def __init__(self) -> None:
        self._tools: dict[str, Any] = {}

    def register(self, tool: Any) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Any:
        return self._tools.get(name)

    def has(self, name: str) -> bool:
        return name in self._tools

    @property
    def tool_names(self) -> list[str]:
        return list(self._tools.keys())

    def get_definitions(
        self,
        allowed_tools: list[str] | set[str] | None = None,
    ) -> list[dict[str, Any]]:
        allowed = set(allowed_tools) if allowed_tools is not None else None
        return [
            tool.to_schema()
            for name, tool in self._tools.items()
            if allowed is None or name in allowed
        ]

    async def execute(
        self,
        name: str,
        params: dict[str, Any],
        bypass_hitl: bool = False,
        allowed_tools: list[str] | set[str] | None = None,
    ) -> Any:
        allowed = set(allowed_tools) if allowed_tools is not None else None
        if allowed is not None and name not in allowed:
            return f"Error: Tool '{name}' is not allowed."
        tool = self._tools.get(name)
        if not tool:
            return f"Error: Tool '{name}' not found."
        params = tool.cast_params(params)
        errors = tool.validate_params(params)
        if errors:
            return f"Error: Invalid parameters for tool '{name}': " + "; ".join(errors)
        return await tool.execute(**params)


def _load_module_direct(mod_name: str, file_path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(mod_name, str(file_path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {file_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_readonly_tool_guard(
    workspace: str | Path | None = None,
    restrict_to_workspace: bool = True,
    web_proxy: str | None = None,
    raise_on_block: bool = False,
) -> ReadOnlyToolGuard:
    """Create a standalone ReadOnlyToolGuard populated with nanobot read-only tools."""
    ensure_nanobot_on_path()
    ws_path = Path(workspace).expanduser().resolve() if workspace else Path.cwd()
    allowed_dir = ws_path if restrict_to_workspace else None

    try:
        from nanobot.agent.tools.registry import ToolRegistry
        from nanobot.agent.tools.filesystem import ListDirTool, ReadFileTool
        from nanobot.agent.tools.glob_tool import GlobFilesTool
        from nanobot.agent.tools.grep_tool import GrepSearchTool
        from nanobot.agent.tools.web import WebFetchTool, WebSearchTool

        registry: Any = ToolRegistry()
        registry.register(ReadFileTool(workspace=ws_path, allowed_dir=allowed_dir))
        registry.register(ListDirTool(workspace=ws_path, allowed_dir=allowed_dir))
        registry.register(GlobFilesTool(workspace=ws_path, allowed_dir=allowed_dir))
        registry.register(GrepSearchTool(workspace=ws_path, allowed_dir=allowed_dir))
        registry.register(WebSearchTool(proxy=web_proxy))
        registry.register(WebFetchTool(proxy=web_proxy))
    except ImportError:
        registry = _SimpleRegistryAdapter()
        tools_dir = Path(__file__).resolve().parents[2] / "nanobot_core" / "nanobot" / "agent" / "tools"
        if tools_dir.exists():
            for rel, cls_names in (
                ("filesystem.py", ("ReadFileTool", "ListDirTool")),
                ("glob_tool.py", ("GlobFilesTool",)),
                ("grep_tool.py", ("GrepSearchTool",)),
            ):
                target = tools_dir / rel
                if target.exists():
                    try:
                        mod = _load_module_direct(f"_tribunal_{rel[:-3]}", target)
                        for cls_name in cls_names:
                            cls = getattr(mod, cls_name, None)
                            if cls is not None:
                                registry.register(
                                    cls(workspace=ws_path, allowed_dir=allowed_dir)
                                )
                    except Exception:
                        continue
    return ReadOnlyToolGuard(registry=registry, raise_on_block=raise_on_block)
