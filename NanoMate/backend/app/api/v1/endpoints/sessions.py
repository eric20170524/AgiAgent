from fastapi import APIRouter, HTTPException
from app.utils.logger import api_logger
from nanobot.config.loader import load_config
from nanobot.session.manager import SessionManager
from pathlib import Path

router = APIRouter()

def get_workspace_dir() -> Path:
    """获取工作空间根目录"""
    try:
        config = load_config()
        workspace_path = getattr(config, 'workspace', None)
        if not workspace_path:
             workspace_path = Path.home() / ".nanobot" / "workspace"
        else:
             workspace_path = Path(workspace_path)
             
        if not workspace_path.exists():
            workspace_path.mkdir(parents=True, exist_ok=True)
            
        return workspace_path
    except Exception as e:
        fallback = Path.home() / ".nanobot" / "workspace"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback

import asyncio

@router.get("/")
async def list_sessions():
    """获取所有会话列表"""
    api_logger.info("[SESSIONS] Fetching sessions list")
    try:
        workspace_dir = get_workspace_dir()
        manager = SessionManager(workspace_dir)
        sessions = await asyncio.to_thread(manager.list_sessions)
        return {"sessions": sessions}
    except Exception as e:
        api_logger.error(f"[SESSIONS] Error listing sessions: {e}")
        raise HTTPException(status_code=500, detail=str(e))
