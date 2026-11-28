"""
NanoMate API Router

提供 nanobot CLI 操作的 REST API
"""

import asyncio
import json
import time
from typing import Optional
from fastapi import APIRouter, Body, HTTPException, Depends, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.utils.logger import api_logger, mask_sensitive


router = APIRouter()


# ============== 请求/响应模型 ==============

class OnboardRequest(BaseModel):
    """初始化请求"""
    pass


class GatewayStartRequest(BaseModel):
    """网关启动请求"""
    port: int = 18790
    verbose: bool = False


class AgentStartRequest(BaseModel):
    """Agent 启动请求"""
    mode: str = "interactive"  # "interactive" or "daemon"


class AgentConfigUpdateRequest(BaseModel):
    """Agent 配置更新请求"""
    provider: Optional[str] = None
    model: Optional[str] = None
    max_tokens: Optional[int] = None
    temperature: Optional[float] = None


class CronAddRequest(BaseModel):
    """添加定时任务请求"""
    name: str
    message: str
    every: Optional[int] = None
    cron_expr: Optional[str] = None
    tz: Optional[str] = None
    deliver: bool = False
    to: Optional[str] = None
    channel: Optional[str] = None


class CronToggleRequest(BaseModel):
    """定时任务状态切换请求"""
    disable: bool = False


class ProviderLoginRequest(BaseModel):
    """Provider 登录请求"""
    provider: str


class ProviderUpdateRequest(BaseModel):
    """供应商配置更新请求"""
    api_key: Optional[str] = None
    api_base: Optional[str] = None
    model: Optional[str] = None
    extra_headers: Optional[dict[str, str]] = None


class ProviderTestRequest(BaseModel):
    """供应商连接测试请求（可选覆盖表单中的未保存配置）"""
    api_key: Optional[str] = None
    api_base: Optional[str] = None
    model: Optional[str] = None
    extra_headers: Optional[dict[str, str]] = None


class ChannelUpdateRequest(BaseModel):
    """通道配置更新请求"""
    enabled: Optional[bool] = None
    # WhatsApp
    bridge_url: Optional[str] = None
    bridge_token: Optional[str] = None
    allow_from: Optional[list[str]] = None
    # Telegram
    token: Optional[str] = None
    proxy: Optional[str] = None
    reply_to_message: Optional[bool] = None
    # Discord
    gateway_url: Optional[str] = None
    intents: Optional[int] = None
    # Feishu
    app_id: Optional[str] = None
    app_secret: Optional[str] = None
    encrypt_key: Optional[str] = None
    verification_token: Optional[str] = None
    react_emoji: Optional[str] = None
    # Mochat
    base_url: Optional[str] = None
    socket_url: Optional[str] = None
    claw_token: Optional[str] = None
    agent_user_id: Optional[str] = None
    sessions: Optional[list[str]] = None
    panels: Optional[list[str]] = None
    # DingTalk
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    # Email
    imap_host: Optional[str] = None
    imap_port: Optional[int] = None
    imap_username: Optional[str] = None
    imap_password: Optional[str] = None
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    smtp_username: Optional[str] = None
    smtp_password: Optional[str] = None
    from_address: Optional[str] = None
    # Slack
    app_token: Optional[str] = None
    bot_token: Optional[str] = None
    # QQ
    uin: Optional[str] = None
    secret: Optional[str] = None
    # AgentMate
    broker: Optional[str] = None
    port: Optional[int] = None
    username: Optional[str] = None
    use_tls: Optional[bool] = None
    device_id: Optional[str] = None
    # Generic
    # 其他字段可以通过 extra 传递


class ChannelToggleRequest(BaseModel):
    """通道启用/禁用请求"""
    enabled: bool = True


# ============== 依赖 ==============

def get_nanobot_service():
    """获取 nanobot CLI 服务"""
    from app.services.nanobot import get_cli
    return get_cli()


# ============== 基础 API ==============

