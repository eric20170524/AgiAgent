"""
NanoMate Backend API Server

FastAPI server for NanoMate CLI operations and Web UI hosting
"""

import sys
import os
import warnings
from pathlib import Path

# Suppress Google Auth warning about ADC quota projects
warnings.filterwarnings(
    "ignore", 
    message="Your application has authenticated using end user credentials from Google Cloud SDK without a quota project", 
    category=UserWarning, 
    module="google.auth._default"
)

# Ensure project root is in sys.path
root_dir = Path(__file__).parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))
core_dir = root_dir / "nanobot_core"
if str(core_dir) not in sys.path:
    sys.path.insert(0, str(core_dir))

import io
import time

# Intercept 'nanobot' command line argument to run the CLI directly
if len(sys.argv) > 1 and sys.argv[1] == "nanobot":
    # 移除 'nanobot' 参数，使得底层的 CLI 工具（如 Typer）能正确解析参数
    sys.argv.pop(1)
    
    # 动态添加路径以确保 CLI 能找到模块
    project_root = Path(__file__).resolve().parent.parent
    for p in [project_root, project_root / "nanobot_core"]:
        if p.exists() and str(p) not in sys.path:
            sys.path.insert(0, str(p))
        
    from nanobot.cli.commands import app
    app()
    sys.exit(0)

if isinstance(sys.stdout, io.TextIOWrapper):
    sys.stdout.reconfigure(encoding='utf-8')
if isinstance(sys.stderr, io.TextIOWrapper):
    sys.stderr.reconfigure(encoding='utf-8')

os.environ['NANOBOT_QUIET'] = '1'

# 核心路径配置
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
# 兼容开发环境下的 nanobot_core 目录
dev_core_path = project_root / "nanobot_core"
if dev_core_path.exists() and str(dev_core_path) not in sys.path:
    sys.path.insert(0, str(dev_core_path))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
from app.api.v1.endpoints import nanobot, llm_proxy, engineering, tribunal, license as license_endpoint
from app.utils.logger import get_logger, api_logger

# 创建根日志记录器，合并写入 nanobot.log
root_logger = get_logger("nanomate", "nanobot.log")
root_logger.info(f"Project root: {project_root}")

# Clean up deprecated memoryWindow from config
try:
    from nanobot.config.loader import get_config_path
    import json
    config_path = get_config_path()
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            raw_config = json.load(f)
        modified = False
        if "agents" in raw_config and isinstance(raw_config["agents"], dict):
            if "defaults" in raw_config["agents"] and isinstance(raw_config["agents"]["defaults"], dict):
                if "memoryWindow" in raw_config["agents"]["defaults"]:
                    del raw_config["agents"]["defaults"]["memoryWindow"]
                    modified = True
        if modified:
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(raw_config, f, indent=2, ensure_ascii=False)
            root_logger.info("Cleaned up deprecated 'memoryWindow' from config.json")
except Exception as e:
    root_logger.warning(f"Failed to check/cleanup deprecated memoryWindow: {e}")

app = FastAPI(
    title="NanoMate API",
    description="REST API for NanoMate CLI operations",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url="/api/redoc"
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# 请求日志中间件
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """记录所有 HTTP 请求"""
    start_time = time.time()

    # 记录请求
    root_logger.info(f"[HTTP] {request.method} {request.url.path}")

    try:
        response = await call_next(request)
        duration_ms = (time.time() - start_time) * 1000

        # 记录响应
        root_logger.info(
            f"[HTTP] {request.method} {request.url.path} - {response.status_code} ({duration_ms:.2f}ms)"
        )
        return response
    except Exception as e:
        duration_ms = (time.time() - start_time) * 1000
        root_logger.error(
            f"[HTTP] {request.method} {request.url.path} - ERROR ({duration_ms:.2f}ms): {str(e)}"
        )
        raise


# 授权校验中间件
@app.middleware("http")
async def check_license_middleware(request: Request, call_next):
    path = request.url.path
    # Protect any API route, EXCEPT /api/v1/license/*, /api/health, /api/docs, /api/openapi.json, and /api/redoc
    if path.startswith("/api"):
        excluded_prefixes = [
            "/api/v1/license",
            "/api/health",
            "/api/docs",
            "/api/openapi.json",
            "/api/redoc"
        ]
        is_excluded = any(path.startswith(prefix) for prefix in excluded_prefixes)
        if not is_excluded:
            from app.services.license_service import check_local_license
            if not check_local_license():
                return JSONResponse(
                    status_code=403,
                    content={
                        "detail": "License not activated. Please activate NanoMate first.",
                        "code": "LICENSE_NOT_ACTIVATED"
                    }
                )
    return await call_next(request)


# 全局异常处理
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """全局异常处理"""
    root_logger.error(f"[EXCEPTION] {request.url.path}: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error": str(exc)}
    )

