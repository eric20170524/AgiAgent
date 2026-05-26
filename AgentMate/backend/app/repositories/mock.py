from typing import List, Optional, Dict
from datetime import datetime
import uuid
from app.repositories.base import (
    UserRepository, AppRepository, ChatRepository, AgentRepository, 
    AvatarRepository, VoiceRepository, VoiceCloneTaskRepository, NanoMateDeviceRepository
)
from app.models import User, Application, ChatSession, ChatMessage, Agent, Avatar, Voice, VoiceCloneTask, NanoMateDevice

# ... existing code ...

class MockVoiceCloneTaskRepository(VoiceCloneTaskRepository):
    def __init__(self):
        self.tasks: Dict[str, VoiceCloneTask] = {}

    async def get_by_id(self, task_id: str) -> Optional[VoiceCloneTask]:
        return self.tasks.get(task_id)

    async def create(self, task: VoiceCloneTask) -> VoiceCloneTask:
        self.tasks[task.id] = task
        return task

    async def update(self, task: VoiceCloneTask) -> VoiceCloneTask:
        self.tasks[task.id] = task
        return task
from app.services.agent.tools import TOOL_REGISTRY

class MockUserRepository(UserRepository):
    def __init__(self):
        self.users: Dict[str, User] = {}
        # Pre-populate mock user
        mock_user = User(
            id="mock_user",
            email="mock@agentos.ai",
            full_name="AgentOS User",
            is_active=True,
            created_at=datetime.utcnow()
        )
        self.users[mock_user.id] = mock_user

    async def get_by_id(self, user_id: str) -> Optional[User]:
        return self.users.get(user_id)

    async def get_by_email(self, email: str) -> Optional[User]:
        for user in self.users.values():
            if user.email == email:
                return user
        return None

    async def create(self, user: User) -> User:
        self.users[user.id] = user
        return user

class MockAppRepository(AppRepository):
    def __init__(self):
        self.apps: Dict[str, Application] = {}
        # Pre-populate with tools from Agent OS definition (TOOL_REGISTRY)
        for name, meta in TOOL_REGISTRY.items():
            app_id = name.lower().replace("generator", "-generator") # simple slugify
            if not app_id.endswith("-generator"):
                 app_id = name.lower() # fallback
            
            # Special case mapping to match previous hardcoded IDs if needed
            if name == "VideoGenerator": app_id = "video-generator"
            if name == "LogoGenerator": app_id = "logo-generator"
            if name == "AppGenerator": app_id = "app-generator"
            if name == "EcommerceGenerator": app_id = "ecommerce-generator"

            app = Application(
                id=app_id,
                name=name,
                description=meta["description"],
                entry_url=meta["entry_url"],
                is_active=True,
                # We could store the schema here too if needed
                # api_schema=meta["schema"].schema()
            )
            self.apps[app.id] = app

    async def get_all(self) -> List[Application]:
        return list(self.apps.values())

    async def get_by_id(self, app_id: str) -> Optional[Application]:
        return self.apps.get(app_id)

    async def create(self, app: Application) -> Application:
        self.apps[app.id] = app
        return app

    async def update(self, app: Application) -> Application:
        self.apps[app.id] = app
        return app

    async def delete(self, app_id: str) -> bool:
        if app_id in self.apps:
            del self.apps[app_id]
            return True
        return False

