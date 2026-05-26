from typing import List, Optional, Any
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_
from app.repositories.base import (
    UserRepository, AppRepository, ChatRepository, AgentRepository, 
    AvatarRepository, VoiceRepository, VoiceCloneTaskRepository, 
    NanoMateDeviceRepository, AgentVisitorMemoryRepository,
    LLMProviderRepository, AgentPersonalityRepository
)
from app.models import (
    User, Application, ChatSession, ChatMessage, Agent, 
    Avatar, Voice, VoiceCloneTask, NanoMateDevice, AgentVisitorMemory,
    LLMProvider, AgentPersonality
)

class SQLAlchemyAgentPersonalityRepository(AgentPersonalityRepository):
    def __init__(self, db: Session):
        self.db = db

    async def get_by_agent(self, agent_id: str) -> List[AgentPersonality]:
        return self.db.query(AgentPersonality).filter(
            AgentPersonality.agent_id == agent_id
        ).order_by(AgentPersonality.weight.desc()).all()

    async def add(self, personality: AgentPersonality) -> AgentPersonality:
        self.db.add(personality)
        self.db.commit()
        self.db.refresh(personality)
        return personality

class SQLAlchemyAgentVisitorMemoryRepository(AgentVisitorMemoryRepository):
    def __init__(self, db: Session):
        self.db = db

    async def get_memories(self, agent_id: str, visitor_id: str) -> List[AgentVisitorMemory]:
        return self.db.query(AgentVisitorMemory).filter(
            AgentVisitorMemory.agent_id == agent_id,
            AgentVisitorMemory.visitor_id == visitor_id
        ).all()

    async def add_memory(self, memory: AgentVisitorMemory) -> AgentVisitorMemory:
        self.db.add(memory)
        self.db.commit()
        self.db.refresh(memory)
        return memory

class SQLAlchemyUserRepository(UserRepository):
    def __init__(self, db: Session):
        self.db = db

    async def get_by_id(self, user_id: str) -> Optional[User]:
        return self.db.query(User).filter(User.id == user_id).first()

    async def get_by_email(self, email: str) -> Optional[User]:
        return self.db.query(User).filter(User.email == email).first()

    async def get_by_phone(self, phone: str) -> Optional[User]:
        return self.db.query(User).filter(User.phone == phone).first()

    async def get_by_full_name(self, full_name: str) -> Optional[User]:
        return self.db.query(User).filter(User.full_name == full_name).first()

    async def get_all(self) -> List[User]:
        return self.db.query(User).all()

    async def create(self, user: User) -> User:
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    async def update(self, user: User) -> User:
        self.db.commit()
        self.db.refresh(user)
        return user

class SQLAlchemyAppRepository(AppRepository):
    def __init__(self, db: Session):
        self.db = db

    async def get_all(self) -> List[Application]:
        return self.db.query(Application).all()

    async def get_by_id(self, app_id: str) -> Optional[Application]:
        return self.db.query(Application).filter(Application.id == app_id).first()

    async def create(self, app: Application) -> Application:
        self.db.add(app)
        self.db.commit()
        self.db.refresh(app)
        return app

    async def update(self, app: Application) -> Application:
        self.db.commit()
        self.db.refresh(app)
        return app

    async def delete(self, app_id: str) -> bool:
        app = await self.get_by_id(app_id)
        if app:
            self.db.delete(app)
            self.db.commit()
            return True
        return False

class SQLAlchemyChatRepository(ChatRepository):
    def __init__(self, db: Session):
        self.db = db

    async def create_session(self, session: ChatSession) -> ChatSession:
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session

    async def get_session(self, session_id: str) -> Optional[ChatSession]:
        return self.db.query(ChatSession).filter(ChatSession.id == session_id).first()

    async def update_session(self, session: ChatSession) -> ChatSession:
        self.db.commit()
        self.db.refresh(session)
        return session

    async def get_user_sessions(self, user_id: str, limit: int = 50, offset: int = 0) -> List[ChatSession]:
        if user_id == "all":
            return self.db.query(ChatSession).order_by(ChatSession.updated_at.desc()).offset(offset).limit(limit).all()
        # visitor is treated as a normal user ID when filtering for a specific user's chat sessions
        return self.db.query(ChatSession).filter(ChatSession.user_id == user_id).order_by(ChatSession.updated_at.desc()).offset(offset).limit(limit).all()

    async def get_recent_interacted_agents(self, user_id: str) -> List[Any]:
        # Fetch the latest session for each agent_id the user has interacted with
        from sqlalchemy import func
        
        # Subquery to get the max updated_at for each agent_id
        subq = self.db.query(
            ChatSession.agent_id,
            func.max(ChatSession.updated_at).label('max_updated_at')
        ).filter(ChatSession.user_id == user_id, ChatSession.agent_id.isnot(None)).group_by(ChatSession.agent_id).subquery()
        
        # Join back to ChatSession to get the actual session details
        recent_sessions = self.db.query(ChatSession).join(
            subq, 
            (ChatSession.agent_id == subq.c.agent_id) & (ChatSession.updated_at == subq.c.max_updated_at)
        ).order_by(ChatSession.updated_at.desc()).all()
        
        results = []
        for session in recent_sessions:
            last_msg = self.db.query(ChatMessage).filter(ChatMessage.session_id == session.id).order_by(ChatMessage.created_at.desc()).first()
            agent = self.db.query(Agent).filter(Agent.id == session.agent_id).first()
            if agent:
                results.append({
                    "agent": agent,
                    "is_owner": agent.user_id == user_id,
                    "last_message": last_msg.content if last_msg else None,
                    "updated_at": session.updated_at
                })
        return results

    async def add_message(self, message: ChatMessage) -> ChatMessage:
        self.db.add(message)
        self.db.commit()
        self.db.refresh(message)
        return message

    async def get_messages(self, session_id: str, limit: int = 50, offset: int = 0) -> List[ChatMessage]:
        messages = self.db.query(ChatMessage).filter(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at.desc()).offset(offset).limit(limit).all()
        return messages[::-1]

    async def get_agent_sessions(self, agent_ids: List[str], status: Optional[str] = None) -> List[ChatSession]:
        query = self.db.query(ChatSession).filter(ChatSession.agent_id.in_(agent_ids))
        if status and status != "all":
            query = query.filter(ChatSession.status == status)
        return query.order_by(ChatSession.updated_at.desc()).all()

