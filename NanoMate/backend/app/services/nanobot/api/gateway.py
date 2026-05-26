import asyncio
import os
import subprocess

from app.utils.logger import gateway_logger
from ..core import _get_nanobot_cli, _get_run_env, CommandResult
from ..base import BaseNanobotCLI

class GatewayMixin(BaseNanobotCLI):
    async def gateway_start(self, port: int = 18790, verbose: bool = False) -> CommandResult:
        """启动网关"""
        gateway_logger.info(f"Starting gateway on port {port}...")

        saved_pid = self._load_pid("gateway")
        if saved_pid and self._is_process_running(saved_pid):
            return CommandResult(success=False, output="", error="Gateway is already running")

        args = ["gateway", "--port", str(port)]
        if verbose:
            args.append("--verbose")

        try:
            cmd = _get_nanobot_cli() + args
            run_env = _get_run_env()
            gateway_logger.info(f"[gateway_start] Running command: {' '.join(cmd)}")
            self._gateway_process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding='utf-8',
                errors='replace',
                shell=(os.name == 'nt'),
                env=run_env
            )
            self._save_pid("gateway", self._gateway_process.pid)
            gateway_logger.info(f"Gateway started (PID: {self._gateway_process.pid})")

            import threading

            def monitor_process(proc, name):
                def read_stream(stream, log_func):
                    for line in iter(stream.readline, ''):
                        if line:
                            text_line = line.strip()
                            log_func(f"[{name}] {text_line}")
                
                stdout_thread = threading.Thread(target=read_stream, args=(proc.stdout, gateway_logger.info), daemon=True)
                stderr_thread = threading.Thread(target=read_stream, args=(proc.stderr, gateway_logger.error), daemon=True)
                
                stdout_thread.start()
                stderr_thread.start()
                
                retcode = proc.wait()
                gateway_logger.info(f"[{name}] exited with code: {retcode}")

            monitor_thread = threading.Thread(target=monitor_process, args=(self._gateway_process, "gateway"), daemon=True)
            monitor_thread.start()

            return CommandResult(success=True, output=f"Gateway starting on port {port}...")
        except Exception as e:
            gateway_logger.error(f"Failed to start gateway: {str(e)}")
            return CommandResult(success=False, output="", error=str(e))

    async def gateway_stop(self) -> CommandResult:
        """停止网关"""
        process_running = self._gateway_process and self._gateway_process.poll() is None

        saved_pid = self._load_pid("gateway")
        pid_running = False
        if saved_pid:
            pid_running = self._is_process_running(saved_pid)

        if not process_running and not pid_running:
            self._delete_pid("gateway")
            return CommandResult(success=False, output="", error="Gateway is not running")

        try:
            def _stop():
                if self._gateway_process and self._gateway_process.poll() is None:
                    self._gateway_process.terminate()
                    try:
                        self._gateway_process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        self._gateway_process.kill()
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
                self._delete_pid("gateway")
                return CommandResult(success=True, output="Gateway stopped")

            return await asyncio.to_thread(_stop)
        except Exception as e:
            return CommandResult(success=False, output="", error=str(e))

    def gateway_status(self) -> dict:
        """网关状态"""
        gateway_logger.info("[gateway_status] Checking status...")
        if self._gateway_process and self._gateway_process.poll() is None:
            gateway_logger.info(f"[gateway_status] Found in memory: running=True, pid={self._gateway_process.pid}")
            return {"running": True, "pid": self._gateway_process.pid}

        saved_pid = self._load_pid("gateway")
        gateway_logger.info(f"[gateway_status] Saved PID from file: {saved_pid}")
        if saved_pid:
            is_running = self._is_process_running(saved_pid)
            gateway_logger.info(f"[gateway_status] Process check: pid={saved_pid}, is_running={is_running}")
            if is_running:
                return {"running": True, "pid": saved_pid}

        if saved_pid:
            self._delete_pid("gateway")
            gateway_logger.info(f"[gateway_status] Cleaned up invalid PID file: {saved_pid}")

        gateway_logger.info("[gateway_status] Gateway is not running")
        return {"running": False}
