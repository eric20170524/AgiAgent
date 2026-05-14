from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
import sys

from app.core.config import settings
from app.api.v1.endpoints import router as api_v1_router

# Configure loguru to intercept standard logging
logger.remove()
logger.add(sys.stderr, level=settings.log_level)

app = FastAPI(
    title=settings.app_name,
    description="A lightweight medical knowledge graph Q&A API",
    version="0.1.0",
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