@router.get("/status")
async def get_status(service=Depends(get_nanobot_service)):
    """获取 nanobot 状态"""
    try:
        status_info = await service.status()
        return status_info
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/onboard")
async def onboard(
    request: OnboardRequest,
    service=Depends(get_nanobot_service)
):
    """初始化 nanobot 配置"""
    api_logger.info("[ONBOARD] Starting NanoMate initialization...")
    try:
        result = await service.onboard()
        if result.success:
            api_logger.info("[ONBOARD] Success")
            return {"success": True, "message": result.output}
        else:
            api_logger.warning(f"[ONBOARD] Failed: {result.error}")
            raise HTTPException(status_code=400, detail=result.error)
    except Exception as e:
        api_logger.error(f"[ONBOARD] Error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# ============== Agent API ==============


# ============== Agent 控制 API ==============

@router.get("/agent/status")
async def agent_status(service=Depends(get_nanobot_service)):
    """获取 Agent 状态"""
    return service.agent_status()


@router.post("/agent/start")
async def agent_start(
    request: AgentStartRequest,
    service=Depends(get_nanobot_service)
):
    """启动 Agent"""
    api_logger.info(f"[AGENT] Starting agent in {request.mode} mode...")
    result = await service.agent_start(mode=request.mode)

    if result.success:
        api_logger.info(f"[AGENT] Started successfully")
        return {"success": True, "message": result.output}
    else:
        api_logger.warning(f"[AGENT] Failed to start: {result.error}")
        raise HTTPException(status_code=400, detail=result.error)


@router.post("/agent/stop")
async def agent_stop(service=Depends(get_nanobot_service)):
    """停止 Agent"""
    api_logger.info("[AGENT] Stopping agent...")
    result = await service.agent_stop()

    if result.success:
        api_logger.info("[AGENT] Stopped successfully")
        return {"success": True, "message": result.output}
    else:
        api_logger.warning(f"[AGENT] Failed to stop: {result.error}")
        raise HTTPException(status_code=400, detail=result.error)


@router.get("/agent/config")
async def agent_config_get(service=Depends(get_nanobot_service)):
    """获取 Agent 配置"""
    return await service.agent_config_get()


@router.put("/agent/config")
async def agent_config_update(
    request: AgentConfigUpdateRequest,
    service=Depends(get_nanobot_service)
):
    """更新 Agent 配置"""
    config_updates = {k: v for k, v in request.model_dump().items() if v is not None}

    api_logger.info(f"[AGENT] Updating config: {config_updates}")
    result = await service.agent_config_update(config_updates)

    if result.success:
        api_logger.info("[AGENT] Config updated successfully")
        return {"success": True, "message": result.output}
    else:
        api_logger.warning(f"[AGENT] Failed to update config: {result.error}")
        raise HTTPException(status_code=400, detail=result.error)


# ============== Gateway API ==============

gateway_router = APIRouter()


@gateway_router.get("/status")
async def gateway_status(service=Depends(get_nanobot_service)):
    """获取网关状态"""
    return service.gateway_status()


@gateway_router.post("/start")
async def gateway_start(
    request: GatewayStartRequest,
    service=Depends(get_nanobot_service)
):
    """启动网关"""
    api_logger.info(f"[GATEWAY] Starting gateway on port {request.port}...")
    result = await service.gateway_start(
        port=request.port,
        verbose=request.verbose
    )

    if result.success:
        api_logger.info(f"[GATEWAY] Started successfully")
        return {"success": True, "message": result.output}
    else:
        api_logger.warning(f"[GATEWAY] Failed to start: {result.error}")
        raise HTTPException(status_code=400, detail=result.error)


@gateway_router.post("/stop")
async def gateway_stop(service=Depends(get_nanobot_service)):
    """停止网关"""
    api_logger.info("[GATEWAY] Stopping gateway...")
    result = await service.gateway_stop()

    if result.success:
        api_logger.info("[GATEWAY] Stopped successfully")
        return {"success": True, "message": result.output}
    else:
        api_logger.warning(f"[GATEWAY] Failed to stop: {result.error}")
        raise HTTPException(status_code=400, detail=result.error)


# ============== Channels API ==============

channels_router = APIRouter()


@channels_router.get("/status")
async def channels_status(service=Depends(get_nanobot_service)):
    """获取通道状态"""
    return await service.channels_status()


@channels_router.post("/login")
async def channels_login(service=Depends(get_nanobot_service)):
    """WhatsApp QR 登录 (返回说明)"""
    # Note: 这是一个长时间运行的进程，需要通过 WebSocket 或 SSE 处理
    return {
        "message": "Please run 'nanobot channels login' in terminal to scan QR code",
        "note": "This command requires interactive terminal"
    }


@channels_router.get("/{channel_name}")
async def channel_get(
    channel_name: str,
    service=Depends(get_nanobot_service)
):
    """获取通道配置"""
    result = await service.channel_get(channel_name)

    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])

    return result


@channels_router.put("/{channel_name}")
async def channel_update(
    channel_name: str,
    request: ChannelUpdateRequest,
    service=Depends(get_nanobot_service)
):
    """更新通道配置"""
    # 过滤掉 None 值
    config_updates = {k: v for k, v in request.model_dump().items() if v is not None}

    api_logger.info(f"[CHANNEL] Updating channel '{channel_name}'")
    api_logger.debug(f"[CHANNEL] Config keys: {list(config_updates.keys())}")

    result = await service.channel_update(channel_name, config_updates)

    if result.success:
        api_logger.info(f"[CHANNEL] Channel '{channel_name}' updated successfully")
        return {"success": True, "message": result.output}
    else:
        api_logger.warning(f"[CHANNEL] Failed to update channel '{channel_name}': {result.error}")
        raise HTTPException(status_code=400, detail=result.error)


