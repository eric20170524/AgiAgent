import os
import sys
import re
from typing import Optional, Any

# Add NanoMate search paths to import nanobot components if not already present
base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../NanoMate"))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)
    sys.path.insert(0, os.path.join(base_dir, "nanobot_core"))

from nanobot.agent.hitl import HITLManager, HITLRequiredException

class PolicyEngine(HITLManager):
    """
    Policy Engine for intercepting high-risk shell commands.
    Matches commands against safety patterns to determine if Human-in-the-loop (HITL) approval is required.
    Inherits from nanobot's HITLManager to reuse privacy redaction and general rules.
    """
    def __init__(self):
        super().__init__()
        # Destructive or system modifying operations
        self.destructive_patterns = re.compile(
            r'\b(rm|del|erase|rmdir|rd|format|fdisk|mkfs|diskpart|dd|chmod|chown|icacls|takeown)\b',
            re.IGNORECASE
        )
        
        # Process termination commands
        self.kill_patterns = re.compile(
            r'\b(kill|pkill|killall|taskkill|tskill)\b',
            re.IGNORECASE
        )
        
        # Network reconnaissance or data retrieval commands
        self.network_patterns = re.compile(
            r'\b(curl|wget|nc|nmap|ngrok)\b',
            re.IGNORECASE
        )

    def check_command(self, command: str) -> Optional[str]:
        """
        Validates a command.
        Returns a reason string if the command requires HITL approval, otherwise None.
        """
        cmd_strip = command.strip()
        
        # 1. Check for destructive commands
        if self.destructive_patterns.search(cmd_strip):
            return f"Potential destructive operation detected: '{cmd_strip}'"
            
        # 2. Check for kill operations
        if self.kill_patterns.search(cmd_strip):
            return f"Process termination command detected: '{cmd_strip}'"
            
        # 3. Check for external network utility commands
        if self.network_patterns.search(cmd_strip):
            return f"Network access/reconnaissance command detected: '{cmd_strip}'"
            
        return None

    def check_operation(self, tool_name: str, params: dict[str, Any]) -> None:
        """
        Intercepts high-risk operations. Raises HITLRequiredException if the command is blocked.
        """
        # First check command tools specifically
        if tool_name in ("execute_command", "run_shell_command", "run_bash_command", "run_cmd", "execute"):
            cmd = params.get("command") or params.get("cmd") or ""
            reason = self.check_command(cmd)
            if reason:
                raise HITLRequiredException(reason)
                
        # Delegate to super class for default checks (other tools, SQL injection, privacy patterns)
        super().check_operation(tool_name, params)

