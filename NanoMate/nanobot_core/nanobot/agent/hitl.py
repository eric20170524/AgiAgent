"""Human-in-the-loop (HITL) Interceptor for sensitive operations."""

import re
from typing import Any

class HITLRequiredException(Exception):
    """Exception raised when an operation requires manual human approval."""
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(f"Operation requires human approval: {reason}")


class HITLPendingException(Exception):
    """Raised by AgentLoop when it needs to pause for human approval."""
    def __init__(self, messages: list[dict], pending_tool_calls: list[Any], reason: str):
        self.messages = messages
        self.pending_tool_calls = pending_tool_calls
        self.reason = reason
        super().__init__(f"Agent paused for HITL approval: {reason}")


class HITLManager:
    """Manages interception of high-risk operations."""

    def __init__(self):
        # Data Destruction (Cross-platform: Mac/Linux & Windows)
        self.destructive_cmds = re.compile(
            r'\b(rm|del|erase|rmdir|rd|format|fdisk|mkfs|diskpart|dd|chmod|chown|icacls|takeown|taskkill|tskill|pkill|killall)\b',
            re.IGNORECASE
        )
        self.destructive_sql = re.compile(
            r'\b(DROP\s+(TABLE|DATABASE|INDEX|VIEW)|TRUNCATE\s+TABLE|DELETE\s+FROM)\b',
            re.IGNORECASE
        )
        # Unix kill with signal or Windows taskkill with force flag
        self.kill_cmd = re.compile(r'\b(kill\s+-[0-9]+|taskkill\s+(/f|-f))\b', re.IGNORECASE)

        # Financial Transactions
        self.financial_keywords = re.compile(
            r'\b(checkout|payment|transfer|pay|purchase|buy|wallet/transfer)\b',
            re.IGNORECASE
        )

        # Network Risks
        self.network_cmds = re.compile(
            r'\b(curl|wget|nc|nmap|ngrok)\b',
            re.IGNORECASE
        )

        # Privacy & Credentials (simple heuristic)
        self.privacy_patterns = re.compile(
            r'(password|passwd|api_key|apikey|access_token|secret)[\s:=]+[\'"]?([^\'"\s]+)[\'"]?',
            re.IGNORECASE
        )
        
        self.redact_patterns = [
            # Matches typical API keys (sk-...)
            re.compile(r'\bsk-[a-zA-Z0-9]{20,}\b'),
            # Matches typical Bearer tokens
            re.compile(r'Bearer\s+[a-zA-Z0-9\-\._~+/]+=*'),
            # Basic password pattern heuristic (e.g. password="...")
            re.compile(r'(?i)(password|passwd|api_key|secret)[\s:=]+([\'"]?)[^\'"\s\n]+\2')
        ]

    def redact(self, text: str) -> str:
        """Redact sensitive information from text."""
        if not isinstance(text, str):
            return text
            
        for pattern in self.redact_patterns:
            if "password" in pattern.pattern.lower() or "secret" in pattern.pattern.lower():
                # For key/value pairs, replace the value
                text = pattern.sub(r'\1 = [REDACTED]', text)
            else:
                text = pattern.sub('[REDACTED]', text)
                
        return text

    def check_operation(self, tool_name: str, params: dict[str, Any]) -> None:
        """
        Check if an operation requires human approval.
        Raises HITLRequiredException if it does.
        """
        # Convert params to string for easy regex checking
        params_str = " ".join(str(v) for v in params.values())

        if tool_name in ("execute_command", "run_shell_command", "run_bash_command", "run_cmd"):
            cmd = params.get("command") or params.get("cmd") or ""
            if self.destructive_cmds.search(cmd) or self.kill_cmd.search(cmd):
                raise HITLRequiredException(f"Destructive command detected: {cmd}")
            if self.network_cmds.search(cmd):
                raise HITLRequiredException(f"Network request command detected: {cmd}")
            if self.destructive_sql.search(cmd):
                raise HITLRequiredException(f"Destructive SQL detected: {cmd}")

        elif tool_name in ("web_fetch", "web_search"):
            # Check URLs or queries for financial keywords
            query = params.get("url") or params.get("query", "")
            if self.financial_keywords.search(query):
                raise HITLRequiredException(f"Potential financial transaction detected: {query}")

        elif tool_name in ("write_file", "edit_file"):
            # Check for writing sensitive credentials (rough heuristic)
            content = params.get("content") or params.get("new_text", "")
            if self.privacy_patterns.search(content):
                raise HITLRequiredException("Potential privacy/credential exposure in file content.")
            if self.destructive_sql.search(content):
                raise HITLRequiredException("Destructive SQL statement detected in file content.")
        
        elif tool_name == "message":
            # For message, we might not block unless it's sending to other users (if that tool is added)
            pass

        # Global params check for privacy
        if self.privacy_patterns.search(params_str):
            raise HITLRequiredException("Potential sensitive credential detected in parameters.")

