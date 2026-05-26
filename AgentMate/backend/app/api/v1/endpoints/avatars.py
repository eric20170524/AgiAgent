from typing import Any, List, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Body
from app.api.deps import get_avatar_repo, get_current_user
from app.repositories.base import AvatarRepository
from app.models import Avatar, User
import uuid
from datetime import datetime

router = APIRouter()

def serialize_avatar(a: Avatar) -> Dict[str, Any]:
    return {
        "id": a.id,
        "name": a.name,
        "imageUrl": a.image_url,
        "videoUrl": a.video_url,
        "modelUrl": getattr(a, "model_url", None),
        "type": a.type,
        "tags": a.tags or [], 
        "style": a.style or "Casual",
        "gender": a.gender,
        "created_at": a.created_at,
        "updated_at": a.updated_at
    }

@router.get("", response_model=List[Dict[str, Any]], summary="List all avatars")
async def list_avatars(
    type: Optional[str] = None,
    style: Optional[str] = None,
    gender: Optional[str] = None,
    search: Optional[str] = None,
    avatar_repo: AvatarRepository = Depends(get_avatar_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    user_id = "all" if current_user.role == "admin" or current_user.id == "root_mate" else current_user.id
    avatars = await avatar_repo.get_all(
        user_id=user_id,
        type=type,
        style=style,
        gender=gender,
        search=search
    )
    return [serialize_avatar(a) for a in avatars]

@router.post("", response_model=Dict[str, Any], summary="Create a new avatar")
async def create_avatar(
    avatar_repo: AvatarRepository = Depends(get_avatar_repo),
    current_user: User = Depends(get_current_user),
    name: str = Body(..., embed=True),
    imageUrl: str = Body(..., embed=True),
    videoUrl: Optional[str] = Body(None, embed=True),
    modelUrl: Optional[str] = Body(None, embed=True),
    type: Optional[str] = Body("photo", embed=True),
    style: Optional[str] = Body(None, embed=True),
    gender: Optional[str] = Body(None, embed=True),
    tags: Optional[List[str]] = Body(None, embed=True)
) -> Any:
    new_avatar = Avatar(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        name=name,
        image_url=imageUrl,
        video_url=videoUrl,
        model_url=modelUrl,
        type=type,
        style=style,
        gender=gender,
        tags=tags or [],
        created_at=datetime.utcnow()
    )
    created = await avatar_repo.create(new_avatar)
    return serialize_avatar(created)

@router.put("/{avatar_id}", response_model=Dict[str, Any], summary="Update an avatar")
async def update_avatar(
    avatar_id: str,
    avatar_repo: AvatarRepository = Depends(get_avatar_repo),
    name: Optional[str] = Body(None, embed=True),
    imageUrl: Optional[str] = Body(None, embed=True),
    videoUrl: Optional[str] = Body(None, embed=True),
    modelUrl: Optional[str] = Body(None, embed=True),
    type: Optional[str] = Body(None, embed=True),
    style: Optional[str] = Body(None, embed=True),
    gender: Optional[str] = Body(None, embed=True),
    tags: Optional[List[str]] = Body(None, embed=True)
) -> Any:
    avatar = await avatar_repo.get_by_id(avatar_id)
    if not avatar:
        raise HTTPException(status_code=404, detail="Avatar not found")
    
    if name is not None: avatar.name = name
    if imageUrl is not None: avatar.image_url = imageUrl
    if videoUrl is not None: avatar.video_url = videoUrl
    if modelUrl is not None: avatar.model_url = modelUrl
    if type is not None: avatar.type = type
    if style is not None: avatar.style = style
    if gender is not None: avatar.gender = gender
    if tags is not None: avatar.tags = tags

    updated = await avatar_repo.update(avatar)
    return serialize_avatar(updated)

@router.delete("/{avatar_id}", response_model=Dict[str, Any], summary="Delete an avatar")
async def delete_avatar(
    avatar_id: str,
    avatar_repo: AvatarRepository = Depends(get_avatar_repo)
) -> Any:
    success = await avatar_repo.delete(avatar_id)
    if not success:
        raise HTTPException(status_code=404, detail="Avatar not found")
    
    return {"message": "Avatar deleted successfully"}
