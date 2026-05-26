from typing import Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Body, status
from app.api.deps import get_user_repo, get_current_user, get_current_admin
from app.repositories.base import UserRepository
from app.models import User
from app.utils.security import get_password_hash
from pydantic import BaseModel, EmailStr
import uuid

from datetime import datetime, timedelta

router = APIRouter()

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None

class PasswordChange(BaseModel):
    old_password: str
    new_password: str

class PasswordReset(BaseModel):
    new_password: str

def serialize_user(user: User) -> Any:
    return {
        "id": user.id,
        "email": user.email,
        "phone": user.phone,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at,
        "last_name_change_at": user.last_name_change_at
    }

@router.get("", response_model=List[Any], summary="List all users (Admin only)")
async def list_users(
    user_repo: UserRepository = Depends(get_user_repo),
    current_admin: User = Depends(get_current_admin)
) -> Any:
    users = await user_repo.get_all()
    return [serialize_user(u) for u in users]

@router.patch("/me", summary="Update own profile")
async def update_user_me(
    user_in: UserUpdate,
    user_repo: UserRepository = Depends(get_user_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    if user_in.full_name is not None and user_in.full_name != current_user.full_name:
        # Check uniqueness
        existing_user = await user_repo.get_by_full_name(user_in.full_name)
        if existing_user and existing_user.id != current_user.id:
            raise HTTPException(status_code=400, detail="Account name already taken")
        
        # Check once a month constraint
        if current_user.last_name_change_at:
            one_month_ago = datetime.utcnow() - timedelta(days=30)
            if current_user.last_name_change_at > one_month_ago:
                raise HTTPException(status_code=400, detail="Account name can only be changed once a month")
        
        current_user.full_name = user_in.full_name
        current_user.last_name_change_at = datetime.utcnow()
    
    if user_in.email is not None:
        current_user.email = user_in.email
    
    if user_in.phone is not None:
        current_user.phone = user_in.phone
        
    await user_repo.update(current_user)
    return serialize_user(current_user)

@router.post("/change-password", summary="Change own password")
async def change_password(
    password_in: PasswordChange,
    user_repo: UserRepository = Depends(get_user_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    from app.utils.security import verify_password
    if not verify_password(password_in.old_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Incorrect old password")
    
    current_user.password_hash = get_password_hash(password_in.new_password)
    await user_repo.update(current_user)
    return {"message": "Password updated successfully"}

@router.post("/{user_id}/reset-password", summary="Reset user password (Admin only)")
async def reset_password(
    user_id: str,
    password_in: PasswordReset,
    user_repo: UserRepository = Depends(get_user_repo),
    current_admin: User = Depends(get_current_admin)
) -> Any:
    user = await user_repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user.password_hash = get_password_hash(password_in.new_password)
    await user_repo.update(user)
    return {"message": f"Password for user {user.email or user.phone} reset successfully"}

@router.post("/{user_id}/activate", summary="Activate user account (Admin only)")
async def activate_user(
    user_id: str,
    user_repo: UserRepository = Depends(get_user_repo),
    current_admin: User = Depends(get_current_admin)
) -> Any:
    user = await user_repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user.is_active = True
    await user_repo.update(user)
    return {"message": "User activated"}

@router.post("/{user_id}/deactivate", summary="Deactivate user account (Admin only)")
async def deactivate_user(
    user_id: str,
    user_repo: UserRepository = Depends(get_user_repo),
    current_admin: User = Depends(get_current_admin)
) -> Any:
    user = await user_repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if user.id == current_admin.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate yourself")
    
    user.is_active = False
    await user_repo.update(user)
    return {"message": "User deactivated"}