class MockChatRepository(ChatRepository):
    def __init__(self):
        self.sessions: Dict[str, ChatSession] = {}
        self.messages: Dict[str, List[ChatMessage]] = {}

    async def create_session(self, session: ChatSession) -> ChatSession:
        self.sessions[session.id] = session
        self.messages[session.id] = []
        return session

    async def get_session(self, session_id: str) -> Optional[ChatSession]:
        return self.sessions.get(session_id)

    async def update_session(self, session: ChatSession) -> ChatSession:
        self.sessions[session.id] = session
        return session

    async def get_user_sessions(self, user_id: str) -> List[ChatSession]:
        return [s for s in self.sessions.values() if s.user_id == user_id]

    async def get_recent_interacted_agents(self, user_id: str) -> List[Any]:
        results = []
        # Get the latest session for each agent_id the user has interacted with
        agent_latest_sessions = {}
        for session in self.sessions.values():
            if session.user_id == user_id and session.agent_id:
                if session.agent_id not in agent_latest_sessions or session.updated_at > agent_latest_sessions[session.agent_id].updated_at:
                    agent_latest_sessions[session.agent_id] = session
        
        for session in agent_latest_sessions.values():
            last_msgs = self.messages.get(session.id, [])
            # agent_repo should be accessible or use self.agents if we can. 
            # In mock, we can just look up from a global mock agent repo if it exists, 
            # but usually repos are separate.
            # For simplicity in Mock, we'll assume we have a way to get the agent.
            # This is mock code, so we can just return what we have.
            results.append({
                "agent": {"id": session.agent_id, "name": f"Agent {session.agent_id}", "user_id": "other_user"},
                "is_owner": False, # Mock default
                "last_message": last_msgs[-1].content if last_msgs else None,
                "updated_at": session.updated_at
            })
        return results

    async def add_message(self, message: ChatMessage) -> ChatMessage:
        if message.session_id not in self.messages:
            self.messages[message.session_id] = []
        self.messages[message.session_id].append(message)
        return message

    async def get_messages(self, session_id: str, limit: int = 50, offset: int = 0) -> List[ChatMessage]:
        messages = self.messages.get(session_id, [])
        return messages[::-1][offset:offset+limit][::-1]

    async def get_agent_sessions(self, agent_ids: List[str], status: Optional[str] = None) -> List[ChatSession]:
        return [s for s in self.sessions.values() if s.agent_id in agent_ids and (not status or status == "all" or getattr(s, "status", "active") == status)]

class MockAgentRepository(AgentRepository):
    def __init__(self):
        self.agents: Dict[str, Agent] = {}
        # Pre-populate a sample agent
        agent = Agent(
            id="agent-1",
            user_id="mock_user",
            name="Assistant",
            description="A helpful general purpose assistant.",
            system_prompt="You are a helpful assistant.",
            is_active=True,
            created_at=datetime.utcnow()
        )
        self.agents[agent.id] = agent

    async def get_all(self, user_id: str) -> List[Agent]:
        return [a for a in self.agents.values() if a.user_id == user_id]

    async def get_by_id(self, agent_id: str) -> Optional[Agent]:
        return self.agents.get(agent_id)

    async def create(self, agent: Agent) -> Agent:
        self.agents[agent.id] = agent
        return agent

    async def update(self, agent: Agent) -> Agent:
        self.agents[agent.id] = agent
        return agent

    async def delete(self, agent_id: str) -> bool:
        if agent_id in self.agents:
            del self.agents[agent_id]
            return True
        return False

class MockAvatarRepository(AvatarRepository):
    def __init__(self):
        self.avatars: Dict[str, Avatar] = {}
        # Pre-populate sample avatars
        avatars = [
            Avatar(id="avatar-1", user_id=None, name="Default Male", image_url="https://picsum.photos/seed/avatar1/200/200", type="static"),
            Avatar(id="avatar-2", user_id=None, name="Default Female", image_url="https://picsum.photos/seed/avatar2/200/200", type="static"),
            Avatar(id="c1", user_id=None, name="Chitose (Live2D)", image_url="https://moe.kannapi.com/live2d/Chitose/preview.png", model_url="https://cdn.jsdelivr.net/gh/Eikanya/Live2d-model/Live2D/Chitose/chitose.model.json", type="live2d"),
            Avatar(id="c2", user_id=None, name="Wanko (Live2D)", image_url="https://moe.kannapi.com/live2d/wanko/preview.png", model_url="https://cdn.jsdelivr.net/gh/Eikanya/Live2d-model/Live2D/wanko/wanko.model.json", type="live2d"),
            Avatar(id="c3", user_id=None, name="Hibiki (Live2D)", image_url="https://moe.kannapi.com/live2d/Hibiki/preview.png", model_url="https://cdn.jsdelivr.net/gh/Eikanya/Live2d-model/Live2D/Hibiki/Hibiki.model.json", type="live2d"),
            Avatar(id="c4", user_id=None, name="Miku (Live2D)", image_url="https://moe.kannapi.com/live2d/miku/preview.png", model_url="https://cdn.jsdelivr.net/gh/Eikanya/Live2d-model/Live2D/miku/miku.model.json", type="live2d"),
        ]
        for a in avatars:
            self.avatars[a.id] = a

    async def get_all(self, user_id: Optional[str] = None) -> List[Avatar]:
        if user_id:
            return [a for a in self.avatars.values() if a.user_id == user_id or a.user_id is None]
        return [a for a in self.avatars.values() if a.user_id is None]

    async def get_by_id(self, avatar_id: str) -> Optional[Avatar]:
        return self.avatars.get(avatar_id)

    async def create(self, avatar: Avatar) -> Avatar:
        self.avatars[avatar.id] = avatar
        return avatar

