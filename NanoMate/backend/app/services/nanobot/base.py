import asyncio
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from app.utils.logger import service_logger
from .core import _get_nanobot_cli, _get_run_env, CommandResult

class BaseNanobotCLI:
    def __init__(self):
        self._gateway_process: Optional[subprocess.Popen] = None
        self._agent_process: Optional[subprocess.Popen] = None
        self._gateway_task: Optional[asyncio.Task] = None
        self._agent_task: Optional[asyncio.Task] = None
        self._pid_dir = Path.home() / ".nanobot" / "pids"
        self._pid_dir.mkdir(parents=True, exist_ok=True)

    def _get_pid_file_path(self, process_type: str) -> Path:
        return self._pid_dir / f"{process_type}.pid"

    def _save_pid(self, process_type: str, pid: int) -> None:
        pid_file = self._get_pid_file_path(process_type)
        try:
            pid_file.write_text(str(pid), encoding="utf-8")
            service_logger.info(f"[PID] Saved {process_type} PID={pid} to {pid_file}")
        except Exception as e:
            service_logger.warning(f"[PID] Failed to save {process_type} PID: {e}")

    def _load_pid(self, process_type: str) -> Optional[int]:
        pid_file = self._get_pid_file_path(process_type)
        if pid_file.exists():
            try:
                pid = int(pid_file.read_text().strip())
                return pid
            except Exception as e:
                service_logger.warning(f"[PID] Failed to load {process_type} PID: {e}")
        return None

    def _delete_pid(self, process_type: str) -> None:
        pid_file = self._get_pid_file_path(process_type)
        if pid_file.exists():
            try:
                pid_file.unlink()
            except Exception as e:
                service_logger.warning(f"[PID] Failed to delete {process_type} PID file: {e}")

    def _is_process_running(self, pid: int) -> bool:
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except Exception:
            return False

    def _terminate_process_tree(self, pid: int) -> None:
        """安全地终止整个进程树，特别是在 Windows 环境下防止子进程（如 uv 启动的 python）孤立"""
        import psutil
        try:
            parent = psutil.Process(pid)
            children = parent.children(recursive=True)
            for child in children:
                try:
                    child.terminate()
                except psutil.NoSuchProcess:
                    pass
            
            gone, alive = psutil.wait_procs(children, timeout=3)
            for p in alive:
                try:
                    p.kill()
                except psutil.NoSuchProcess:
                    pass
            
            try:
                parent.terminate()
                parent.wait(timeout=3)
            except psutil.TimeoutExpired:
                parent.kill()
            except psutil.NoSuchProcess:
                pass
                
        except psutil.NoSuchProcess:
            pass
        except Exception as e:
            service_logger.warning(f"Error terminating process tree for PID {pid}: {e}")

    def _run_nanobot_command(self, args: list[str], timeout: int = 30, env: Optional[dict] = None) -> CommandResult:
        from nanobot.cli.commands import app
        import typer

        original_argv = sys.argv
        try:
            sys.argv = ["nanobot"] + args
            cli_obj = typer.main.get_command(app)
            try:
                cli_obj.main(args, standalone_mode=False)
                return CommandResult(success=True, output="", error="", returncode=0)
            except SystemExit as e:
                exit_code = e.code if e.code is not None else 0
                return CommandResult(success=exit_code == 0, output="", error="", returncode=exit_code)
            except Exception as e:
                service_logger.error(f"[NANOBOT] Error: {str(e)}")
                return CommandResult(success=False, output="", error=str(e), returncode=1)
        finally:
            sys.argv = original_argv

    async def _run_command_async(self, args: list[str], timeout: int = 30, env: Optional[dict] = None) -> CommandResult:
        cmd = _get_nanobot_cli()
        run_env = _get_run_env(env)

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd, *args, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, env=run_env
            )
            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
                return CommandResult(
                    success=process.returncode == 0,
                    output=stdout.decode("utf-8", errors="replace") if stdout else "",
                    error=stderr.decode("utf-8", errors="replace") if stderr else "",
                    returncode=process.returncode or 0
                )
            except asyncio.TimeoutError:
                try:
                    process.kill()
                    await process.wait()
                except ProcessLookupError:
                    pass
                return CommandResult(success=False, output="", error=f"Command timeout after {timeout}s", returncode=-1)
        except FileNotFoundError:
            return CommandResult(success=False, output="", error=f"Command not found: {cmd[0] if cmd else 'nanobot'}", returncode=-1)
        except Exception as e:
            return CommandResult(success=False, output="", error=str(e), returncode=-1)
