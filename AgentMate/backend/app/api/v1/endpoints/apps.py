from typing import Any, List, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Body
from app.api.deps import get_app_repo
from app.repositories.base import AppRepository
from app.models import Application
import uuid
from datetime import datetime

router = APIRouter()

@router.get("", response_model=List[Dict[str, Any]], summary="List available applications")
async def list_apps(
    app_repo: AppRepository = Depends(get_app_repo)
) -> Any:
    """
    Retrieve all available applications (tools).
    """
    apps = await app_repo.get_all()
    # Convert SQLAlchemy models to dict for response
    return [
        {
            "id": app.id,
            "name": app.name,
            "description": app.description,
            "entry_url": app.entry_url,
            "is_active": app.is_active,
            "icon_url": app.icon_url
        }
        for app in apps
    ]

@router.post("", response_model=Dict[str, Any], summary="Create a new application/tool")
async def create_app(
    app_repo: AppRepository = Depends(get_app_repo),
    name: str = Body(..., embed=True),
    description: Optional[str] = Body(None, embed=True),
    entry_url: str = Body(..., embed=True),
    icon_url: Optional[str] = Body(None, embed=True),
    is_active: Optional[bool] = Body(True, embed=True)
) -> Any:
    app_id = name.lower().replace(" ", "-")
    new_app = Application(
        id=app_id,
        name=name,
        description=description,
        entry_url=entry_url,
        icon_url=icon_url,
        is_active=is_active,
        created_at=datetime.utcnow()
    )
    created = await app_repo.create(new_app)
    return {
        "id": created.id,
        "name": created.name,
        "message": "Application created successfully"
    }

@router.put("/{app_id}", response_model=Dict[str, Any], summary="Update application/tool")
async def update_app(
    app_id: str,
    app_repo: AppRepository = Depends(get_app_repo),
    name: Optional[str] = Body(None, embed=True),
    description: Optional[str] = Body(None, embed=True),
    entry_url: Optional[str] = Body(None, embed=True),
    icon_url: Optional[str] = Body(None, embed=True),
    is_active: Optional[bool] = Body(None, embed=True)
) -> Any:
    app = await app_repo.get_by_id(app_id)
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")
    
    if name is not None: app.name = name
    if description is not None: app.description = description
    if entry_url is not None: app.entry_url = entry_url
    if icon_url is not None: app.icon_url = icon_url
    if is_active is not None: app.is_active = is_active
    
    updated = await app_repo.update(app)
    return {
        "id": updated.id,
        "message": "Application updated successfully"
    }

@router.delete("/{app_id}", summary="Delete application/tool")
async def delete_app(
    app_id: str,
    app_repo: AppRepository = Depends(get_app_repo)
) -> Any:
    success = await app_repo.delete(app_id)
    if not success:
        raise HTTPException(status_code=404, detail="Application not found")
    return {"message": "Application deleted successfully"}