class SQLAlchemyAgentRepository(AgentRepository):
    def __init__(self, db: Session):
        self.db = db

    async def get_all(self, user_id: str) -> List[Agent]:
        if user_id == "all" or user_id == "root_mate":
            return self.db.query(Agent).options(joinedload(Agent.linked_nanomates), joinedload(Agent.user)).all()
        return self.db.query(Agent).filter(Agent.user_id == user_id).options(joinedload(Agent.linked_nanomates), joinedload(Agent.user)).all()

    async def get_by_id(self, agent_id: str) -> Optional[Agent]:
        return self.db.query(Agent).filter(Agent.id == agent_id).options(joinedload(Agent.linked_nanomates), joinedload(Agent.user)).first()

    async def get_discoverable_agents(self, limit: int = 6) -> List[Agent]:
        from sqlalchemy.sql.expression import func
        return self.db.query(Agent).filter(
            Agent.is_public == True, 
            Agent.is_active == True
        ).options(
            joinedload(Agent.linked_nanomates), 
            joinedload(Agent.user)
        ).order_by(func.random()).limit(limit).all()

    async def create(self, agent: Agent) -> Agent:
        self.db.add(agent)
        self.db.commit()
        self.db.refresh(agent)
        return agent

    async def update(self, agent: Agent) -> Agent:
        self.db.commit()
        self.db.refresh(agent)
        return agent

    async def delete(self, agent_id: str) -> bool:
        agent = await self.get_by_id(agent_id)
        if agent:
            self.db.delete(agent)
            self.db.commit()
            return True
        return False

    async def star_agent(self, user_id: str, agent_id: str) -> bool:
        user = self.db.query(User).filter(User.id == user_id).first()
        agent = await self.get_by_id(agent_id)
        if user and agent:
            if agent not in user.starred_agents:
                user.starred_agents.append(agent)
                self.db.commit()
            return True
        return False

    async def unstar_agent(self, user_id: str, agent_id: str) -> bool:
        user = self.db.query(User).filter(User.id == user_id).first()
        agent = await self.get_by_id(agent_id)
        if user and agent:
            if agent in user.starred_agents:
                user.starred_agents.remove(agent)
                self.db.commit()
            return True
        return False

    async def get_starred_agents(self, user_id: str) -> List[Agent]:
        user = self.db.query(User).filter(User.id == user_id).first()
        if user:
            return user.starred_agents
        return []

class SQLAlchemyAvatarRepository(AvatarRepository):
    def __init__(self, db: Session):
        self.db = db

    async def get_all(
        self, 
        user_id: Optional[str] = None, 
        type: Optional[str] = None, 
        style: Optional[str] = None, 
        gender: Optional[str] = None, 
        search: Optional[str] = None
    ) -> List[Avatar]:
        query = self.db.query(Avatar)
        if user_id == "all" or user_id == "root_mate":
            pass
        elif user_id:
            query = query.filter(or_(Avatar.user_id == user_id, Avatar.user_id.is_(None)))
        else:
            query = query.filter(Avatar.user_id.is_(None))
        
        if type and type != 'All':
            query = query.filter(Avatar.type == type)
        if style and style != 'All':
            query = query.filter(Avatar.style == style)
        if gender and gender != 'All':
            query = query.filter(Avatar.gender == gender)
        if search:
            query = query.filter(Avatar.name.ilike(f"%{search}%"))
            
        return query.all()

    async def get_by_id(self, avatar_id: str) -> Optional[Avatar]:
        return self.db.query(Avatar).filter(Avatar.id == avatar_id).first()

    async def create(self, avatar: Avatar) -> Avatar:
        self.db.add(avatar)
        self.db.commit()
        self.db.refresh(avatar)
        return avatar

    async def update(self, avatar: Avatar) -> Avatar:
        self.db.commit()
        self.db.refresh(avatar)
        return avatar

    async def delete(self, avatar_id: str) -> bool:
        avatar = await self.get_by_id(avatar_id)
        if avatar:
            self.db.delete(avatar)
            self.db.commit()
            return True
        return False

