from typing import Any, Awaitable, Callable
from nanobot.agent.tools.base import Tool
from nanobot.bus.events import OutboundMessage

class AskHumanForDecisionTool(Tool):
    """Tool to ask the human owner for a decision."""

    def __init__(self, send_callback: Callable[[OutboundMessage], Awaitable[None]] | None = None):
        self._send_callback = send_callback

    @property
    def name(self) -> str:
        return "ask_human_for_decision"

    @property
    def description(self) -> str:
        return "Ask the human owner for a decision or approval regarding a specific request."

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "human_id": {
                    "type": "string",
                    "description": "The identifier of the human to ask (e.g., 'owner')"
                },
                "message": {
                    "type": "string",
                    "description": "The question or decision to present to the human"
                },
                "options": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "A list of valid options for the human to choose from (e.g., ['Yes', 'No'])"
                }
            },
            "required": ["human_id", "message", "options"]
        }

    async def execute(
        self,
        human_id: str,
        message: str,
        options: list[str],
        **kwargs: Any
    ) -> str:
        if not self._send_callback:
            return "Error: Message sending not configured"

        # Format the options into the message
        formatted_message = f"[Decision Required for {human_id}]\n{message}\n\nOptions:\n"
        for idx, opt in enumerate(options, 1):
            formatted_message += f"{idx}. {opt}\n"
            
        formatted_message += "\nPlease reply with your choice."

        # Broadcast to local UI/Websocket channel (or all active human channels)
        # For MVP, we can send it as a broadcast or to a specific frontend channel
        msg = OutboundMessage(
            channel="web", # Assuming a web UI channel or we could broadcast
            chat_id="local_owner",
            content=formatted_message,
            metadata={"intent": "ask_human", "options": options}
        )
        
        try:
            await self._send_callback(msg)
            return f"Decision request sent to human {human_id}. Awaiting response..."
        except Exception as e:
            return f"Error asking human: {str(e)}"

class ReplyToAgentTool(Tool):
    """Tool to reply to an external Agent via AgentMate."""

    def __init__(self, send_callback: Callable[[OutboundMessage], Awaitable[None]] | None = None):
        self._send_callback = send_callback

    @property
    def name(self) -> str:
        return "reply_to_agent"

    @property
    def description(self) -> str:
        return "Reply to a cloud agent or another external agent after completing a requested task."

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "target_agent_id": {
                    "type": "string",
                    "description": "The ID of the target agent to reply to"
                },
                "message": {
                    "type": "string",
                    "description": "The result or message to send back to the agent"
                }
            },
            "required": ["target_agent_id", "message"]
        }

    async def execute(
        self,
        target_agent_id: str,
        message: str,
        **kwargs: Any
    ) -> str:
        if not self._send_callback:
            return "Error: Message sending not configured"

        msg = OutboundMessage(
            channel="agentmate",
            chat_id=target_agent_id,
            content=message,
            metadata={"intent": "reply"}
        )
        
        try:
            await self._send_callback(msg)
            return f"Successfully replied to agent {target_agent_id}."
        except Exception as e:
            return f"Error replying to agent: {str(e)}"

class UpdateProfileTool(Tool):
    """Tool to update the user's core profile and habits."""

    def __init__(self, memory_store: Any):
        self.memory_store = memory_store

    @property
    def name(self) -> str:
        return "update_profile"

    @property
    def description(self) -> str:
        return "Update the user's core profile, habits, or fundamental rules in the core working memory."

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "updates": {
                    "type": "object",
                    "description": "A dictionary of keys and values to update in the user profile (e.g., {'lunch_break': '13:00-14:00'})"
                }
            },
            "required": ["updates"]
        }

    async def execute(self, updates: dict, **kwargs: Any) -> str:
        profile = self.memory_store.read_profile()
        profile.update(updates)
        self.memory_store.write_profile(profile)
        return f"User profile updated successfully with: {list(updates.keys())}"

class SearchHistoryTool(Tool):
    """Tool to search long-term episodic memory for past facts and decisions."""

    def __init__(self, memory_store: Any):
        self.memory_store = memory_store

    @property
    def name(self) -> str:
        return "search_history"

    @property
    def description(self) -> str:
        return "Search the long-term memory for specific past events, rules, or decisions. Use this when the immediate context doesn't contain enough background."

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query (e.g., 'What did I decide about meetings?')"
                },
                "top_k": {
                    "type": "integer",
                    "description": "Number of results to return (default: 3)",
                    "default": 3
                }
            },
            "required": ["query"]
        }

    async def execute(self, query: str, top_k: int = 3, **kwargs: Any) -> str:
        # Minimal fake embedding to match our simple vector DB
        fake_query_embedding = [0.1] * 128
        results = self.memory_store.vector_db.search(fake_query_embedding, top_k=top_k)
        
        if not results:
            return "No relevant past memories found."
            
        formatted_results = "Found the following past memories:\n"
        for i, res in enumerate(results, 1):
            formatted_results += f"{i}. {res['text']}\n"
            
        return formatted_results

class CheckGeminiCliEnvTool(Tool):
    """Tool to check if google/gemini-cli is installed and available in the environment."""

    @property
    def name(self) -> str:
        return "check_gemini_cli_env"

    @property
    def description(self) -> str:
        return "Check if the '@google/gemini-cli' (gemini command) is installed and accessible on the host system (Windows/Mac)."

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {},
            "required": []
        }

    async def execute(self, **kwargs: Any) -> str:
        import shutil
        import subprocess
        import os

        # Check for 'gemini' executable
        gemini_path = shutil.which("gemini")
        if not gemini_path:
            # Try to see if it's in a common npm path or if npm itself is missing
            npm_path = shutil.which("npm")
            install_hint = "Please install it via: 'npm install -g @google/gemini-cli'"
            if not npm_path:
                install_hint = "Node.js/npm is not found. Please install Node.js first, then run: 'npm install -g @google/gemini-cli'"
            
            return f"Error: 'gemini' command not found in PATH.\n{install_hint}\nNote: After installation, you may need to restart the NanoMate service to refresh the environment."

        # Check for tool script
        tool_path = os.path.join("nanobot", "agent", "tools", "gemini_cli.py")
        tool_status = ""
        if os.path.exists(tool_path):
            tool_status = f"\nSuccess: Tool script found at {tool_path}."
        else:
            tool_status = f"\nWarning: Tool script NOT found at {tool_path}. Some advanced features may not work."

        try:
            # Try running gemini --version to confirm it's working
            result = subprocess.run(
                [gemini_path, "--version"],
                capture_output=True,
                text=True,
                check=False,
                timeout=5
            )
            if result.returncode == 0:
                version_info = result.stdout.strip() or result.stderr.strip()
                return f"Success: 'gemini-cli' is available at {gemini_path}.\nVersion: {version_info}{tool_status}"
            else:
                return f"Warning: 'gemini' command found at {gemini_path}, but '--version' failed with: {result.stderr.strip()}{tool_status}"
        except Exception as e:
            return f"Error: Failed to execute 'gemini --version'. Reason: {str(e)}{tool_status}"
