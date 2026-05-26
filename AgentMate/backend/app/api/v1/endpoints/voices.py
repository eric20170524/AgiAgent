from typing import Any, List, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Body
from fastapi.responses import Response
from app.api.deps import get_voice_repo, get_current_user
from app.repositories.base import VoiceRepository
from app.models import Voice, User
from app.services.tts import tts_service
import uuid
import base64
import os
from datetime import datetime

router = APIRouter()

# TTS Preview Cache Directory
CACHE_DIR = "cache/tts_previews"
os.makedirs(CACHE_DIR, exist_ok=True)

@router.get("", response_model=List[Dict[str, Any]], summary="List all voices")
async def list_voices(
    language: Optional[str] = None,
    gender: Optional[str] = None,
    style: Optional[str] = None,
    search: Optional[str] = None,
    voice_repo: VoiceRepository = Depends(get_voice_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    user_id = "all" if current_user.role == "admin" or current_user.id == "root_mate" else current_user.id
    voices = await voice_repo.get_all(
        user_id=user_id,
        language=language,
        gender=gender,
        style=style,
        search=search
    )
    return [
        {
            "id": v.id,
            "name": v.name,
            "previewUrl": v.sample_url or f"/api-agentMate/v1/voices/{v.id}/preview",
            "voice_id_external": v.voice_id_external,
            "is_cloned": v.is_cloned,
            "created_at": v.created_at,
            "gender": v.gender or ("Female" if "Female" in v.name or "Kore" in v.name else "Male"),
            "language": v.language or "zh",
            "style": v.style or "Formal",
            "tags": v.tags or (["Cloned"] if v.is_cloned else ["Default"])
        }
        for v in voices
    ]

@router.post("", response_model=Dict[str, Any], summary="Create a new voice")
async def create_voice(
    voice_repo: VoiceRepository = Depends(get_voice_repo),
    current_user: User = Depends(get_current_user),
    name: str = Body(..., embed=True),
    sample_url: Optional[str] = Body(None, embed=True),
    voice_id_external: Optional[str] = Body(None, embed=True),
    is_cloned: Optional[bool] = Body(False, embed=True),
    language: Optional[str] = Body("zh", embed=True),
    gender: Optional[str] = Body("Female", embed=True),
    style: Optional[str] = Body(None, embed=True),
    tags: Optional[List[str]] = Body(None, embed=True)
) -> Any:
    new_voice = Voice(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        name=name,
        sample_url=sample_url,
        voice_id_external=voice_id_external,
        is_cloned=is_cloned,
        language=language,
        gender=gender,
        style=style,
        tags=tags or [],
        created_at=datetime.utcnow()
    )
    created = await voice_repo.create(new_voice)
    return {
        "id": created.id,
        "name": created.name,
        "message": "Voice created successfully"
    }

@router.post("/clone", response_model=Dict[str, Any], summary="Clone a voice from audio sample")
async def clone_voice(
    voice_repo: VoiceRepository = Depends(get_voice_repo),
    current_user: User = Depends(get_current_user),
    name: str = Body(..., embed=True),
    audio_sample_url: str = Body(..., embed=True)
) -> Any:
    """
    Mock implementation of voice cloning.
    In a real system, this would call an external TTS/Voice Cloning API.
    """
    # Simulate processing time or external API call
    mock_external_id = f"cloned-{uuid.uuid4().hex[:8]}"
    
    new_voice = Voice(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        name=name,
        sample_url=audio_sample_url,
        voice_id_external=mock_external_id,
        is_cloned=True,
        created_at=datetime.utcnow()
    )
    created = await voice_repo.create(new_voice)
    
    return {
        "id": created.id,
        "name": created.name,
        "voice_id_external": created.voice_id_external,
        "message": "Voice cloned successfully (Mock)"
    }

@router.get("/{voice_id}/preview", summary="Preview voice audio")
async def preview_voice(
    voice_id: str,
    voice_repo: VoiceRepository = Depends(get_voice_repo)
) -> Any:
    voice = await voice_repo.get_by_id(voice_id)
    if not voice:
        raise HTTPException(status_code=404, detail="Voice not found")
        
    # Check cache first
    cache_path = os.path.join(CACHE_DIR, f"{voice_id}.mp3")
    if os.path.exists(cache_path):
        with open(cache_path, "rb") as f:
            return Response(content=f.read(), media_type="audio/mpeg")
            
    text = "Hello, this is a preview of my voice." if voice.language == "en" else "你好，这是我的声音示例。"
    
    try:
        audio_b64 = await tts_service.generate_speech(text, voice_name=voice.id)
        if not audio_b64:
             raise HTTPException(status_code=500, detail="Failed to generate audio preview")
             
        audio_bytes = base64.b64decode(audio_b64)
        
        # Save to cache
        with open(cache_path, "wb") as f:
            f.write(audio_bytes)
            
        return Response(content=audio_bytes, media_type="audio/mpeg")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{voice_id}", response_model=Dict[str, Any], summary="Get voice details")
async def get_voice(
    voice_id: str,
    voice_repo: VoiceRepository = Depends(get_voice_repo)
) -> Any:
    voice = await voice_repo.get_by_id(voice_id)
    if not voice:
        raise HTTPException(status_code=404, detail="Voice not found")
    
    return {
        "id": voice.id,
        "name": voice.name,
        "sample_url": voice.sample_url,
        "voice_id_external": voice.voice_id_external,
        "is_cloned": voice.is_cloned,
        "created_at": voice.created_at
    }
