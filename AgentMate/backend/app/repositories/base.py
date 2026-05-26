from abc import ABC, abstractmethod
from typing import List, Optional, Any
from app.models import (
    User, Application, ChatSession, ChatMessage, Agent, 
    Avatar, Voice, VoiceCloneTask, NanoMateDevice, AgentVisitorMemory, AgentPersonality
)

class AgentPersonalityRepository(ABC):
    @abstractmethod
    async def get_by_agent(self, agent_id: str) -> List[AgentPersonality]:
        pass

    @abstractmethod
    async def add(self, personality: AgentPersonality) -> AgentPersonality:
        pass

class AgentVisitorMemoryRepository(ABC):
    @abstractmethod
    async def get_memories(self, agent_id: str, visitor_id: str) -> List[AgentVisitorMemory]:
        pass

    @abstractmethod
    async def add_memory(self, memory: AgentVisitorMemory) -> AgentVisitorMemory:
        pass

class NanoMateDeviceRepository(ABC):
    @abstractmethod
    async def get_by_user(self, user_id: str) -> List[NanoMateDevice]:
        pass
    
    @abstractmethod
    async def get_by_id(self, device_id: str) -> Optional[NanoMateDevice]:
        pass

    @abstractmethod
    async def upsert(self, device: NanoMateDevice) -> NanoMateDevice:
        pass

    @abstractmethod
    async def delete(self, device_id: str) -> bool:
        pass

class VoiceCloneTaskRepository(ABC):
    @abstractmethod
    async def get_by_id(self, task_id: str) -> Optional[VoiceCloneTask]:
        pass

    @abstractmethod
    async def get_by_user(self, user_id: str) -> List[VoiceCloneTask]:
        pass

    @abstractmethod
    async def create(self, task: VoiceCloneTask) -> VoiceCloneTask:
        pass

    @abstractmethod
    async def update(self, task: VoiceCloneTask) -> VoiceCloneTask:
        pass

class UserRepository(ABC):
    @abstractmethod
    async def get_by_id(self, user_id: str) -> Optional[User]:
        pass
    
    @abstractmethod
    async def get_by_email(self, email: str) -> Optional[User]:
        pass

    @abstractmethod
    async def get_by_phone(self, phone: str) -> Optional[User]:
        pass

    @abstractmethod
    async def get_by_full_name(self, full_name: str) -> Optional[User]:
        pass

    @abstractmethod
    async def get_all(self) -> List[User]:
        pass
    
    @abstractmethod
    async def create(self, user: User) -> User:
        pass

    @abstractmethod
    async def update(self, user: User) -> User:
        pass

class AppRepository(ABC):
    @abstractmethod
    async def get_all(self) -> List[Application]:
        pass
    
    @abstractmethod
    async def get_by_id(self, app_id: str) -> Optional[Application]:
        pass
    
    @abstractmethod
    async def create(self, app: Application) -> Application:
        pass

    @abstractmethod
    async def update(self, app: Application) -> Application:
        pass

    @abstractmethod
    async def delete(self, app_id: str) -> bool:
        pass

class ChatRepository(ABC):
    @abstractmethod
    async def create_session(self, session: ChatSession) -> ChatSession:
        pass
    
    @abstractmethod
    async def get_session(self, session_id: str) -> Optional[ChatSession]:
        pass

    @abstractmethod
    async def update_session(self, session: ChatSession) -> ChatSession:
        pass
    
    @abstractmethod
    async def get_user_sessions(self, user_id: str, limit: int = 50, offset: int = 0) -> List[ChatSession]: pass
    
    @abstractmethod
    async def get_recent_interacted_agents(self, user_id: str) -> List[Any]:
        pass
    
    @abstractmethod
    async def add_message(self, message: ChatMessage) -> ChatMessage:
        pass
    
    @abstractmethod
    async def get_messages(self, session_id: str, limit: int = 50, offset: int = 0) -> List[ChatMessage]:
        pass

    @abstractmethod
    async def get_agent_sessions(self, agent_ids: List[str], status: Optional[str] = None) -> List[ChatSession]:
        pass

class AgentRepository(ABC):
    @abstractmethod
    async def get_all(self, user_id: str) -> List[Agent]:
        pass

    @abstractmethod
    async def get_by_id(self, agent_id: str) -> Optional[Agent]:
        pass

    @abstractmethod
    async def get_discoverable_agents(self, limit: int = 6) -> List[Agent]:
        pass

    @abstractmethod
    async def create(self, agent: Agent) -> Agent:
        pass

    @abstractmethod
    async def update(self, agent: Agent) -> Agent:
        pass

    @abstractmethod
    async def delete(self, agent_id: str) -> bool:
        pass
        
    @abstractmethod
    async def star_agent(self, user_id: str, agent_id: str) -> bool:
        pass

    @abstractmethod
    async def unstar_agent(self, user_id: str, agent_id: str) -> bool:
        pass

    @abstractmethod
    async def get_starred_agents(self, user_id: str) -> List[Agent]:
        pass

class AvatarRepository(ABC):
    @abstractmethod
    async def get_all(
        self, 
        user_id: Optional[str] = None, 
        type: Optional[str] = None, 
        style: Optional[str] = None, 
        gender: Optional[str] = None, 
        search: Optional[str] = None
    ) -> List[Avatar]:
        pass

    @abstractmethod
    async def get_by_id(self, avatar_id: str) -> Optional[Avatar]:
        pass

    @abstractmethod
    async def create(self, avatar: Avatar) -> Avatar:
        pass

    @abstractmethod
    async def update(self, avatar: Avatar) -> Avatar:
        pass

    @abstractmethod
    async def delete(self, avatar_id: str) -> bool:
        pass

class VoiceRepository(ABC):
    @abstractmethod
    async def get_all(
        self, 
        user_id: Optional[str] = None, 
        language: Optional[str] = None, 
        gender: Optional[str] = None, 
        style: Optional[str] = None, 
        search: Optional[str] = None
    ) -> List[Voice]:
        pass

    @abstractmethod
    async def get_by_id(self, voice_id: str) -> Optional[Voice]:
        pass

    @abstractmethod
    async def update(self, voice: Voice) -> Voice:
        pass

class LLMProviderRepository(ABC):
    @abstractmethod
    async def get_all(self) -> List[Any]:
        pass

    @abstractmethod
    async def get_by_name(self, provider_name: str) -> Optional[Any]:
        pass

    @abstractmethod
    async def upsert(self, provider: Any) -> Any:
        pass

    @abstractmethod
    async def get_active(self) -> Optional[Any]:
        pass

