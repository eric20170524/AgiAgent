from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
import os
import sys
import logging
from pathlib import Path
from contextlib import asynccontextmanager

from app.core.config import initialize_persistent_data, settings

initialize_persistent_data()

from app.api.v1.endpoints import router as api_v1_router

# Filter out /health endpoint requests from uvicorn access logs
class EndpointFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return record.getMessage().find("GET /health") == -1

logging.getLogger("uvicorn.access").addFilter(EndpointFilter())

# Configure loguru to intercept standard logging
logger.remove()
log_format = "{time:YYYY-MM-DD HH:mm:ss} - {name} - {level} - {message}"
logger.add(sys.stderr, level=settings.log_level, format=log_format)

# Add file logger for NanoMate ecosystem
log_candidates = [
    Path(os.path.expanduser("~/.nanobot/logs")) / "bencao_graph.log",
    Path(__file__).resolve().parents[2] / "logs" / "bencao_graph.log",
]
for log_file in log_candidates:
    try:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        logger.add(
            str(log_file),
            level=settings.log_level,
            format=log_format,
            rotation="10 MB",
            retention="7 days",
            encoding="utf-8",
        )
        logger.info(f"[Diagnostic] BenCao-Graph file logger attached at: {log_file}")
        break
    except Exception as e:
        logger.warning(f"[Diagnostic] Could not attach file logger at {log_file}: {e}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize heavy components (models, db) during startup with a loading indicator
    logger.info("[Diagnostic] Lifespan startup initiated.")
    try:
        logger.info("[Diagnostic] Attempting to import rich console.")
        from rich.console import Console
        console = Console()
        logger.info("[Diagnostic] Rich console successfully loaded. Initializing QA pipeline and models...")
        with console.status("[bold green]Initializing BenCao-Graph models and database... Please wait...[/bold green]", spinner="dots"):
            from app.pipeline.qa_pipeline import pipeline
            logger.info("[Diagnostic] QA pipeline successfully imported.")
            pipeline.initialize()
            logger.info("[Diagnostic] QA pipeline successfully initialized.")
    except ImportError:
        # Fallback if rich is not available
        logger.info("[Diagnostic] rich not available. Falling back to simple stdout initialization.")
        logger.info("[Diagnostic] Initializing BenCao-Graph models and database...")
        try:
            from app.pipeline.qa_pipeline import pipeline
            logger.info("[Diagnostic] QA pipeline successfully imported.")
            pipeline.initialize()
            logger.info("[Diagnostic] QA pipeline successfully initialized.")
        except Exception as inner_e:
            logger.exception("[Diagnostic] CRITICAL: Failed during QA pipeline initialization (ImportError fallback path)!")
            raise inner_e
    except Exception as e:
        logger.exception("[Diagnostic] CRITICAL: Failed during QA pipeline initialization (main try path)!")
        raise e
        
    logger.info("[Diagnostic] Lifespan startup successfully finished.")
    yield
    
    # Cleanup on shutdown
    try:
        from app.pipeline.qa_pipeline import pipeline
        if pipeline._is_initialized and pipeline.retriever:
            pipeline.retriever.close()
    except Exception as e:
        logger.error(f"Error during shutdown cleanup: {e}")

app = FastAPI(
    title=settings.app_name,
    description="A lightweight medical knowledge graph Q&A API",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_v1_router, prefix="/api/v1")

@app.get("/health", tags=["System"])
async def health_check():
    """
    Health check endpoint indicating service status.
    """
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "kuzu": "connected", # If the app starts, Kuzu is connected via retriever singleton
        "embedding_lazy_load": settings.embedding_lazy_load
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=settings.app_host, port=settings.app_port, reload=True)
