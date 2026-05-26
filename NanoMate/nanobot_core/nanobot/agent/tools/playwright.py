import os
import socket
import asyncio
from pathlib import Path
from typing import Any, Optional, Callable
from nanobot.agent.tools.base import Tool
from nanobot.bus.events import OutboundMessage

class RunPlaywrightTestTool(Tool):
    """Tool to safely execute Playwright E2E UI automation test scripts."""

    @property
    def name(self) -> str:
        return "run_playwright_test"

    @property
    def description(self) -> str:
        return (
            "Safely runs Playwright E2E test scripts. It automatically checks if the target port "
            "is alive before running the test to avoid silent hangs, and runs the script in a clean environment."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "script_path": {
                    "type": "string",
                    "description": "The absolute or relative path to the Playwright python test script (e.g. tests/e2e_test.py).",
                },
                "target_url": {
                    "type": "string",
                    "default": "http://localhost:5173",
                    "description": "The target frontend URL. The tool will verify the port is listening before running the test.",
                },
                "headless": {
                    "type": "boolean",
                    "default": True,
                    "description": "Whether to run the browser in headless mode (default: True).",
                }
            },
            "required": ["script_path"],
        }

    send_callback: Optional[Callable[[OutboundMessage], None]] = None
    channel: str = "cli"
    chat_id: str = "direct"

    def __init__(self, *args, send_callback=None, channel: str = "cli", chat_id: str = "direct", **kwargs):
        super().__init__(*args, **kwargs)
        self.send_callback = send_callback
        self.channel = channel
        self.chat_id = chat_id

    async def execute(self, script_path: str, target_url: str = "http://localhost:5173", headless: bool = True) -> str:
        # 1. Parse target port and check if alive
        import urllib.parse
        parsed = urllib.parse.urlparse(target_url)
        host = parsed.hostname or "localhost"
        port = parsed.port or (80 if parsed.scheme == "http" else 443)

        # Check port
        try:
            with socket.create_connection((host, port), timeout=2.0):
                pass
        except Exception:
            return (
                f"❌ 运行失败: 无法连接到测试目标服务器 {target_url} (端口 {port} 未开放)。\n"
                f"请确保您的前端开发服务器或后端 API 已经在后台运行 (例如运行 npm run dev)。"
            )

        # Resolve script path
        p = Path(script_path).resolve()
        if not p.exists():
            return f"❌ 错误: 找不到测试脚本文件 '{script_path}'。"

        # Execute using python command
        cmd = ["python", str(p)]
        env = os.environ.copy()
        env["HEADLESS"] = "true" if headless else "false"
        env["TARGET_URL"] = target_url
        env["PYTHONUTF8"] = "1"
        env["NODE_ENV"] = "test"

        try:
            # Task 65: Streaming output passthrough (similar to ClaudeCodeTool)
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=str(p.parent),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )

            stdout_lines = []
            while True:
                line = await process.stdout.readline()
                if not line:
                    break
                decoded_line = line.decode('utf-8', errors='replace').rstrip()
                stdout_lines.append(decoded_line)

                if self.send_callback:
                    msg = OutboundMessage(
                        channel=self.channel,
                        chat_id=self.chat_id,
                        content=f"↳ [TERMINAL] {decoded_line}",
                        metadata={"_progress": True}
                    )
                    if asyncio.iscoroutinefunction(self.send_callback):
                        await self.send_callback(msg)
                    else:
                        self.send_callback(msg)

            returncode = await process.wait()
            full_output = "\n".join(stdout_lines)

            # Limit output length to prevent Context Overflow
            summary_length = 2000
            if len(full_output) > summary_length:
                summary_msg = "... (省略过长的前期日志) ...\n" + full_output[-summary_length:]
            else:
                summary_msg = full_output

            if returncode != 0:
                return (
                    f"❌ Playwright 测试运行失败 (Exit code {returncode})。\n\n"
                    f"[EvoOS Pain Feedback]\n{summary_msg}\n"
                    f"请分析上述错误日志并尝试修复代码或测试脚本。"
                )

            return f"✅ Playwright 测试全部通过！\n测试输出：\n{summary_msg}"
        except Exception as e:
            return f"❌ 执行测试时发生异常: {e}"
