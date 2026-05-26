from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Body, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from app.api.deps import get_user_repo
from app.repositories.base import UserRepository
from app.models import User
from app.utils.security import create_access_token, verify_password, get_password_hash
from pydantic import BaseModel, EmailStr
import uuid
from datetime import datetime

router = APIRouter()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api-agentMate/v1/auth/login")

class UserRegister(BaseModel):
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    password: str
    full_name: Optional[str] = None

class UserLogin(BaseModel):
    username: str  # Can be email or phone
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

@router.post("/register", response_model=Any)
async def register(
    user_in: UserRegister,
    user_repo: UserRepository = Depends(get_user_repo)
) -> Any:
    if not user_in.email and not user_in.phone:
        raise HTTPException(status_code=400, detail="Email or phone is required")
    
    if user_in.email:
        existing_user = await user_repo.get_by_email(user_in.email)
        if existing_user:
            raise HTTPException(status_code=400, detail="Email already registered")
    
    if user_in.phone:
        existing_user = await user_repo.get_by_phone(user_in.phone)
        if existing_user:
            raise HTTPException(status_code=400, detail="Phone already registered")

    if user_in.full_name:
        existing_user = await user_repo.get_by_full_name(user_in.full_name)
        if existing_user:
            raise HTTPException(status_code=400, detail="Account name already taken")

    new_user = User(
        id=str(uuid.uuid4()),
        email=user_in.email,
        phone=user_in.phone,
        password_hash=get_password_hash(user_in.password),
        full_name=user_in.full_name,
        role="user",
        is_active=True,
        created_at=datetime.utcnow()
    )
    created_user = await user_repo.create(new_user)
    
    access_token = create_access_token(subject=created_user.id)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": created_user.id,
            "email": created_user.email,
            "full_name": created_user.full_name,
            "role": created_user.role
        }
    }

@router.post("/login", response_model=Token)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    user_repo: UserRepository = Depends(get_user_repo)
) -> Any:
    # Try email first
    user = await user_repo.get_by_email(form_data.username)
    if not user:
        # Try phone
        user = await user_repo.get_by_phone(form_data.username)
    
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email/phone or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    
    access_token = create_access_token(subject=user.id)
    return {"access_token": access_token, "token_type": "bearer"}

@router.get("/me", response_model=Any)
async def read_users_me(
    user_repo: UserRepository = Depends(get_user_repo),
    # This will be replaced by actual auth dependency in Task 19.3
    token: str = Depends(oauth2_scheme) 
) -> Any:
    # Temporary implementation for testing
    from jose import jwt
    from app.utils.security import SECRET_KEY, ALGORITHM
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")
        
    user = await user_repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "id": user.id,
        "email": user.email,
        "phone": user.phone,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active
    }
