import asyncio
import os
import subprocess
from typing import AsyncGenerator

from app.utils.logger import service_logger
from ..core import _get_nanobot_cli, _get_run_env, CommandResult
from ..base import BaseNanobotCLI

class AgentMixin(BaseNanobotCLI):
    async def chat_stream(self, message: str, session_id: str = "cli:direct", timeout: int = 3600) -> AsyncGenerator[str, None]:
        """流式对话"""
        cmd = _get_nanobot_cli() + ["agent", "-m", message, "-s", session_id, "--no-markdown"]
        run_env = _get_run_env({"NANOBOT_QUIET": "1"})

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT, env=run_env
            )

            try:
                start_time = asyncio.get_event_loop().time()
                absolute_timeout = 3600.0  # 绝对最大超时时间 1小时
                
                read_task = asyncio.create_task(process.stdout.readline())
                
                while True:
                    if asyncio.get_event_loop().time() - start_time > absolute_timeout:
                        process.kill()
                        yield "\n[Error: Absolute timeout exceeded]"
                        break
                        
                    done, pending = await asyncio.wait([read_task], timeout=15.0)
                    
                    if done:
                        line = read_task.result()
                        if not line:
                            break
                        decoded_line = line.decode("utf-8", errors="replace")
                        
                        # Filter out purely cosmetic/cleanup warnings from CLI output
                        noise_patterns = [
                            "Exception ignored in:",
                            "RuntimeError: Event loop is closed",
                            "BaseSubprocessTransport.__del__",
                            "gc.collect()",
                            "Git store init failed",
                        ]
                        if any(p in decoded_line for p in noise_patterns):
                            service_logger.debug(f"[Agent CLI Noise] {decoded_line.strip()}")
                            read_task = asyncio.create_task(process.stdout.readline())
                            continue

                        if "Error" in decoded_line or "Exception" in decoded_line or "Traceback" in decoded_line:
                            service_logger.error(f"[Agent CLI] {decoded_line.strip()}")
                        yield decoded_line
                        read_task = asyncio.create_task(process.stdout.readline())
                    else:
                        yield "\n  ↳ [System: 仍在后台执行长耗时任务，请耐心等待...]\n"
                        
                await process.wait()
            finally:
                if process.returncode is None:
                    try:
                        process.kill()
                        await process.wait()
                    except ProcessLookupError:
                        pass
                if not read_task.done():
                    read_task.cancel()
        except Exception as e:
            yield f"\n[Error: {str(e)}]"

    async def status(self) -> dict:
        """获取 nanobot 状态"""
        def _get_status():
            from nanobot.config.loader import load_config
            try:
                config = load_config()
                status_info = {"configured": True, "model": config.agents.defaults.model, "providers": {}}

                # Check all provider configurations dynamically
                if hasattr(config, "providers"):
                    from nanobot.providers.registry import find_by_name
                    providers_data = config.providers.model_dump() if hasattr(config.providers, "model_dump") else config.providers.dict()
                    for provider_name, provider_config in providers_data.items():
                        spec = find_by_name(provider_name)
                        is_local = spec.is_local if spec else (provider_name in {"ollama", "vllm", "custom"})
                        
                        if isinstance(provider_config, dict):
                            api_key = provider_config.get("api_key")
                            api_base = provider_config.get("api_base")
                            status_info["providers"][provider_name] = bool(api_key or (is_local and api_base))
                        elif hasattr(provider_config, "api_key"):
                            api_key = provider_config.api_key
                            api_base = getattr(provider_config, "api_base", None)
                            status_info["providers"][provider_name] = bool(api_key or (is_local and api_base))

                return status_info
            except Exception as e:
                return {"configured": False, "error": str(e), "message": "NanoMate not configured. Run 'nanobot onboard' first."}

        return await asyncio.to_thread(_get_status)

    async def onboard(self) -> CommandResult:
        """初始化配置"""
        def _sync_onboard():
            try:
                from nanobot.config.loader import get_config_path, load_config, save_config
                from nanobot.config.schema import Config
                from nanobot.utils.helpers import get_workspace_path
                config_path = get_config_path()
                config = Config()
                save_config(config)
                workspace = get_workspace_path()
                workspace.mkdir(parents=True, exist_ok=True)
                return CommandResult(success=True, output=f"Config created at {config_path}\nWorkspace created at {workspace}")
            except Exception as e:
                return CommandResult(success=False, output="", error=str(e))
        
        return await asyncio.to_thread(_sync_onboard)

    async def agent_start(self, mode: str = "interactive") -> CommandResult:
        """启动 Agent"""
        saved_pid = self._load_pid("agent")
        if saved_pid and self._is_process_running(saved_pid):
            return CommandResult(success=False, output="", error="Agent is already running")

        if saved_pid:
            self._delete_pid("agent")
            service_logger.info(f"Cleaned up invalid agent PID file: {saved_pid}")

        args = ["agent"]

        try:
            cmd = _get_nanobot_cli() + args
            run_env = _get_run_env()
            self._agent_process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding='utf-8',
                errors='replace',
                shell=(os.name == 'nt'),
                env=run_env
            )
            self._save_pid("agent", self._agent_process.pid)
            service_logger.info(f"Agent started (PID: {self._agent_process.pid})")

            import threading
            def monitor_process(proc, name):
                def read_stream(stream, log_func):
                    for line in iter(stream.readline, ''):
                        if line:
                            text_line = line.strip()
                            log_func(f"[{name}] {text_line}")
                
                stdout_thread = threading.Thread(target=read_stream, args=(proc.stdout, service_logger.info), daemon=True)
                stderr_thread = threading.Thread(target=read_stream, args=(proc.stderr, service_logger.error), daemon=True)
                
                stdout_thread.start()
                stderr_thread.start()
                
                retcode = proc.wait()
                service_logger.info(f"[{name}] exited with code: {retcode}")

            monitor_thread = threading.Thread(target=monitor_process, args=(self._agent_process, "agent"), daemon=True)
            monitor_thread.start()

            return CommandResult(success=True, output=f"Agent started in {mode} mode (PID: {self._agent_process.pid})")
        except Exception as e:
            return CommandResult(success=False, output="", error=str(e))

    async def agent_stop(self) -> CommandResult:
        """停止 Agent"""
        process_running = self._agent_process and self._agent_process.poll() is None

        saved_pid = self._load_pid("agent")
        pid_running = False
        if saved_pid:
            pid_running = self._is_process_running(saved_pid)

        if not process_running and not pid_running:
            self._delete_pid("agent")
            return CommandResult(success=False, output="", error="Agent is not running")

        try:
            def _stop():
                if self._agent_process and self._agent_process.poll() is None:
                    self._agent_process.terminate()
                    try:
                        self._agent_process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        self._agent_process.kill()
                elif pid_running:
                    try:
                        import os
                        import signal
                        import time
                        import sys
                        import subprocess
                        if sys.platform == 'win32':
                            subprocess.run(['taskkill', '/F', '/T', '/PID', str(saved_pid)], capture_output=True)
                        else:
                            os.kill(saved_pid, signal.SIGTERM)
                            time.sleep(1)
                            try:
                                os.kill(saved_pid, 0)
                                os.kill(saved_pid, signal.SIGKILL)
                            except Exception:
                                pass
                    except Exception as ex:
                        pass
                self._delete_pid("agent")
                return CommandResult(success=True, output="Agent stopped")

            return await asyncio.to_thread(_stop)
        except Exception as e:
            return CommandResult(success=False, output="", error=str(e))

    def agent_status(self) -> dict:
        """Agent 状态"""
        if self._agent_process and self._agent_process.poll() is None:
            return {"running": True, "pid": self._agent_process.pid}

        saved_pid = self._load_pid("agent")
        if saved_pid:
            if self._is_process_running(saved_pid):
                return {"running": True, "pid": saved_pid}

        if saved_pid:
            self._delete_pid("agent")
            service_logger.info(f"[agent_status] Cleaned up invalid PID file: {saved_pid}")

        return {"running": False}

    async def agent_config_get(self) -> dict:
        """获取 Agent 配置"""
        def _get():
            from nanobot.config.loader import load_config
            config = load_config()
            agents_config = config.agents.defaults
            return {"provider": agents_config.provider, "model": agents_config.model, "max_tokens": agents_config.max_tokens, "temperature": agents_config.temperature}
        
        return await asyncio.to_thread(_get)

    async def agent_config_update(self, config_updates: dict) -> CommandResult:
        """更新 Agent 配置"""
        def _update():
            from nanobot.config.loader import load_config, save_config
            try:
                config = load_config()
                if "provider" in config_updates:
                    config.agents.defaults.provider = config_updates["provider"]
                if "model" in config_updates:
                    config.agents.defaults.model = config_updates["model"]
                if "max_tokens" in config_updates:
                    config.agents.defaults.max_tokens = config_updates["max_tokens"]
                if "temperature" in config_updates:
                    config.agents.defaults.temperature = config_updates["temperature"]
                save_config(config)
                return CommandResult(success=True, output="Agent config updated successfully")
            except Exception as e:
                return CommandResult(success=False, output="", error=str(e))
        
        return await asyncio.to_thread(_update)
