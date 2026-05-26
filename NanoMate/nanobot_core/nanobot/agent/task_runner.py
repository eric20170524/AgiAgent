"""Local Task Runner for structured A2A commands."""

import json
from typing import Any, Dict, Optional
from loguru import logger

class LocalTaskRunner:
    """
    Executes standard intents directly using local tools, 
    bypassing the expensive main LLM loop.
    """
    
    def __init__(self, registry: Any):
        self.registry = registry

    async def run(self, intent: str, payload: Any) -> str:
        """
        Map intent to local tool execution.
        Standard Intents: 'fetch_file', 'run_script', 'search_history', 'system_scan'
        """
        logger.info(f"LocalTaskRunner: Executing intent '{intent}'")
        
        try:
            if intent == "fetch_file":
                # Maps to 'read_file' tool
                path = payload.get("path") or payload.get("file_path")
                return await self.registry.execute("read_file", {"file_path": path})

            elif intent == "run_script" or intent == "execute_command":
                # Maps to 'execute_command' tool
                cmd = payload.get("command") or payload.get("script")
                return await self.registry.execute("execute_command", {"command": cmd})

            elif intent == "search_history":
                # Maps to our newly created 'search_history' tool
                query = payload.get("query")
                return await self.registry.execute("search_history", {"query": query})

            # Add more standardized mappings here...
            
            return f"Error: Intent '{intent}' has no direct local mapping."
            
        except Exception as e:
            logger.error(f"LocalTaskRunner error: {e}")
            return f"Error executing local task: {str(e)}"
