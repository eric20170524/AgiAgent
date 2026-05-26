from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import logging
import os
import traceback
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Configure Global Logging
os.makedirs("logs", exist_ok=True)
os.makedirs("static/downloads", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("logs/agentmate.log"),
        logging.StreamHandler()
    ]
)

from app.api.v1.endpoints import auth, users, agent, apps, agents, avatars, voices, voice_clones, chats, nanomates, providers
from app.services.mqtt import mqtt_service
from app.database import engine, Base, SessionLocal
from app.repositories.sqlalchemy_repos import SQLAlchemyUserRepository, SQLAlchemyVoiceRepository
from app.models import User, Voice
from app.utils.security import get_password_hash

async def init_default_voices():
    db = SessionLocal()
    try:
        voice_repo = SQLAlchemyVoiceRepository(db)
        
        default_voices = [
            # Gemini Voices
            {"id": "Puck", "name": "Puck (Gemini)", "voice_id_external": "Puck", "language": "en", "gender": "Male", "tags": ["Gemini", "Built-in"]},
            {"id": "Charon", "name": "Charon (Gemini)", "voice_id_external": "Charon", "language": "en", "gender": "Male", "tags": ["Gemini", "Built-in"]},
            {"id": "Kore", "name": "Kore (Gemini)", "voice_id_external": "Kore", "language": "en", "gender": "Female", "tags": ["Gemini", "Built-in"]},
            {"id": "Fenrir", "name": "Fenrir (Gemini)", "voice_id_external": "Fenrir", "language": "en", "gender": "Male", "tags": ["Gemini", "Built-in"]},
            {"id": "Zephyr", "name": "Zephyr (Gemini)", "voice_id_external": "Zephyr", "language": "en", "gender": "Female", "tags": ["Gemini", "Built-in"]},
            
            # Edge-TTS Voices
            {"id": "edge-zh-CN-XiaoxiaoNeural", "name": "晓晓 (Edge, 中文)", "voice_id_external": "zh-CN-XiaoxiaoNeural", "language": "zh", "gender": "Female", "tags": ["Edge", "Online"]},
            {"id": "edge-zh-CN-YunxiNeural", "name": "云希 (Edge, 中文)", "voice_id_external": "zh-CN-YunxiNeural", "language": "zh", "gender": "Male", "tags": ["Edge", "Online"]},
            {"id": "edge-zh-CN-XiaoyiNeural", "name": "晓伊 (Edge, 中文-女)", "voice_id_external": "zh-CN-XiaoyiNeural", "language": "zh", "gender": "Female", "tags": ["Edge", "Online"]},
            {"id": "edge-zh-CN-YunjianNeural", "name": "云健 (Edge, 中文-男)", "voice_id_external": "zh-CN-YunjianNeural", "language": "zh", "gender": "Male", "tags": ["Edge", "Online"]},
            {"id": "edge-zh-TW-HsiaoChenNeural", "name": "晓臻 (Edge, 台湾-女)", "voice_id_external": "zh-TW-HsiaoChenNeural", "language": "zh", "gender": "Female", "tags": ["Edge", "Online"]},
            {"id": "edge-zh-TW-YunJheNeural", "name": "云哲 (Edge, 台湾-男)", "voice_id_external": "zh-TW-YunJheNeural", "language": "zh", "gender": "Male", "tags": ["Edge", "Online"]},
            {"id": "edge-zh-HK-HiuMaanNeural", "name": "晓曼 (Edge, 香港-女)", "voice_id_external": "zh-HK-HiuMaanNeural", "language": "zh", "gender": "Female", "tags": ["Edge", "Online"]},
            {"id": "edge-zh-HK-WanLungNeural", "name": "云龙 (Edge, 香港-男)", "voice_id_external": "zh-HK-WanLungNeural", "language": "zh", "gender": "Male", "tags": ["Edge", "Online"]},
            {"id": "edge-en-US-JennyNeural", "name": "Jenny (Edge, EN)", "voice_id_external": "en-US-JennyNeural", "language": "en", "gender": "Female", "tags": ["Edge", "Online"]},
            {"id": "edge-en-US-GuyNeural", "name": "Guy (Edge, EN)", "voice_id_external": "en-US-GuyNeural", "language": "en", "gender": "Male", "tags": ["Edge", "Online"]},
            
            # gTTS Voices
            {"id": "gtts-en", "name": "Google English (gTTS)", "voice_id_external": "en", "language": "en", "gender": "Female", "tags": ["Google", "Online"]},
            {"id": "gtts-zh-cn", "name": "谷歌中文 (gTTS)", "voice_id_external": "zh-cn", "language": "zh", "gender": "Female", "tags": ["Google", "Online"]},
            {"id": "gtts-zh-tw", "name": "谷歌台湾 (gTTS)", "voice_id_external": "zh-TW", "language": "zh", "gender": "Female", "tags": ["Google", "Online"]},
            {"id": "gtts-yue", "name": "谷歌粤语 (gTTS)", "voice_id_external": "yue", "language": "zh", "gender": "Female", "tags": ["Google", "Online"]},
        ]
        
        for v_data in default_voices:
            existing = await voice_repo.get_by_id(v_data["id"])
            if not existing:
                new_voice = Voice(
                    id=v_data["id"],
                    user_id=None,
                    name=v_data["name"],
                    voice_id_external=v_data["voice_id_external"],
                    is_cloned=False,
                    language=v_data["language"],
                    gender=v_data["gender"],
                    tags=v_data["tags"]
                )
                await voice_repo.create(new_voice)
                logging.info(f"Initialized default voice: {v_data['name']}")
    except Exception as e:
        logging.error(f"Error initializing default voices: {e}")
    finally:
        db.close()

