import os
import asyncio
import time
from pathlib import Path
from pydantic import Field
from typing import Optional, Callable, Any
from nanobot.agent.tools.base import Tool as BaseTool
from nanobot.bus.events import OutboundMessage

class ClaudeCodeTool(BaseTool):
    name: str = "run_claude_code"
    description: str = "Safely execute Anthropic Claude Code CLI in a specified directory. Streams output live to the frontend without waking the main agent during execution."
    
    prompt: str = Field(description="The detailed instruction or prompt for Claude Code.")
    target_dir: str = Field(description="The absolute or relative directory path where the command should be executed. The tool will automatically create it if it doesn't exist.")
    output_prefix: str = Field(default="claude_output", description="Optional prefix for the generated markdown output file.")

    send_callback: Optional[Callable[[OutboundMessage], None]] = Field(
        default=None, exclude=True, description="Callback to stream progress/logs to the frontend."
    )
    channel: str = Field(default="cli", exclude=True)
    chat_id: str = Field(default="direct", exclude=True)
    
    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": "The detailed instruction or prompt for Claude Code."
                },
                "target_dir": {
                    "type": "string",
                    "description": "The absolute or relative directory path where the command should be executed. The tool will automatically create it if it doesn't exist."
                },
                "output_prefix": {
                    "type": "string",
                    "description": "Optional prefix for the generated markdown output file."
                }
            },
            "required": ["prompt", "target_dir"]
        }

    def __init__(self, *args, send_callback=None, channel: str = "cli", chat_id: str = "direct", **kwargs):
        super().__init__(*args, **kwargs)
        self.send_callback = send_callback
        self.channel = channel
        self.chat_id = chat_id

    async def execute(self, prompt: str, target_dir: str, output_prefix: str = "claude_output") -> str:
        target_path = Path(target_dir).resolve()
        
        if not target_path.exists():
            target_path.mkdir(parents=True, exist_ok=True)
            
        wrapper_path = Path(__file__).resolve().parent.parent / "skills" / "claude-code" / "scripts" / "claude_dev_wrapper.py"
        if not wrapper_path.exists():
            return f"❌ 内部错误：找不到 Claude Code wrapper 脚本于 {wrapper_path}"

        env = os.environ.copy()
        
        cmd = ["python", str(wrapper_path), prompt, output_prefix]
        
        try:
            # Task 65: 异步流式管道透传 (Streaming Passthrough)
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=str(target_path),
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
            
            summary_length = 2000
            if len(full_output) > summary_length:
                summary = full_output[-summary_length:]
                summary_msg = f"... (省略过长的中间日志) ...\n{summary}"
            else:
                summary_msg = full_output

            if returncode != 0:
                return f"❌ 执行 Claude Code 失败 (Exit code {returncode})\n\n[EvoOS Pain Feedback]\n{summary_msg}\n请分析以上错误日志尾部并重新尝试调用 run_claude_code。"
                
            return f"✅ Claude Code 执行成功！\n目录：{target_dir}\n尾部摘要：\n{summary_msg}"
            
        except Exception as e:
            return f"❌ 调用工具时发生系统错误：{e}"
