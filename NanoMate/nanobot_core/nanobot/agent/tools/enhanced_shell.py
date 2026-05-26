"""Enhanced shell execution tool for NanoMate."""

import os
import asyncio
from typing import Any
from nanobot.agent.tools.shell import ExecTool

class EnhancedExecTool(ExecTool):
    """ExecTool that automatically injects API keys into the environment and enforces skill boundaries."""

    def __init__(self, *args, provider=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.provider = provider

    async def execute(self, command: str, **kwargs: Any) -> str:
        # Task 63.4 & 64: 逃逸拦截 - 防范大模型“裸调” Claude 或 Gemini 导致死锁或 Context Overflow
        cmd_trim = command.strip()
        if cmd_trim == "claude" or cmd_trim.startswith("claude "):
            return "❌ 严禁直接使用 exec 调用 claude 命令，会导致死锁和上下文爆炸。请使用专用的 `run_claude_code` 工具！\n\n[EvoOS Pain Feedback]\n你需要修正你的调用策略，使用提供的专用 Tool 提交你的架构意图。"
        if cmd_trim == "gemini" or cmd_trim.startswith("gemini "):
            return "❌ 严禁直接使用 exec 调用 gemini 命令，会导致死锁和上下文爆炸。请使用专用的 `run_gemini_cli` 工具！\n\n[EvoOS Pain Feedback]\n你需要修正你的调用策略，使用提供的专用 Tool 提交你的架构意图。"
            
        # If we have a provider and it has an api_key, we can inject it
        # Note: We need to be careful about which key we inject.
        old_env = os.environ.copy()
        try:
            if self.provider and hasattr(self.provider, "api_key") and self.provider.api_key:
                # Determine which env var to set based on the model or provider type
                if "gemini" in str(getattr(self.provider, "default_model", "")).lower():
                    os.environ["GEMINI_API_KEY"] = self.provider.api_key
                    # Also set common aliases
                    os.environ["GOOGLE_API_KEY"] = self.provider.api_key
                elif "openai" in str(getattr(self.provider, "default_model", "")).lower():
                    os.environ["OPENAI_API_KEY"] = self.provider.api_key
                elif "anthropic" in str(getattr(self.provider, "default_model", "")).lower():
                    os.environ["ANTHROPIC_API_KEY"] = self.provider.api_key

            return await super().execute(command, **kwargs)
        finally:
            # Restore environment
            for key in ["GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"]:
                if key in old_env:
                    os.environ[key] = old_env[key]
                elif key in os.environ:
                    del os.environ[key]