class MockVoiceRepository(VoiceRepository):
    def __init__(self):
        self.voices: Dict[str, Voice] = {}
        # Pre-populate sample voices
        voices = [
            Voice(id="Puck", user_id=None, name="Puck (Gemini)", voice_id_external="Puck", is_cloned=False),
            Voice(id="Charon", user_id=None, name="Charon (Gemini)", voice_id_external="Charon", is_cloned=False),
            Voice(id="Kore", user_id=None, name="Kore (Gemini)", voice_id_external="Kore", is_cloned=False),
            Voice(id="Fenrir", user_id=None, name="Fenrir (Gemini)", voice_id_external="Fenrir", is_cloned=False),
            Voice(id="Zephyr", user_id=None, name="Zephyr (Gemini)", voice_id_external="Zephyr", is_cloned=False)
        ]
        for v in voices:
            self.voices[v.id] = v

    async def get_all(self, user_id: Optional[str] = None) -> List[Voice]:
        if user_id:
            return [v for v in self.voices.values() if v.user_id == user_id or v.user_id is None]
        return [v for v in self.voices.values() if v.user_id is None]

    async def get_by_id(self, voice_id: str) -> Optional[Voice]:
        return self.voices.get(voice_id)

    async def create(self, voice: Voice) -> Voice:
        self.voices[voice.id] = voice
        return voice

class MockVoiceCloneTaskRepository(VoiceCloneTaskRepository):
    def __init__(self):
        self.tasks: Dict[str, VoiceCloneTask] = {}

    async def get_by_id(self, task_id: str) -> Optional[VoiceCloneTask]:
        return self.tasks.get(task_id)

    async def get_by_user(self, user_id: str) -> List[VoiceCloneTask]:
        return [t for t in self.tasks.values() if t.user_id == user_id]

    async def create(self, task: VoiceCloneTask) -> VoiceCloneTask:
        self.tasks[task.id] = task
        return task

    async def update(self, task: VoiceCloneTask) -> VoiceCloneTask:
        self.tasks[task.id] = task
        return task

class MockNanoMateDeviceRepository(NanoMateDeviceRepository):
    def __init__(self):
        self.devices: Dict[str, NanoMateDevice] = {}
        # Pre-populate sample NanoMate device
        dev = NanoMateDevice(
            id="mac-01",
            user_id="mock_user",
            device_name="My MacBook Pro",
            status="online",
            last_heartbeat=datetime.utcnow()
        )
        self.devices[dev.id] = dev

    async def get_by_user(self, user_id: str) -> List[NanoMateDevice]:
        return [d for d in self.devices.values() if d.user_id == user_id]

    async def get_by_id(self, device_id: str) -> Optional[NanoMateDevice]:
        return self.devices.get(device_id)

    async def upsert(self, device: NanoMateDevice) -> NanoMateDevice:
        self.devices[device.id] = device
        return device

    async def delete(self, device_id: str) -> bool:
        if device_id in self.devices:
            del self.devices[device_id]
            return True
        return False