@channels_router.post("/{channel_name}/toggle")
async def channel_toggle(
    channel_name: str,
    request: ChannelToggleRequest,
    service=Depends(get_nanobot_service)
):
    """启用/禁用通道"""
    api_logger.info(f"[CHANNEL] Toggling channel '{channel_name}' to {request.enabled}")
    result = await service.channel_toggle(channel_name, request.enabled)

    if result.success:
        return {"success": True, "message": result.output}
    else:
        raise HTTPException(status_code=400, detail=result.error)


# ============== Cron API ==============

cron_router = APIRouter()


@cron_router.get("/list")
async def cron_list(
    all: bool = False,
    service=Depends(get_nanobot_service)
):
    """获取定时任务列表"""
    jobs = await service.cron_list(include_disabled=all)
    return {"jobs": jobs}


@cron_router.post("/add")
async def cron_add(
    request: CronAddRequest,
    service=Depends(get_nanobot_service)
):
    """添加定时任务"""
    api_logger.info(f"[CRON] Adding cron job '{request.name}'")
    result = await service.cron_add(
        name=request.name,
        message=request.message,
        every=request.every,
        cron_expr=request.cron_expr,
        deliver=request.deliver,
        to=request.to,
        channel=request.channel
    )

    if result.success:
        api_logger.info(f"[CRON] Job '{request.name}' added successfully")
        return {"success": True, "message": result.output}
    else:
        raise HTTPException(status_code=400, detail=result.error)


@cron_router.delete("/{job_id}")
async def cron_remove(
    job_id: str,
    service=Depends(get_nanobot_service)
):
    """删除定时任务"""
    result = await service.cron_remove(job_id)

    if result.success:
        return {"success": True, "message": result.output}
    else:
        raise HTTPException(status_code=400, detail=result.error)


@cron_router.post("/{job_id}/toggle")
async def cron_toggle(
    job_id: str,
    request: CronToggleRequest,
    service=Depends(get_nanobot_service)
):
    """启用/禁用定时任务"""
    result = await service.cron_toggle(job_id, disable=request.disable)

    if result.success:
        return {"success": True, "message": result.output}
    else:
        raise HTTPException(status_code=400, detail=result.error)


@cron_router.post("/{job_id}/run")
async def cron_run(
    job_id: str,
    force: bool = False,
    service=Depends(get_nanobot_service)
):
    """手动执行定时任务"""
    result = await service.cron_run(job_id, force=force)

    if result.success:
        return {"success": True, "response": result.output}
    else:
        raise HTTPException(status_code=400, detail=result.error)


# ============== Provider API ==============

provider_router = APIRouter()


@provider_router.post("/login")
async def provider_login(
    request: ProviderLoginRequest,
    service=Depends(get_nanobot_service)
):
    """OAuth 登录"""
    result = await service.provider_login(request.provider)

    if result.success:
        return {"success": True, "message": result.output}
    else:
        raise HTTPException(status_code=400, detail=result.error)


@provider_router.get("/{provider_name}")
async def provider_get(
    provider_name: str,
    service=Depends(get_nanobot_service)
):
    """获取供应商配置"""
    result = await service.provider_get(provider_name)

    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])

    return result


@provider_router.put("/{provider_name}")
async def provider_update(
    provider_name: str,
    request: ProviderUpdateRequest,
    service=Depends(get_nanobot_service)
):
    """更新供应商配置"""
    # 过滤掉 None 值
    config_updates = {k: v for k, v in request.model_dump().items() if v is not None}

    api_logger.info(f"[PROVIDER] Updating provider '{provider_name}'")
    if 'api_key' in config_updates and config_updates['api_key']:
        api_logger.debug(f"[PROVIDER] API key provided (masked): {mask_sensitive(config_updates['api_key'])}")
    if 'api_base' in config_updates and config_updates['api_base']:
        api_logger.debug(f"[PROVIDER] API base: {config_updates['api_base']}")

    result = await service.provider_update(provider_name, config_updates)

    if result.success:
        api_logger.info(f"[PROVIDER] Provider '{provider_name}' updated successfully")
        return {"success": True, "message": result.output}
    else:
        api_logger.warning(f"[PROVIDER] Failed to update provider '{provider_name}': {result.error}")
        raise HTTPException(status_code=400, detail=result.error)


