from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import os
from pathlib import Path

from app.utils.logger import api_logger
from nanobot.config.loader import load_config

router = APIRouter()

def get_workspace_dir() -> Path:
    """获取工作空间根目录"""
    try:
        config = load_config()
        # Nanobot 核心库的工作空间配置可能是 workspace 或者 storage.workspace
        # 默认 fallback 到 ~/.nanobot/workspace
        workspace_path = getattr(config, 'workspace', None)
        if not workspace_path:
             workspace_path = Path.home() / ".nanobot" / "workspace"
        else:
             workspace_path = Path(workspace_path)
             
        if not workspace_path.exists():
            workspace_path.mkdir(parents=True, exist_ok=True)
            
        return workspace_path
    except Exception as e:
        api_logger.error(f"[WORKSPACE] Failed to get workspace dir: {e}")
        # 兜底
        fallback = Path.home() / ".nanobot" / "workspace"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback

import asyncio

def build_tree(dir_path: Path, ignore_dirs=('.git', '__pycache__', '.venv', 'node_modules', 'dist', '.vite', '.idea', '.omg', '.pytest_cache', '.next', 'build', 'coverage'), current_depth: int = 0, max_depth: int = 5) -> list:
    """递归构建目录树 (带深度限制与异步卸载支持)"""
    if current_depth > max_depth:
        return []
        
    tree = []
    try:
        # 按类型排序：目录在前，文件在后；同类型按名称字母排序
        entries = sorted(os.scandir(dir_path), key=lambda e: (not e.is_dir(), e.name.lower()))
        for entry in entries:
            if entry.name in ignore_dirs:
                continue
                
            item = {
                "name": entry.name,
                "path": str(Path(entry.path).absolute())
            }
            
            if entry.is_dir():
                item["type"] = "directory"
                # Limit depth
                item["children"] = build_tree(Path(entry.path), ignore_dirs, current_depth + 1, max_depth)
            else:
                item["type"] = "file"
                
            tree.append(item)
    except PermissionError:
        pass # Skip unreadable directories
    except Exception as e:
        api_logger.warning(f"[WORKSPACE] Error reading {dir_path}: {e}")
        
    return tree

@router.get("/tree")
async def get_workspace_tree():
    """获取工作空间目录树"""
    workspace_dir = get_workspace_dir()
    api_logger.info(f"[WORKSPACE] Fetching tree for {workspace_dir}")
    
    try:
        tree = await asyncio.to_thread(build_tree, workspace_dir)
        return {
            "workspace_dir": str(workspace_dir.absolute()),
            "tree": tree
        }
    except Exception as e:
        api_logger.error(f"[WORKSPACE] Error building tree: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/file")
async def get_workspace_file(path: str):
    """读取工作空间内的文件内容"""
    workspace_dir = get_workspace_dir()
    try:
        file_path = Path(path).resolve()
        # 简单的安全校验，确保在 workspace 目录下
        if not file_path.is_relative_to(workspace_dir.resolve()):
            raise HTTPException(status_code=403, detail="Access denied: outside workspace")
            
        if not file_path.exists() or not file_path.is_file():
            raise HTTPException(status_code=404, detail="File not found")
            
        # 根据文件大小限制读取，避免超大文件撑爆内存（这里限制 5MB）
        if file_path.stat().st_size > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File too large to preview")
            
        def _read_file():
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()

        content = await asyncio.to_thread(_read_file)
            
        return {"content": content}
    except HTTPException:
        raise
    except Exception as e:
        api_logger.error(f"[WORKSPACE] Error reading file {path}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
