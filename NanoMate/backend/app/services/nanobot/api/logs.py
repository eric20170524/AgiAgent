import asyncio
import re
from typing import AsyncGenerator, List, Optional
from pathlib import Path

from app.utils.logger import service_logger
from ..core import _get_nanobot_cli, _get_run_env, CommandResult
from ..base import BaseNanobotCLI

class LogsMixin(BaseNanobotCLI):
    def _get_log_file_path(self, log_type: str) -> Optional[Path]:
        """获取日志文件路径"""
        from app.utils.logger import get_log_dir
        log_dir = get_log_dir()
        # We now consolidate most logs into nanobot.log. Keep backward compatibility by listing others.
        log_files = {"backend": "backend.log", "nanobot": "nanobot.log", "api": "api.log", "service": "service.log", "gateway": "gateway.log"}
        log_file = log_files.get(log_type.lower())
        if not log_file:
            return None
        file_path = log_dir / log_file
        return file_path if file_path.exists() else None

    async def logs_query(self, log_types: Optional[List[str]] = None, level: Optional[str] = None, limit: int = 100) -> List[dict]:
        """查询历史日志"""
        def _query():
            if log_types is None:
                types = ["api", "service", "gateway"]
            else:
                types = log_types
            level_map = {"debug": "DEBUG", "info": "INFO", "warn": "WARNING", "error": "ERROR"}
            target_level = level_map.get(level.lower()) if level else None
            logs = []
            for lt in types:
                file_path = self._get_log_file_path(lt)
                if not file_path:
                    continue
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        lines = f.readlines()
                    for line in lines[-limit:]:
                        line = line.strip()
                        if not line:
                            continue
                        match = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s*\|\s*(\w+)\s*\|\s*(\S+)\s*\|\s*(.*)", line)
                        if match:
                            timestamp, lvl, logger_name, message = match.groups()
                            if target_level and lvl != target_level:
                                continue
                            logs.append({"id": f"{lt}:{len(logs)}", "timestamp": timestamp, "level": lvl.lower(), "message": message, "source": logger_name, "type": lt})
                except Exception as e:
                    service_logger.warning(f"Failed to read log file {file_path}: {e}")
            logs.sort(key=lambda x: x["timestamp"], reverse=True)
            return logs[:limit]
        
        return await asyncio.to_thread(_query)

    async def logs_stream(self, log_types: Optional[List[str]] = None, level: Optional[str] = None) -> AsyncGenerator[dict, None]:
        """实时日志流"""
        if log_types is None:
            log_types = ["api", "service", "gateway"]
        level_map = {"debug": "DEBUG", "info": "INFO", "warn": "WARNING", "error": "ERROR"}
        target_level = level_map.get(level.lower()) if level else None
        file_positions = {}
        for log_type in log_types:
            file_path = self._get_log_file_path(log_type)
            if file_path:
                file_positions[file_path] = file_path.stat().st_size if file_path.exists() else 0
        while True:
            for log_type in log_types:
                file_path = self._get_log_file_path(log_type)
                if not file_path:
                    continue
                try:
                    current_size = file_path.stat().st_size
                    last_pos = file_positions.get(file_path, 0)
                    if current_size > last_pos:
                        with open(file_path, "r", encoding="utf-8") as f:
                            f.seek(last_pos)
                            new_lines = f.readlines()
                            file_positions[file_path] = current_size
                        for line in new_lines:
                            line = line.strip()
                            if not line:
                                continue
                            match = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s*\|\s*(\w+)\s*\|\s*(\S+)\s*\|\s*(.*)", line)
                            if match:
                                timestamp, lvl, logger_name, message = match.groups()
                                if target_level and lvl != target_level:
                                    continue
                                yield {"id": f"{log_type}:{timestamp}", "timestamp": timestamp, "level": lvl.lower(), "message": message, "source": logger_name, "type": log_type}
                    elif current_size < last_pos:
                        file_positions[file_path] = 0
                except Exception as e:
                    service_logger.warning(f"Error reading log file {file_path}: {e}")
            await asyncio.sleep(0.5)