@provider_router.delete("/{provider_name}")
async def provider_clear(
    provider_name: str,
    service=Depends(get_nanobot_service)
):
    """清除供应商配置"""
    result = await service.provider_clear(provider_name)
    if result.success:
        api_logger.info(f"[PROVIDER] Provider '{provider_name}' cleared successfully")
        return {"success": True, "message": result.output}
    else:
        api_logger.warning(f"[PROVIDER] Failed to clear provider '{provider_name}': {result.error}")
        raise HTTPException(status_code=400, detail=result.error)


@provider_router.post("/{provider_name}/test")
async def provider_test_route(
    provider_name: str,
    request: Optional[ProviderTestRequest] = Body(default=None),
    service=Depends(get_nanobot_service)
):
    """测试供应商连接"""
    overrides = request.model_dump(exclude_none=True) if request else None
    result = await service.provider_test(provider_name, overrides=overrides)
    if result.success:
        return {"success": True, "message": result.output}
    else:
        raise HTTPException(status_code=400, detail=result.error)


# ============== Logs API ==============

logs_router = APIRouter()


class LogsQueryParams(BaseModel):
    """日志查询参数"""
    log_types: Optional[list[str]] = None
    level: Optional[str] = None
    limit: int = 100

def _read_log_files_sync():
    import os
    from pathlib import Path

    log_files = []

    # Potential log directories
    base_dirs = [
        Path.home() / ".nanobot" / "logs",
        Path.home() / ".nanobot_app" / "logs",
        Path(__file__).resolve().parent.parent.parent.parent.parent / "logs" # workspace/logs fallback
    ]

    for log_dir in base_dirs:
        if log_dir.exists() and log_dir.is_dir():
            for entry in log_dir.iterdir():
                if entry.is_file() and entry.suffix == '.log':
                    try:
                        stat = entry.stat()
                        log_files.append({
                            "name": entry.name,
                            "path": str(entry.absolute()),
                            "size": stat.st_size,
                            "modified": stat.st_mtime
                        })
                    except Exception as e:
                        api_logger.warning(f"Failed to read log file stat {entry}: {e}")

    # Sort files by modified time descending
    log_files.sort(key=lambda x: x["modified"], reverse=True)
    return {"files": log_files}

@logs_router.get("/files")
async def get_log_files():
    """获取可用日志文件列表"""
    import asyncio
    return await asyncio.to_thread(_read_log_files_sync)


# ============== Diagnostics API ==============

diagnostics_router = APIRouter()

@diagnostics_router.get("/agentmate")
async def diagnose_agentmate(service=Depends(get_nanobot_service)):
    """主动探测 AgentMate 云端连通性"""
    import asyncio
    
    def _run_probe():
        from nanobot.channels.agentmate import AgentMateChannel
        from nanobot.config.loader import load_config
        from nanobot.bus.queue import MessageBus
        
        try:
            config = load_config()
            am_config = getattr(config.channels, 'agentmate', None)
            if not am_config or not getattr(am_config, 'enabled', False):
                return {"status": "error", "error": "AgentMate channel is not enabled"}
                
            bus = MessageBus()
            # Instantiate a temporary channel just for probing
            # It connects, probes, and disconnects.
            channel = AgentMateChannel(am_config, bus)
            channel._is_probe = True
            
            # We need to run this async logic in a proper loop
            # since _run_probe is called via asyncio.to_thread, we create a new event loop
            async def _probe():
                await channel.start()
                # Wait a bit for connection
                await asyncio.sleep(1)
                result = await channel.probe_cloud(timeout=5.0)
                await channel.stop()
                return result
                
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                result = loop.run_until_complete(_probe())
                return result
            finally:
                loop.close()
        except Exception as e:
            return {"status": "error", "error": str(e)}

    # Call the blocking probe function in a thread
    api_logger.info("[DIAGNOSTICS] Probing AgentMate cloud...")
    result = await asyncio.to_thread(_run_probe)
    return result


# 添加子路由
router.include_router(gateway_router, prefix="/gateway", tags=["gateway"])
router.include_router(channels_router, prefix="/channels", tags=["channels"])
router.include_router(cron_router, prefix="/cron", tags=["cron"])
router.include_router(provider_router, prefix="/providers", tags=["provider"])
router.include_router(logs_router, prefix="/logs", tags=["logs"])
router.include_router(diagnostics_router, prefix="/diagnostics", tags=["diagnostics"])

from app.api.v1.endpoints.workspace import router as workspace_router
router.include_router(workspace_router, prefix="/workspace", tags=["workspace"])
from app.api.v1.endpoints.sessions import router as sessions_router
router.include_router(sessions_router, prefix="/sessions", tags=["sessions"])
from app.api.v1.endpoints.terminal import terminal_router
router.include_router(terminal_router, prefix="/terminal", tags=["terminal"])
