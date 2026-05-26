from typing import Generator, Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User
from app.utils.security import SECRET_KEY, ALGORITHM
from app.repositories.base import (
    UserRepository, AppRepository, ChatRepository, AgentRepository, 
    AvatarRepository, VoiceRepository, VoiceCloneTaskRepository, 
    NanoMateDeviceRepository, AgentVisitorMemoryRepository,
    LLMProviderRepository, AgentPersonalityRepository
)
from app.repositories.sqlalchemy_repos import (
    SQLAlchemyUserRepository, SQLAlchemyAppRepository, SQLAlchemyChatRepository,
    SQLAlchemyAgentRepository, SQLAlchemyAvatarRepository, SQLAlchemyVoiceRepository,
    SQLAlchemyVoiceCloneTaskRepository, SQLAlchemyNanoMateDeviceRepository,
    SQLAlchemyAgentVisitorMemoryRepository, SQLAlchemyLLMProviderRepository,
    SQLAlchemyAgentPersonalityRepository
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api-agentMate/v1/auth/login")

def get_agent_personality_repo(db: Session = Depends(get_db)) -> AgentPersonalityRepository:
    return SQLAlchemyAgentPersonalityRepository(db)

def get_visitor_memory_repo(db: Session = Depends(get_db)) -> AgentVisitorMemoryRepository:
    return SQLAlchemyAgentVisitorMemoryRepository(db)

def get_user_repo(db: Session = Depends(get_db)) -> UserRepository:
    return SQLAlchemyUserRepository(db)

async def get_current_user(
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
    user_repo: UserRepository = Depends(get_user_repo)
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    
    user = await user_repo.get_by_id(user_id)
    if user is None:
        raise credentials_exception
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user

async def get_current_admin(
    current_user: User = Depends(get_current_user)
) -> User:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The user doesn't have enough privileges"
        )
    return current_user

def get_app_repo(db: Session = Depends(get_db)) -> AppRepository:
    return SQLAlchemyAppRepository(db)

def get_chat_repo(db: Session = Depends(get_db)) -> ChatRepository:
    return SQLAlchemyChatRepository(db)

def get_agent_repo(db: Session = Depends(get_db)) -> AgentRepository:
    return SQLAlchemyAgentRepository(db)

def get_avatar_repo(db: Session = Depends(get_db)) -> AvatarRepository:
    return SQLAlchemyAvatarRepository(db)

def get_voice_repo(db: Session = Depends(get_db)) -> VoiceRepository:
    return SQLAlchemyVoiceRepository(db)

def get_voice_clone_task_repo(db: Session = Depends(get_db)) -> VoiceCloneTaskRepository:
    return SQLAlchemyVoiceCloneTaskRepository(db)

def get_nanomate_repo(db: Session = Depends(get_db)) -> NanoMateDeviceRepository:
    return SQLAlchemyNanoMateDeviceRepository(db)

def get_llm_provider_repo(db: Session = Depends(get_db)) -> LLMProviderRepository:
    return SQLAlchemyLLMProviderRepository(db)
