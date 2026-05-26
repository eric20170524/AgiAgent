from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from app.api.deps import get_voice_clone_task_repo, get_voice_repo, get_current_user
from app.repositories.base import VoiceCloneTaskRepository, VoiceRepository
from app.models import VoiceCloneTask, Voice, User
from app.services.voice_cloning import get_voice_cloning_service
import uuid
from datetime import datetime

router = APIRouter()

@router.post("", response_model=Dict[str, Any], summary="Upload voice clone task")
async def upload_clone_task(
    file: UploadFile = File(...),
    name: str = Form(...),
    gender: str = Form(...),
    language: str = Form(...),
    task_repo: VoiceCloneTaskRepository = Depends(get_voice_clone_task_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    task_id = f"task_{uuid.uuid4().hex[:8]}"
    
    new_task = VoiceCloneTask(
        id=task_id,
        user_id=current_user.id,
        name=name,
        status="pending",
        progress=0,
        created_at=datetime.utcnow()
    )
    
    await task_repo.create(new_task)
    
    # Start the cloning task using the service
    service = get_voice_cloning_service()
    file_content = await file.read()
    metadata = {"name": name, "gender": gender, "language": language}
    
    # In a real app, this might be backgrounded
    updated_task = await service.start_cloning_task(new_task, file_content, metadata)
    await task_repo.update(updated_task)
    
    return {
        "id": new_task.id,
        "status": new_task.status,
        "progress": new_task.progress,
        "name": new_task.name
    }

@router.get("/{task_id}", response_model=Dict[str, Any], summary="Get task status")
async def get_task_status(
    task_id: str,
    task_repo: VoiceCloneTaskRepository = Depends(get_voice_clone_task_repo),
    voice_repo: VoiceRepository = Depends(get_voice_repo)
) -> Any:
    task = await task_repo.get_by_id(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Check status using the service
    service = get_voice_cloning_service()
    updated_task = await service.check_task_status(task, voice_repo)
    await task_repo.update(updated_task)
        
    response = {
        "id": task.id,
        "status": task.status,
        "progress": task.progress,
        "name": task.name,
        "errorMessage": task.error_message
    }
    
    if task.generated_voice_id:
        voice = await voice_repo.get_by_id(task.generated_voice_id)
        if voice:
             response["generatedVoice"] = {
                "id": voice.id,
                "name": voice.name,
                "gender": "Female" if "Female" in voice.name or "Kore" in voice.name else "Male", # Mock infer
                "language": "zh", # Default
                "previewUrl": voice.sample_url or "",
                "tags": ["Cloned"]
            }
            
    return response
