from typing import Any, Dict, List, Type
from pydantic import BaseModel, Field

class AppToolBase(BaseModel):
    pass

# Specific App Tools schemas
class WeatherApp(AppToolBase):
    location: str = Field(description="The city and state, e.g. San Francisco, CA")

class WebSearchApp(AppToolBase):
    query: str = Field(description="The search query to look up on the internet.")
    max_results: int = Field(description="Maximum number of search results to return.", default=3)

class PlaywrightAutomationApp(AppToolBase):
    url: str = Field(description="The target URL to perform automation on.")
    script_content: str = Field(description="The Python code (Playwright) to execute. Should use async_playwright.")
    timeout: int = Field(description="Timeout for the test run in seconds.", default=30)

# AgentMate to NanoMate tools
class ListOnlineNanoMatesApp(AppToolBase):
    pass

class DispatchTaskToNanoMateApp(AppToolBase):
    device_id: str = Field(description="The ID of the NanoMate device to dispatch the task to.")
    intent: str = Field(description="The intent or type of the task. Standard intents: 'delegate_task' (A2A natural language objective), 'run_script' (raw shell commands), 'fetch_file'.")
    task_payload: Dict[str, Any] = Field(description="The payload parameters. Rules: For 'delegate_task', payload MUST be {'objective': 'string', 'context': 'string'}. For 'run_script', payload MUST be {'command': 'string'}. For 'fetch_file', payload MUST be {'file_path': 'string'}.")

class BroadcastTaskApp(AppToolBase):
    intent: str = Field(description="The intent or type of the task.")
    task_payload: Dict[str, Any] = Field(description="The payload parameters. Follow the same rules as DispatchTaskToNanoMate.")

class SendMessageToAgentApp(AppToolBase):
    target_agent_id: str = Field(description="The ID of the external NanoMate or another Agent to send a message to.")
    message: str = Field(description="The message content to send.")

class ReplyToHumanApp(AppToolBase):
    human_id: str = Field(description="The ID of the human user to reply to.")
    message: str = Field(description="The result or message to present to the human.")

class EscalateToHumanApp(AppToolBase):
    reason: str = Field(description="The reason for escalating to the human owner (e.g., 'knowledge_gap', 'user_frustrated', 'sensitive_topic').")
    summary: str = Field(description="A brief summary of the situation or what the human needs to know.")

# Kernel System tools
class ReadSystemLogsApp(AppToolBase):
    lines: int = Field(description="Number of lines to read from the end of the log file.", default=50)

class CheckSystemMetricsApp(AppToolBase):
    pass

class QueryDatabaseStatsApp(AppToolBase):
    pass

# Registry configuration
TOOL_REGISTRY: Dict[str, Dict[str, Any]] = {
    "Weather": {
        "description": "Get the current real-time weather in a given location.",
        "schema": WeatherApp,
        "entry_url": "/apps/weather",
        "owner_only": False
    },
    "WebSearch": {
        "description": "Search Wikipedia for real-time information and encyclopedic knowledge.",
        "schema": WebSearchApp,
        "entry_url": "/apps/web-search",
        "owner_only": False
    },
    "PlaywrightAutomation": {
        "description": "Run robust UI automation testing or web interaction using Playwright (Python async API). Use it for E2E tests, verifying page content, or complex web interactions.",
        "schema": PlaywrightAutomationApp,
        "entry_url": "/apps/playwright-automation",
        "owner_only": True
    },
    "ListOnlineNanoMates": {
        "description": "Query the currently online NanoMate devices and their capability tags for this user.",
        "schema": ListOnlineNanoMatesApp,
        "entry_url": "/apps/list-nanomates",
        "owner_only": True
    },
    "DispatchTaskToNanoMate": {
        "description": "Dispatch a task to a specific edge device. HIGHLY RECOMMENDED: Use 'delegate_task' intent and set payload to {'objective': '...high-level goal...', 'context': '...context...'} to delegate complex tasks (like fixing code, writing scripts, or using tools like Gemini-cli) to the Edge AI Agent so it can solve it autonomously using its local environment. Only use 'run_script' with {'command': '...'} if you have a simple, explicit, and exact shell command to run.",
        "schema": DispatchTaskToNanoMateApp,
        "entry_url": "/apps/dispatch-task",
        "owner_only": True
    },
    "BroadcastTask": {
        "description": "Broadcast a task to all online NanoMate devices simultaneously. Example intent: 'system_scan'.",
        "schema": BroadcastTaskApp,
        "entry_url": "/apps/broadcast-task",
        "owner_only": True
    },
    "SendMessageToAgent": {
        "description": "Send a message to an external NanoMate or another Agent.",
        "schema": SendMessageToAgentApp,
        "entry_url": "/apps/send-message",
        "owner_only": True
    },
    "ReplyToHuman": {
        "description": "Reply to the human user with the results of the execution.",
        "schema": ReplyToHumanApp,
        "entry_url": "/apps/reply-to-human",
        "owner_only": False
    },
    "EscalateToHuman": {
        "description": "Escalate the current conversation to the human owner for manual intervention. Use this when you are stuck, lack knowledge, or the user is frustrated.",
        "schema": EscalateToHumanApp,
        "entry_url": "/apps/escalate-to-human",
        "owner_only": False
    },
    "ReadSystemLogs": {
        "description": "ONLY ALLOWED FOR SYSTEM_OS_CORE. Read the tail of the backend system logs (agentmate.log) to diagnose errors or warnings.",
        "schema": ReadSystemLogsApp,
        "entry_url": "/apps/read-system-logs",
        "owner_only": True
    },
    "CheckSystemMetrics": {
        "description": "ONLY ALLOWED FOR SYSTEM_OS_CORE. Check physical host metrics (CPU, RAM, Disk utilization).",
        "schema": CheckSystemMetricsApp,
        "entry_url": "/apps/check-system-metrics",
        "owner_only": True
    },
    "QueryDatabaseStats": {
        "description": "ONLY ALLOWED FOR SYSTEM_OS_CORE. Query global multi-tenant database asset counts (Users, Agents, Avatars, Devices).",
        "schema": QueryDatabaseStatsApp,
        "entry_url": "/apps/query-database-stats",
        "owner_only": True
    }
}

def get_tool_descriptions(is_owner: bool = False) -> str:
    """Format the tool registry for the LLM system prompt, filtered by user role."""
    lines = []
    for name, metadata in TOOL_REGISTRY.items():
        # Role-based filtering
        if metadata.get("owner_only", False) and not is_owner:
            continue
            
        schema_model: Type[BaseModel] = metadata["schema"]
        schema_dict = schema_model.schema()
        properties = schema_dict.get("properties", {})
        required = schema_dict.get("required", [])
        
        props_desc = []
        for prop_name, prop_info in properties.items():
            req_flag = "REQUIRED" if prop_name in required else "OPTIONAL"
            props_desc.append(f"    - {prop_name} ({req_flag}): {prop_info.get('description', '')}")
            
        lines.append(f"Tool Name: {name}")
        lines.append(f"Description: {metadata['description']}")
        lines.append("Parameters:")
        lines.extend(props_desc)
        lines.append("")
    return "\\n".join(lines)
