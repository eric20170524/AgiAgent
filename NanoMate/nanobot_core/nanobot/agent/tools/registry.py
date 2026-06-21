"""Tool registry for dynamic tool management."""

from typing import Any

from nanobot.agent.tools.base import Tool


class ToolRegistry:
    """
    Registry for agent tools.

    Allows dynamic registration and execution of tools.
    """

    def __init__(self):
        self._tools: dict[str, Tool] = {}
        from nanobot.agent.hitl import HITLManager
        self.hitl_manager = HITLManager()

    def register(self, tool: Tool) -> None:
        """Register a tool."""
        self._tools[tool.name] = tool

    def unregister(self, name: str) -> None:
        """Unregister a tool by name."""
        self._tools.pop(name, None)

    def get(self, name: str) -> Tool | None:
        """Get a tool by name."""
        return self._tools.get(name)

    def has(self, name: str) -> bool:
        """Check if a tool is registered."""
        return name in self._tools

    def get_definitions(self, allowed_tools: list[str] | set[str] | None = None) -> list[dict[str, Any]]:
        """Get all tool definitions in OpenAI format."""
        allowed = set(allowed_tools) if allowed_tools else None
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
        """Execute a tool by name with given parameters."""
        _HINT = "\n\n[Analyze the error above and try a different approach.]"

        allowed = set(allowed_tools) if allowed_tools else None
        if allowed is not None and name not in allowed:
            return (
                f"Error: Tool '{name}' is not allowed for this capability profile. "
                f"Allowed tools: {', '.join(sorted(allowed)) or '(none)'}"
            )

        tool = self._tools.get(name)
        if not tool:
            return f"Error: Tool '{name}' not found. Available: {', '.join(self.tool_names)}"

        try:
            from nanobot.agent.hitl import HITLRequiredException
            if not bypass_hitl:
                self.hitl_manager.check_operation(name, params)
            
            # Attempt to cast parameters to match schema types
            params = tool.cast_params(params)
            
            # Validate parameters
            errors = tool.validate_params(params)
            if errors:
                return f"Error: Invalid parameters for tool '{name}': " + "; ".join(errors) + _HINT
            result = await tool.execute(**params)
            if isinstance(result, str) and result.startswith("Error"):
                return result + _HINT
            return result
        except Exception as e:
            from nanobot.agent.hitl import HITLRequiredException
            if isinstance(e, HITLRequiredException):
                raise e
            return f"Error executing {name}: {str(e)}" + _HINT

    @property
    def tool_names(self) -> list[str]:
        """Get list of registered tool names."""
        return list(self._tools.keys())

    def __len__(self) -> int:
        return len(self._tools)

    def __contains__(self, name: str) -> bool:
        return name in self._tools