@app.on_event("startup")
async def startup_event():
    """应用启动时执行的钩子"""
    try:
        from nanomate_ext.tribunal.integration import register_tribunal_extension
        register_tribunal_extension()
        root_logger.info("Tribunal extension registered.")
    except Exception as e:
        root_logger.warning(f"Failed to register Tribunal extension: {e}")

    try:
        from app.services.nanobot import get_cli
        service = get_cli()
        status = service.gateway_status()
        if not status.get("running"):
            root_logger.info("Auto-starting gateway on application startup...")
            result = await service.gateway_start()
            if result.success:
                root_logger.info("Gateway auto-started successfully.")
            else:
                root_logger.error(f"Failed to auto-start gateway: {result.error}")
        else:
            root_logger.info(f"Gateway is already running (PID: {status.get('pid')}).")
    except Exception as e:
        root_logger.error(f"Error during auto-starting gateway: {e}", exc_info=True)



@app.on_event("shutdown")
async def shutdown_event():
    """应用关闭时执行的钩子"""
    try:
        from app.services.tribunal_service import get_tribunal_service
        await get_tribunal_service().shutdown()
    except Exception as e:
        root_logger.warning(f"Error shutting down Tribunal service: {e}")

    try:
        from app.services.nanobot import get_cli
        service = get_cli()
        root_logger.info("Stopping nanobot daemon processes...")
        await service.gateway_stop()
        await service.agent_stop()
        root_logger.info("Successfully stopped nanobot daemon processes.")

    except Exception as e:
        root_logger.error(f"Error during shutdown: {e}", exc_info=True)


# Include Routers (All API routes must start with /api)
app.include_router(license_endpoint.router, prefix="/api/v1/license", tags=["license"])
app.include_router(nanobot.router, prefix="/api/v1/nanobot", tags=["nanomate"])
app.include_router(llm_proxy.router, prefix="/api/v1/llm/v1", tags=["llm-proxy"])
app.include_router(engineering.router, prefix="/api/v1/nanomate/engineering", tags=["engineering"])
app.include_router(tribunal.router, prefix="/api/v1/tribunal", tags=["tribunal"])


@app.get("/api/health")
def health():
    return {"status": "healthy"}


# ============== Static Files Hosting (Frontend) ==============
# 前端构建产物目录 (在 build_release 模式下，结构是固定的)
static_dir = project_root / "web" / "dist"

if static_dir.exists() and static_dir.is_dir():
    # 挂载静态文件资源 (JS, CSS, assets)
    # 注意：如果放在最后，可能需要单独捕获其他路由，所以通常我们用 SPA 回退
    app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")

    # 尝试挂载可能存在的其他公共目录/文件
    for item in static_dir.iterdir():
        if item.is_dir() and item.name != "assets":
            app.mount(f"/{item.name}", StaticFiles(directory=item), name=item.name)

    # 捕获所有其他未匹配 /api 的路由，返回 index.html 支持 SPA 前端路由
    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        # 排除明确请求 /api/ 的路径
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})

        # 如果请求了某个特定文件（如 favicon.ico）
        file_path = static_dir / full_path
        if file_path.is_file():
            return FileResponse(file_path)

        # 默认返回 index.html
        response = FileResponse(static_dir / "index.html")
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response
else:
    root_logger.warning(f"Frontend static directory not found: {static_dir}. Web UI will not be served.")

    @app.get("/")
    def root():
        return {"status": "ok", "message": "NanoMate API Running (Web UI not found)"}


if __name__ == "__main__":
    import asyncio
    import multiprocessing

    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        
    root_logger.info("Starting NanoMate API Server...")
    
    # 这里的 reload 逻辑仅供本地 python main.py 调试使用
    # 在生产环境下（脚本启动），该配置会被 uvicorn 命令行参数覆盖
    uvicorn.run("main:app", host="0.0.0.0", port=18000, reload=not os.environ.get("PRODUCTION"), loop="none")
