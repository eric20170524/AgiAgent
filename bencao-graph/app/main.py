from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
import os
import sys
import logging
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
log_dir = os.path.expanduser("~/.nanobot/logs")
os.makedirs(log_dir, exist_ok=True)
log_file = os.path.join(log_dir, "bencao_graph.log")
logger.add(
    log_file, 
    level=settings.log_level, 
    format=log_format, 
    rotation="10 MB", 
    retention="7 days", 
    encoding="utf-8"
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize heavy components (models, db) during startup with a loading indicator
    try:
        from rich.console import Console
        console = Console()
        with console.status("[bold green]Initializing BenCao-Graph models and database... Please wait...[/bold green]", spinner="dots"):
            from app.pipeline.qa_pipeline import pipeline
            pipeline.initialize()
    except ImportError:
        # Fallback if rich is not available
        logger.info("Initializing BenCao-Graph models and database...")
        from app.pipeline.qa_pipeline import pipeline
        pipeline.initialize()
        logger.info("Initialization complete.")
        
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