async def init_admin():
    db = SessionLocal()
    try:
        user_repo = SQLAlchemyUserRepository(db)
        admin = await user_repo.get_by_email("root@agentmate.ai")
        if not admin:
            # Create root_mate super admin
            admin_initial_password = os.getenv("ADMIN_INITIAL_PASSWORD", "root_password")
            print('admin pwd: ',admin_initial_password)
            root_user = User(
                id="root_mate",
                email="root@agentmate.ai",
                password_hash=get_password_hash(admin_initial_password), # User should change this
                full_name="Root Mate Admin",
                role="admin",
                is_active=True
            )
            await user_repo.create(root_user)
            logging.info("Super admin root_mate initialized.")
    except Exception as e:
        logging.error(f"Error initializing admin: {e}")
    finally:
        db.close()

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_admin()
    await init_default_voices()
    mqtt_service.connect()
    yield

app = FastAPI(
    title="Agent OS Python Backend",
    description="Standalone Python Kernel for Agent OS",
    version="1.0.0",
    lifespan=lifespan
)

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logging.error(f"Global exception handler caught an unhandled exception: {exc}")
    logging.error(traceback.format_exc())
    return JSONResponse(
        status_code=500,
        content={"message": "Internal Server Error", "detail": str(exc)},
    )

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(auth.router, prefix="/api-agentMate/v1/auth", tags=["auth"])
app.include_router(users.router, prefix="/api-agentMate/v1/users", tags=["users"])
app.include_router(agent.router, prefix="/api-agentMate/v1/agent", tags=["agent"])
app.include_router(chats.router, prefix="/api-agentMate/v1/chats", tags=["chats"])
app.include_router(apps.router, prefix="/api-agentMate/v1/apps", tags=["apps"])
app.include_router(agents.router, prefix="/api-agentMate/v1/agents", tags=["agents"])
app.include_router(avatars.router, prefix="/api-agentMate/v1/avatars", tags=["avatars"])
app.include_router(voices.router, prefix="/api-agentMate/v1/voices", tags=["voices"])
app.include_router(voice_clones.router, prefix="/api-agentMate/v1/voice-clones", tags=["voice-clones"])
app.include_router(nanomates.router, prefix="/api-agentMate/v1/nanomates", tags=["nanomates"])
app.include_router(providers.router, prefix="/api-agentMate/v1/providers", tags=["providers"])

# Mount static directory for downloads
app.mount("/api-agentMate/v1/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def health_check():
    return {"status": "ok", "message": "Agent OS Backend Running"}

@app.get("/api-agentMate/v1/health")
def api_health_check():
    return {"status": "ok", "message": "Agent OS API v1 Running"}

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=18001, reload=True)