import asyncio
from datetime import datetime
from typing import Optional

from app.utils.logger import service_logger
from ..core import CommandResult
from ..base import BaseNanobotCLI

class CronMixin(BaseNanobotCLI):
    def _get_cron_service(self):
        from nanobot.config.loader import load_config
        from nanobot.cron.service import CronService

        config = load_config()
        cron_store_dir = config.workspace_path / "cron"
        return CronService(cron_store_dir)

    async def cron_list(self, include_disabled: bool = False) -> list:
        """获取定时任务列表"""
        def _list():
            try:
                cron = self._get_cron_service()
                jobs = cron.list_jobs(include_disabled=include_disabled)
                result = []
                for job in jobs:
                    try:
                        sched = "unknown"
                        if job.schedule.kind == "at" and job.schedule.at_ms:
                            sched = f"at {datetime.fromtimestamp(job.schedule.at_ms / 1000).strftime('%Y-%m-%d %H:%M:%S')}"
                        elif job.schedule.kind == "every" and job.schedule.every_ms:
                            sched = f"every {job.schedule.every_ms // 1000}s"
                        elif job.schedule.kind == "cron":
                            sched = f"cron {job.schedule.expr}"
                            if job.schedule.tz:
                                sched += f" ({job.schedule.tz})"
                        
                        status = "active" if job.enabled else "disabled"
                        
                        next_run = "never"
                        if job.state.next_run_at_ms:
                            next_run = datetime.fromtimestamp(job.state.next_run_at_ms / 1000).strftime('%Y-%m-%d %H:%M:%S')
                        
                        result.append({
                            "id": job.id,
                            "name": job.name,
                            "schedule": sched,
                            "status": status,
                            "next_run": next_run
                        })
                    except Exception as parse_e:
                        service_logger.warning(f"Cron parse error for job {job.id}: {parse_e}")
                        result.append({
                            "id": job.id,
                            "name": job.name,
                            "schedule": "Invalid format",
                            "status": "error",
                            "next_run": "Invalid time"
                        })
                return result
            except Exception as e:
                import traceback
                traceback.print_exc()
                return []
        return await asyncio.to_thread(_list)

    async def cron_add(self, name: str, message: str, every: Optional[int] = None, cron_expr: Optional[str] = None, deliver: bool = False, to: Optional[str] = None, channel: Optional[str] = None) -> CommandResult:
        """添加定时任务"""
        from nanobot.cron.types import CronSchedule
        
        def _add():
            try:
                cron = self._get_cron_service()
                schedule_kwargs = {}
                if every:
                    schedule_kwargs = {"kind": "every", "every_ms": every * 1000}
                elif cron_expr:
                    schedule_kwargs = {"kind": "cron", "expr": cron_expr}
                else:
                    return False, "", "Must specify --every or --cron"
                
                schedule = CronSchedule(**schedule_kwargs)
                job = cron.add_job(
                    name=name,
                    schedule=schedule,
                    message=message,
                    deliver=deliver,
                    to=to,
                    channel=channel
                )
                return True, f"Added job '{job.name}' ({job.id})", ""
            except Exception as e:
                return False, "", str(e)
        
        success, output, error = await asyncio.to_thread(_add)
        return CommandResult(success=success, output=output, error=error, returncode=0 if success else -1)

    async def cron_remove(self, job_id: str) -> CommandResult:
        """删除定时任务"""
        def _remove():
            try:
                cron = self._get_cron_service()
                if cron.remove_job(job_id):
                    return True, f"Removed job {job_id}", ""
                else:
                    return False, "", f"Job {job_id} not found"
            except Exception as e:
                return False, "", str(e)
        success, output, error = await asyncio.to_thread(_remove)
        return CommandResult(success=success, output=output, error=error, returncode=0 if success else -1)

    async def cron_toggle(self, job_id: str, disable: bool = False) -> CommandResult:
        """切换定时任务状态"""
        def _toggle():
            try:
                cron = self._get_cron_service()
                job = cron.enable_job(job_id, enabled=not disable)
                if job:
                    return True, f"Job '{job.name}' {'disabled' if disable else 'enabled'}", ""
                else:
                    return False, "", f"Job {job_id} not found"
            except Exception as e:
                return False, "", str(e)
        success, output, error = await asyncio.to_thread(_toggle)
        return CommandResult(success=success, output=output, error=error, returncode=0 if success else -1)

    async def cron_run(self, job_id: str, force: bool = False) -> CommandResult:
        """手动执行定时任务"""
        return CommandResult(success=False, output="", error="cron_run inside UI currently requires the agent running to trigger correctly.", returncode=-1)
