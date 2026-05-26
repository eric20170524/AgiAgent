import os
import json
import asyncio
import sys
import tempfile
from typing import Any, Dict, Optional
from loguru import logger
from nanobot.agent.tools.base import Tool

CRUCIBLE_RUNNER_SCRIPT = """
import sys
import traceback
import json

class RealtimeStream:
    def __init__(self, stream_type):
        self.stream_type = stream_type
        
    def write(self, text):
        if not text: return
        sys.__stdout__.write(json.dumps({"type": self.stream_type, "data": text}) + "\\n")
        sys.__stdout__.flush()
        
    def flush(self):
        pass

def main():
    global_env = {}
    
    while True:
        try:
            line = sys.stdin.readline()
            if not line:
                break
                
            req = json.loads(line.strip())
            code = req.get("code", "")
            
            old_stdout = sys.stdout
            old_stderr = sys.stderr
            sys.stdout = RealtimeStream("stdout")
            sys.stderr = RealtimeStream("stderr")
            
            exit_code = 0
            
            try:
                exec(code, global_env)
            except Exception as e:
                exit_code = 1
                traceback.print_exc()
            finally:
                sys.stdout = old_stdout
                sys.stderr = old_stderr
                
            resp = {
                "type": "done",
                "exit_code": exit_code
            }
            print(json.dumps(resp))
            sys.stdout.flush()
        except Exception as outer_e:
            sys.stdout = sys.__stdout__
            sys.stderr = sys.__stderr__
            print(json.dumps({"type": "done", "error": str(outer_e), "exit_code": 1}))
            sys.stdout.flush()

if __name__ == "__main__":
    main()
"""

class CrucibleCodeExecutorTool(Tool):
    """
    EvoOS L1 Stateful Crucible Sandbox.
    Maintains a persistent Python subprocess to execute code across multiple turns.
    """

    def __init__(self, timeout: int = 120, send_callback=None, channel: str = "cli", chat_id: str = "direct"):
        self.timeout = timeout
        self.send_callback = send_callback
        self.channel = channel
        self.chat_id = chat_id
        self._process: Optional[asyncio.subprocess.Process] = None
        self._runner_file = None

    @property
    def name(self) -> str:
        return "crucible_code_executor"

    @property
    def description(self) -> str:
        return (
            "EvoOS L1 Crucible: Execute Python code in a stateful, persistent sandbox environment. "
            "Variables and imports are preserved across multiple executions. "
            "Use this for complex data processing, debugging, or stateful scripting. "
            "If an error occurs (exit code != 0), analyze the stderr and rewrite your code to try again."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "The complete Python script to execute in the stateful environment.",
                }
            },
            "required": ["code"],
        }

    async def _start_process(self):
        if self._process is not None and self._process.returncode is None:
            return

        self._runner_file = tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False)
        self._runner_file.write(CRUCIBLE_RUNNER_SCRIPT)
        self._runner_file.close()

        logger.info("Crucible Sandbox: Starting stateful Python subprocess.")
        
        # Inject current env plus any necessary API keys (like EnhancedExecTool)
        env = os.environ.copy()
        
        self._process = await asyncio.create_subprocess_exec(
            sys.executable, self._runner_file.name,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env
        )

    async def _stop_process(self):
        if self._process is not None:
            try:
                self._process.kill()
                await self._process.wait()
            except ProcessLookupError:
                pass
            self._process = None

        if self._runner_file and os.path.exists(self._runner_file.name):
            os.unlink(self._runner_file.name)
            self._runner_file = None

    async def execute(self, code: str, **kwargs: Any) -> str:
        await self._start_process()

        if not self._process or not self._process.stdin or not self._process.stdout:
            return "Error: Crucible Sandbox failed to start."

        req = json.dumps({"code": code}) + "\n"
        
        try:
            # Send code
            self._process.stdin.write(req.encode('utf-8'))
            await self._process.stdin.drain()
            
            # Wait for response line by line
            stdout_txt = ""
            stderr_txt = ""
            error_txt = ""
            exit_code = 0
            
            from nanobot.bus.events import OutboundMessage
            
            while True:
                line = await asyncio.wait_for(self._process.stdout.readline(), timeout=self.timeout)
                if not line:
                    stderr_output = await self._process.stderr.read()
                    await self._stop_process()
                    return f"Error: Crucible Process died unexpectedly.\nSTDERR: {stderr_output.decode('utf-8')}"
                
                try:
                    resp = json.loads(line.decode('utf-8'))
                except json.JSONDecodeError:
                    continue
                    
                msg_type = resp.get("type")
                if msg_type == "done":
                    exit_code = resp.get("exit_code", 0)
                    error_txt = resp.get("error", "")
                    break
                elif msg_type in ("stdout", "stderr"):
                    data = resp.get("data", "")
                    if msg_type == "stdout":
                        stdout_txt += data
                    else:
                        stderr_txt += data
                        
                    if self.send_callback:
                        await self.send_callback(OutboundMessage(
                            channel=self.channel,
                            chat_id=self.chat_id,
                            content=f"[TERMINAL] {data.strip()}",
                            metadata={"_progress": True}
                        ))
            
            result = f"Exit Code: {exit_code}\n"
            if stdout_txt:
                result += f"\n--- STDOUT ---\n{stdout_txt}"
            if stderr_txt:
                result += f"\n--- STDERR ---\n{stderr_txt}"
            if error_txt:
                result += f"\n--- INTERNAL ERROR ---\n{error_txt}"
                
            if exit_code != 0:
                result = f"[EvoOS Pain Feedback] Execution Failed! Analyze the following output and attempt to self-heal your code:\n{result}"
                
            return result.strip()
            
        except asyncio.TimeoutError:
            await self._stop_process()
            return f"Error: Execution timed out after {self.timeout} seconds. The environment was reset."
        except Exception as e:
            await self._stop_process()
            return f"Error communicating with Crucible Sandbox: {str(e)}"

    def __del__(self):
        # Synchronous cleanup attempt
        if self._runner_file and os.path.exists(self._runner_file.name):
            try:
                os.unlink(self._runner_file.name)
            except:
                pass