class SQLAlchemyVoiceRepository(VoiceRepository):
    def __init__(self, db: Session):
        self.db = db

    async def get_all(
        self, 
        user_id: Optional[str] = None, 
        language: Optional[str] = None, 
        gender: Optional[str] = None, 
        style: Optional[str] = None, 
        search: Optional[str] = None
    ) -> List[Voice]:
        query = self.db.query(Voice)
        if user_id == "all" or user_id == "root_mate":
            pass
        elif user_id:
            query = query.filter(or_(Voice.user_id == user_id, Voice.user_id.is_(None)))
        else:
            query = query.filter(Voice.user_id.is_(None))
        
        if language and language != 'All':
            query = query.filter(Voice.language == language)
        if gender and gender != 'All':
            query = query.filter(Voice.gender == gender)
        if style and style != 'All':
            query = query.filter(Voice.style == style)
        if search:
            query = query.filter(Voice.name.ilike(f"%{search}%"))
            
        return query.all()

    async def get_by_id(self, voice_id: str) -> Optional[Voice]:
        return self.db.query(Voice).filter(Voice.id == voice_id).first()

    async def create(self, voice: Voice) -> Voice:
        self.db.add(voice)
        self.db.commit()
        self.db.refresh(voice)
        return voice

    async def update(self, voice: Voice) -> Voice:
        self.db.commit()
        self.db.refresh(voice)
        return voice

class SQLAlchemyVoiceCloneTaskRepository(VoiceCloneTaskRepository):
    def __init__(self, db: Session):
        self.db = db

    async def get_by_id(self, task_id: str) -> Optional[VoiceCloneTask]:
        return self.db.query(VoiceCloneTask).filter(VoiceCloneTask.id == task_id).first()

    async def get_by_user(self, user_id: str) -> List[VoiceCloneTask]:
        if user_id == "all" or user_id == "root_mate":
            return self.db.query(VoiceCloneTask).all()
        return self.db.query(VoiceCloneTask).filter(VoiceCloneTask.user_id == user_id).all()

    async def create(self, task: VoiceCloneTask) -> VoiceCloneTask:
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        return task

    async def update(self, task: VoiceCloneTask) -> VoiceCloneTask:
        self.db.commit()
        self.db.refresh(task)
        return task

class SQLAlchemyNanoMateDeviceRepository(NanoMateDeviceRepository):
    def __init__(self, db: Session):
        self.db = db

    async def get_by_user(self, user_id: str) -> List[NanoMateDevice]:
        if user_id == "all" or user_id == "root_mate":
            return self.db.query(NanoMateDevice).options(joinedload(NanoMateDevice.user)).all()
        return self.db.query(NanoMateDevice).filter(NanoMateDevice.user_id == user_id).options(joinedload(NanoMateDevice.user)).all()

    async def get_by_id(self, device_id: str) -> Optional[NanoMateDevice]:
        return self.db.query(NanoMateDevice).filter(NanoMateDevice.id == device_id).first()

    async def upsert(self, device: NanoMateDevice) -> NanoMateDevice:
        existing_device = self.db.query(NanoMateDevice).filter(NanoMateDevice.id == device.id).first()
        if existing_device:
            # Update fields
            for key, value in device.__dict__.items():
                if not key.startswith('_'):
                    setattr(existing_device, key, value)
            self.db.commit()
            self.db.refresh(existing_device)
            return existing_device
        else:
            self.db.add(device)
            self.db.commit()
            self.db.refresh(device)
            return device

    async def delete(self, device_id: str) -> bool:
        device = self.db.query(NanoMateDevice).filter(NanoMateDevice.id == device_id).first()
        if device:
            self.db.delete(device)
            self.db.commit()
            return True
        return False

class SQLAlchemyLLMProviderRepository(LLMProviderRepository):
    def __init__(self, db: Session):
        self.db = db

    async def get_all(self) -> List[LLMProvider]:
        return self.db.query(LLMProvider).all()

    async def get_by_name(self, provider_name: str) -> Optional[LLMProvider]:
        return self.db.query(LLMProvider).filter(LLMProvider.provider_name == provider_name).first()

    async def upsert(self, provider: LLMProvider) -> LLMProvider:
        existing = self.db.query(LLMProvider).filter(LLMProvider.provider_name == provider.provider_name).first()
        if existing:
            for key, value in provider.__dict__.items():
                if not key.startswith('_') and key != 'id':
                    setattr(existing, key, value)
            self.db.commit()
            self.db.refresh(existing)
            return existing
        else:
            self.db.add(provider)
            self.db.commit()
            self.db.refresh(provider)
            return provider

    async def get_active(self) -> Optional[LLMProvider]:
        return self.db.query(LLMProvider).filter(LLMProvider.is_active == True).first()
