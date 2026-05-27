from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, JSON, Table
import time
import random
import string
from sqlalchemy.orm import relationship
from datetime import datetime
from app.database import Base

def generate_id():
    """Generate ID using timestamp + random string"""
    timestamp_str = str(int(time.time() * 1000))
    random_str = ''.join(random.choices(string.ascii_letters + string.digits, k=8))
    return f"{timestamp_str}_{random_str}"

agent_nanomate_link = Table(
    "agent_nanomate_link",
    Base.metadata,
    Column("agent_id", String(36), ForeignKey("agents.id", ondelete="CASCADE"), primary_key=True),
    Column("nanomate_id", String(36), ForeignKey("nanomate_devices.id", ondelete="CASCADE"), primary_key=True),
)

starred_agents = Table(
    "starred_agents",
    Base.metadata,
    Column("user_id", String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("agent_id", String(36), ForeignKey("agents.id", ondelete="CASCADE"), primary_key=True),
    Column("created_at", DateTime, default=datetime.utcnow)
)

class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    email = Column(String(255), unique=True, index=True, nullable=True)
    phone = Column(String(20), unique=True, index=True, nullable=True)
    password_hash = Column(String(255), nullable=True) # Nullable for OAuth or social login in future
    role = Column(String(20), default="user") # user, admin
    full_name = Column(String(255), unique=True, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_name_change_at = Column(DateTime, nullable=True)
    
    sessions = relationship("ChatSession", back_populates="user")
    nanomates = relationship("NanoMateDevice", back_populates="user", cascade="all, delete-orphan")
    starred_agents = relationship("Agent", secondary=starred_agents, backref="starred_by_users")

class Application(Base):
    __tablename__ = "applications"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    name = Column(String(255), index=True, nullable=False)
    description = Column(Text, nullable=True)
    icon_url = Column(String(1024), nullable=True)
    entry_url = Column(String(1024), nullable=False)
    api_schema = Column(JSON, nullable=True)  # Store tool schema for Agent OS
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    agent_id = Column(String(36), ForeignKey("agents.id"), nullable=True)
    title = Column(String(255), nullable=True)
    status = Column(String(50), default="active") # active, needs_attention, resolved
    attention_reason = Column(String(50), nullable=True) # leave_message, ai_escalation, needs_review
    human_takeover = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="sessions")
    agent = relationship("Agent")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    session_id = Column(String(36), ForeignKey("chat_sessions.id"), nullable=False)
    role = Column(String(50), nullable=False)  # user, assistant, system, tool
    content = Column(Text, nullable=False)
    tool_calls = Column(JSON, nullable=True)   # Store tool calls if any
    is_leave_message = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("ChatSession", back_populates="messages")

class Avatar(Base):
    __tablename__ = "avatars"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True) # Nullable for global assets
    name = Column(String(255), nullable=False)
    image_url = Column(String(1024), nullable=False)
    video_url = Column(String(1024), nullable=True)
    model_url = Column(String(1024), nullable=True)
    type = Column(String(50), default="photo") # live2d, photo
    style = Column(String(50), nullable=True)   # Realistic, Anime, etc.
    gender = Column(String(20), nullable=True)  # Male, Female, Other
    tags = Column(JSON, nullable=True)          # ["Casual", "Business"]
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")

class Voice(Base):
    __tablename__ = "voices"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True) # Nullable for global assets
    name = Column(String(255), nullable=False)
    sample_url = Column(String(1024), nullable=True)
    voice_id_external = Column(String(255), nullable=True) # ID from external TTS provider
    is_cloned = Column(Boolean, default=False)
    language = Column(String(20), nullable=True) # en, zh, etc.
    gender = Column(String(20), nullable=True)   # Male, Female
    style = Column(String(50), nullable=True)    # Formal, Energetic, etc.
    tags = Column(JSON, nullable=True)           # ["Sweet", "Deep"]
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User")

class Agent(Base):
    __tablename__ = "agents"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    name = Column(String(255), index=True, nullable=False)
    description = Column(Text, nullable=True)
    system_prompt = Column(Text, nullable=True)
    avatar_id = Column(String(36), ForeignKey("avatars.id"), nullable=True)
    voice_id = Column(String(36), ForeignKey("voices.id"), nullable=True)
    greeting = Column(Text, nullable=True)
    suggested_questions = Column(JSON, nullable=True)
    is_active = Column(Boolean, default=True)
    is_public = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")
    linked_nanomates = relationship("NanoMateDevice", secondary=agent_nanomate_link, back_populates="linked_agents")

class VoiceCloneTask(Base):
    __tablename__ = "voice_clone_tasks"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    name = Column(String(255), nullable=False)
    status = Column(String(50), default="pending") # pending, processing, completed, failed
    progress = Column(Integer, default=0)
    generated_voice_id = Column(String(36), ForeignKey("voices.id"), nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")
    generated_voice = relationship("Voice")

class NanoMateDevice(Base):
    __tablename__ = "nanomate_devices"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    device_name = Column(String(255), nullable=False) # e.g., "MacBook Pro", "公司 Windows 台式机"
    status = Column(String(50), default="offline")    # online, offline, busy
    public_key = Column(Text, nullable=True)          # Store device public key for DID
    access_token = Column(String(255), nullable=True, unique=True) # Device Access Token
    pairing_status = Column(String(50), default="pending") # pending, paired
    tags = Column(JSON, nullable=True)                # e.g., ["printer", "work_env"]
    last_heartbeat = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="nanomates")
    linked_agents = relationship("Agent", secondary=agent_nanomate_link, back_populates="linked_nanomates")

class AgentVisitorMemory(Base):
    __tablename__ = "agent_visitor_memories"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    agent_id = Column(String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    visitor_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    agent = relationship("Agent")
    visitor = relationship("User")

class AgentPersonality(Base):
    """
    EvoOS L2 Memory: 存储 Agent 性格芯片 (Personality Chips) 的隔离文件索引。
    具体的 JSON/图谱数据以文件形式存放在 storage/personalities/{agent_id}/ 目录下以保证物理隔离。
    """
    __tablename__ = "agent_personalities"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    agent_id = Column(String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    chip_type = Column(String(50), nullable=False) # e.g., 'aesthetic', 'logic', 'value'
    summary = Column(String(255), nullable=False)  # e.g., "Prefers minimalist UI"
    file_path = Column(String(512), nullable=False) # e.g., "storage/personalities/123/aesthetic_chip.json"
    weight = Column(Integer, default=1)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    agent = relationship("Agent")

class LLMProvider(Base):
    __tablename__ = "llm_providers"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    provider_name = Column(String(50), unique=True, index=True, nullable=False) # e.g. openai, anthropic
    api_key = Column(String(255), nullable=True)
    api_base = Column(String(255), nullable=True)
    default_model = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class NanoMateRelease(Base):
    __tablename__ = "nanomate_releases"

    id = Column(String(36), primary_key=True, index=True, default=generate_id)
    # module_type: nanomate | agent_os | bencao_graph | script
    module_type = Column(String(50), nullable=False, default="nanomate")
    platform = Column(String(50), nullable=False) # e.g. "windows", "mac"
    version = Column(String(50), nullable=False)  # e.g. "v1.0.0" | "script" (for shell/bat)
    file_url = Column(String(1024), nullable=False) # e.g. "/static/downloads/nanomate-v1.0.0-win.ai"
    is_enabled = Column(Boolean, default=False)
    uploader_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    uploader = relationship("User")
