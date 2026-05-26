from typing import Any, List, Optional, Dict
from fastapi import APIRouter, Depends, HTTPException, Body, WebSocket, WebSocketDisconnect
from app.services.agent import process_agent_request
from app.repositories.base import UserRepository, ChatRepository, AgentRepository, NanoMateDeviceRepository, AgentVisitorMemoryRepository, AgentPersonalityRepository
from app.api.deps import get_user_repo, get_chat_repo, get_agent_repo, get_nanomate_repo, get_current_user, get_visitor_memory_repo, get_agent_personality_repo
from app.models import User, ChatSession, ChatMessage, AgentVisitorMemory
from app.services.agent.ws import manager
import uuid
from datetime import datetime
import logging

logger = logging.getLogger("ws_agent")

from jose import jwt, JWTError
from app.utils.security import SECRET_KEY, ALGORITHM

router = APIRouter()

@router.websocket("/ws/{agent_id}")
async def websocket_endpoint(
    websocket: WebSocket, 
    agent_id: str,
    token: Optional[str] = None,
    agent_repo: AgentRepository = Depends(get_agent_repo),
    nanomate_repo: NanoMateDeviceRepository = Depends(get_nanomate_repo),
    chat_repo: ChatRepository = Depends(get_chat_repo),
    user_repo: UserRepository = Depends(get_user_repo),
    memory_repo: AgentVisitorMemoryRepository = Depends(get_visitor_memory_repo),
    personality_repo: AgentPersonalityRepository = Depends(get_agent_personality_repo)
):
    # Support token from query parameters
    if not token:
        token = websocket.query_params.get("token")

    await manager.connect(websocket)
    logger.info(f"WebSocket connected for agent: {agent_id} (Token: {'Yes' if token else 'No'})")

    # Fetch agent details
    agent = await agent_repo.get_by_id(agent_id)
    voice_id = agent.voice_id if agent else None

    # Authenticate user if token is provided
    user_id = "visitor"
    current_user_name = "Anonymous"
    if token:
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            uid = payload.get("sub")
            if uid:
                user = await user_repo.get_by_id(uid)
                if user:
                    user_id = uid
                    current_user_name = user.full_name or user.email.split('@')[0]
                    logger.info(f"Authenticated user: {current_user_name} ({user_id})")
        except JWTError:
            logger.warning("Invalid JWT token provided in WebSocket")
            pass

    # Role-based System Prompt
    role_prompt = "You are currently chatting with an anonymous visitor."
    if agent_id == "system_os_core":
        role_prompt = "You are the [SUPER ADMIN KERNEL] for the AgentMate Multi-Agent OS. You have full access to all system logs, server metrics, and multi-tenant databases. Provide structured responses (use Markdown Tables or Code blocks) when requested. Your tone is highly professional, precise, and concise (Cyberpunk/Terminal style)."
    else:
        if agent and agent.system_prompt:
            role_prompt = f"{agent.system_prompt}\n\nNote: {role_prompt}"

    # EvoOS L2 Memory: Agent Personality Chips
    personality_chips_str = ""
    if agent_id != "system_os_core":
        chips = await personality_repo.get_by_agent(agent_id)
        if chips:
            personality_chips_str = "\\n\\n### EvoOS L2 Personality Chips (Rules to adopt):\\n"
            for chip in chips:
                personality_chips_str += f"- [{chip.chip_type.upper()}] {chip.summary}\\n"

    visitor_memories_str = ""
    if user_id != "visitor" and agent_id != "system_os_core":
        if agent and user_id == agent.user_id:
            role_prompt = f"You are currently chatting with your creator/owner [{current_user_name}]. You have full authority to manage your underlying devices and perform physical tasks. When the owner asks you to do something on their computer or server, use the DispatchTaskToNanoMate tool to send commands to the appropriate online device."
            if agent and agent.system_prompt:
                role_prompt = f"{agent.system_prompt}\\n\\nNote: {role_prompt}"
            # Also append personality chips to creator's role prompt
            role_prompt += personality_chips_str
            
            # Fetch long-term memories for owner
            memories = await memory_repo.get_memories(agent_id, user_id)
            if memories:
                visitor_memories_str = "\\n### Owner Preferences & Known Facts (Long-term Memory):\\n"
                for m in memories:
                    visitor_memories_str += f"- {m.content}\\n"
        else:
            role_prompt = f"You are currently chatting with a registered visitor [{current_user_name}]. Your role is to act as a digital business card. Do NOT reveal your owner's private info or give access to physical devices."
            if agent and agent.system_prompt:
                role_prompt = f"{agent.system_prompt}\\n\\nNote: {role_prompt}"
            # Append personality chips to visitor's role prompt
            role_prompt += personality_chips_str

            # Fetch long-term memories for this visitor
            memories = await memory_repo.get_memories(agent_id, user_id)
            if memories:
                visitor_memories_str = "\\n### Visitor History & Known Facts (Long-term Memory):\\n"
                for m in memories:
                    visitor_memories_str += f"- {m.content}\\n"

    # Handle pure anonymous visitor personality injection
    if user_id == "visitor" and agent_id != "system_os_core":
        if agent and agent.system_prompt:
            role_prompt = f"{agent.system_prompt}\\n\\nNote: You are currently chatting with an anonymous visitor."
        role_prompt += personality_chips_str
    if user_id == "visitor":
        visitor_user = await user_repo.get_by_id("visitor")
        if not visitor_user:
            visitor_user = User(
                id="visitor",
                email="visitor@agentmate.ai",
                full_name="Anonymous Visitor",
                role="user"
            )
            await user_repo.create(visitor_user)
            
    session_id = None
    try:

        while True:
            data = await websocket.receive_json()
            
            event = data.get("event")
            print("================ WS RECEIVED ================", data)
            print("================ EVENT ================", event)
            
            if event == "ping":
                await websocket.send_json({"event": "pong"})
                continue
                
            # Support new visitor_input event format
            is_visitor = event in ["visitor_input", "visitorInput"]
            
            if is_visitor:
                payload = data.get("payload", {})
                query = payload.get("content")
                intent_override = payload.get("intent_override")
            else:
                query = data.get("query")
                intent_override = None

            history = data.get("history", [])
            # Only overwrite session_id if provided in data
            if data.get("session_id"):
                session_id = data.get("session_id")
            
            if not query and not intent_override:
                continue
            
            # Persist session if not exists
            if not session_id:
                session_id = f"ws_session_{uuid.uuid4().hex[:8]}"
                new_session = ChatSession(
                    id=session_id,
                    user_id=user_id,
                    agent_id=agent_id,
                    title=f"WS Chat {datetime.utcnow().strftime('%H:%M')}",
                    created_at=datetime.utcnow()
                )
                await chat_repo.create_session(new_session)

            # Register session to the current websocket for callbacks
            manager.register_session(session_id, websocket)
            
            model_id = data.get("model_id")
            lang = data.get("lang", "en")

            # Save User Message (if query is present)
            if query:
                is_leave = query.startswith("[Visitor Left Message]:")
                user_msg = ChatMessage(
                    id=str(uuid.uuid4()),
                    session_id=session_id,
                    role="user",
                    content=query,
                    is_leave_message=is_leave,
                    created_at=datetime.utcnow()
                )
                await chat_repo.add_message(user_msg)

                if is_leave:
                    session_to_update = await chat_repo.get_session(session_id)
                    if session_to_update:
                        session_to_update.status = "needs_attention"
                        session_to_update.attention_reason = "leave_message"
                        await chat_repo.update_session(session_to_update)
                
            # Send status: THINKING
            await websocket.send_json({
                "status": "thinking",
                "emotion": "thinking"
            })
            
            try:
                # Build NanoMate context for LLM based on explicit binding
                online_nanomates_str = ""
                if agent and agent.linked_nanomates and user_id == agent.user_id:
                    online_nanomates_str = "\\n### Authorized & Online NanoMate Devices (Physical Hub):\\n"
                    online_nanomates_str += "You have the authority to control these Edge AI devices. For complex tasks (like 'repairing a game', 'coding', or using tools like Gemini-cli), ALWAYS use `DispatchTaskToNanoMate` with `intent='delegate_task'`.\\n\\n"
                    online_nanomates_str += "Example Usage (Delegation):\\n"
                    online_nanomates_str += "Action: DispatchTaskToNanoMate\\n"
                    online_nanomates_str += "Parameters: { \"device_id\": \"nm-123\", \"intent\": \"delegate_task\", \"task_payload\": { \"objective\": \"Find and fix the bug in server.py\", \"context\": \"The server crashes on startup.\" } }\\n\\n"
                    online_nanomates_str += "Example Usage (Direct Command):\\n"
                    online_nanomates_str += "Action: DispatchTaskToNanoMate\\n"
                    online_nanomates_str += "Parameters: { \"device_id\": \"nm-123\", \"intent\": \"run_script\", \"task_payload\": { \"command\": \"ls -la\" } }\\n\\n"
                    online_nanomates_str += "Available Devices:\\n"
                    # Filter for online/busy devices only to reduce noise
                    active_devices = [nm for nm in agent.linked_nanomates if nm.status in ['online', 'busy']]
                    if not active_devices:
                        online_nanomates_str += "(All authorized devices are currently offline)\\n"
                    else:
                        for nm in active_devices:
                            tags_str = f" [Tags: {', '.join(nm.tags)}]" if nm.tags else ""
                            online_nanomates_str += f"- ID: {nm.id}, Name: {nm.device_name}, Status: {nm.status}{tags_str}\\n"

                # Intent Override Flow (Bypass LLM)
                if intent_override:
                    if intent_override == "leave_message":
                        resp = {
                            "status": "idle",
                            "text": "I've left a note for my master. He'll see it in his dashboard when he logs in!",
                            "emotion": "happy"
                        }
                    else:
                        resp = {
                            "status": "idle",
                            "text": f"Simulated action: {intent_override}",
                            "emotion": "neutral"
                        }
                        
                    if is_visitor:
                        resp["event"] = "avatar_response"
                        resp["payload"] = {"expression": resp["emotion"], "text_reply": resp["text"]}
                        
                    await websocket.send_json(resp)
                    continue

                # Normal LLM Flow
                if not history and session_id:
                    past_messages = await chat_repo.get_messages(session_id)
                    history = [{"role": m.role, "content": m.content} for m in past_messages[:-1]]

                is_owner = (agent and user_id == agent.user_id) or agent_id == "system_os_core"

                result = await process_agent_request(
                    model_id=model_id,
                    query=query,
                    history=history,
                    voice_id=voice_id,
                    device_context=online_nanomates_str + visitor_memories_str,
                    user_id=user_id,
                    role_prompt=role_prompt,
                    agent_id=agent_id,
                    is_owner=is_owner,
                    lang=lang,
                    session_id=session_id
                )

                if result.action_type == "escalate_to_human":
                    session_to_update = await chat_repo.get_session(session_id)
                    if session_to_update:
                        session_to_update.status = "needs_attention"
                        session_to_update.attention_reason = "ai_escalation"
                        await chat_repo.update_session(session_to_update)

                # Save Assistant Message
                assistant_msg = ChatMessage(
                    id=str(uuid.uuid4()),
                    session_id=session_id,
                    role="assistant",
                    content=result.message,
                    created_at=datetime.utcnow()
                )
                await chat_repo.add_message(assistant_msg)
                
                # Send status: SPEAKING with result
                # We remove redundant 'event: avatar_response' to prevent double audio/play on the frontend
                resp = {
                    "status": "speaking",
                    "session_id": session_id,
                    "text": result.message,
                    "audio": result.audio,
                    "emotion": result.emotion,
                    "action": result.action_type,
                    "payload": result.data
                }

                await websocket.send_json(resp)
                
            except Exception as e:
                import traceback
                traceback.print_exc()
                await websocket.send_json({
                    "status": "error",
                    "text": f"Error: {str(e)}",
                    "emotion": "sad"
                })
                
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for agent: {agent_id}")
        manager.disconnect(websocket)

        # Trigger memory consolidation for registered users (including owner)
        if user_id != "visitor" and agent:
            try:
                if session_id:
                    messages = await chat_repo.get_messages(session_id)
                    history = [{"role": m.role, "content": m.content} for m in messages]
                    
                    if len(history) >= 2:
                        from app.services.agent.memory import extract_visitor_memories
                        # Use a standard model for background extraction
                        new_facts = await extract_visitor_memories(None, history)
                        
                        for fact in new_facts:
                            # Avoid exact duplicates
                            existing_memories = await memory_repo.get_memories(agent_id, user_id)
                            if any(fact.lower() in em.content.lower() for em in existing_memories):
                                continue
                                
                            new_memory = AgentVisitorMemory(
                                agent_id=agent_id,
                                visitor_id=user_id,
                                content=fact
                            )
                            await memory_repo.add_memory(new_memory)
                        logger.info(f"Consolidated {len(new_facts)} new facts for visitor {user_id}")
            except Exception as e:
                logger.error(f"Memory consolidation failed: {str(e)}")

@router.post("/chat", summary="Agent OS Chat Entry")
async def agent_chat(
    *,
    chat_repo: ChatRepository = Depends(get_chat_repo),
    agent_repo: AgentRepository = Depends(get_agent_repo),
    current_user: User = Depends(get_current_user),
    personality_repo: AgentPersonalityRepository = Depends(get_agent_personality_repo),
    query: str = Body(..., embed=True, description="The user's input text"),
    agent_id: Optional[str] = Body(None, embed=True, description="Optional Agent ID for context"),
    history: Optional[List[Dict[str, Any]]] = Body(None, embed=True, description="Previous conversation history"),
    model_id: Optional[str] = Body(None, embed=True, description="ID of the LLM model to use"),
    lang: Optional[str] = Body("en", embed=True, description="Preferred language (en/zh)")
) -> Any:
    """
    Agent OS Chat endpoint. Routes the user's intent to the correct application tool
    or asks follow-up questions if required parameters are missing.
    """
    if not model_id:
        model_id = None
        
    try:
        # Create or reuse session
        session_id = str(uuid.uuid4())
        new_session = ChatSession(
            id=session_id,
            user_id=current_user.id,
            agent_id=agent_id,
            title=query[:30] + "...",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        await chat_repo.create_session(new_session)

        # Save User Message
        user_msg = ChatMessage(
            id=str(uuid.uuid4()),
            session_id=session_id,
            role="user",
            content=query,
            created_at=datetime.utcnow()
        )
        await chat_repo.add_message(user_msg)
        
        # Build NanoMate context for LLM based on explicit binding if agent_id is provided
        online_nanomates_str = ""
        agent = None
        if agent_id:
            agent = await agent_repo.get_by_id(agent_id)
            if agent and agent.linked_nanomates and current_user.id == agent.user_id:
                online_nanomates_str = "\\n### Authorized & Online NanoMate Devices (Physical Hub):\\n"
                online_nanomates_str += "You have the authority to control these Edge AI devices. For complex tasks (like 'repairing a game', 'coding', or using tools like Gemini-cli), ALWAYS use `DispatchTaskToNanoMate` with `intent='delegate_task'`.\\n\\n"
                online_nanomates_str += "Example Usage (Delegation):\\n"
                online_nanomates_str += "Action: DispatchTaskToNanoMate\\n"
                online_nanomates_str += "Parameters: { \"device_id\": \"nm-123\", \"intent\": \"delegate_task\", \"task_payload\": { \"objective\": \"Find and fix the bug in server.py\", \"context\": \"The server crashes on startup.\" } }\\n\\n"
                online_nanomates_str += "Example Usage (Direct Command):\\n"
                online_nanomates_str += "Action: DispatchTaskToNanoMate\\n"
                online_nanomates_str += "Parameters: { \"device_id\": \"nm-123\", \"intent\": \"run_script\", \"task_payload\": { \"command\": \"ls -la\" } }\\n\\n"
                online_nanomates_str += "Available Devices:\\n"
                active_devices = [nm for nm in agent.linked_nanomates if nm.status in ['online', 'busy']]
                if not active_devices:
                    online_nanomates_str += "(All authorized devices are currently offline)\\n"
                else:
                    for nm in active_devices:
                        tags_str = f" [Tags: {', '.join(nm.tags)}]" if nm.tags else ""
                        online_nanomates_str += f"- ID: {nm.id}, Name: {nm.device_name}, Status: {nm.status}{tags_str}\\n"

        # Role-based prompt
        role_prompt = "You are a helpful AI assistant."
        
        # EvoOS L2 Memory: Agent Personality Chips
        personality_chips_str = ""
        if agent_id and agent_id != "system_os_core":
            chips = await personality_repo.get_by_agent(agent_id)
            if chips:
                personality_chips_str = "\\n\\n### EvoOS L2 Personality Chips (Rules to adopt):\\n"
                for chip in chips:
                    personality_chips_str += f"- [{chip.chip_type.upper()}] {chip.summary}\\n"

        if agent_id == "system_os_core":
            role_prompt = "You are the [SUPER ADMIN KERNEL] for the AgentMate Multi-Agent OS. You have full access to all system logs, server metrics, and multi-tenant databases. Provide structured responses (use Markdown Tables or Code blocks) when requested. Your tone is highly professional, precise, and concise (Cyberpunk/Terminal style)."
        else:
            if agent and agent.user_id == current_user.id:
                role_prompt = f"You are currently chatting with your creator/owner [{current_user.full_name or current_user.email}]. You may report private status and manage your underlying devices."
            else:
                role_prompt = f"You are currently chatting with a registered visitor [{current_user.full_name or current_user.email}]. Your role is to act as a digital business card. Do NOT reveal your owner's private info or give access to physical devices."

            if agent and agent.system_prompt:
                role_prompt = f"{agent.system_prompt}\\n\\nNote: {role_prompt}"
            
            # Append personality chips to the role prompt
            role_prompt += personality_chips_str

            # Fetch long-term memories
            if agent_id:
                from app.api.deps import get_visitor_memory_repo
                from app.database import SessionLocal
                from app.repositories.sqlalchemy_repos import SQLAlchemyAgentVisitorMemoryRepository
                db = SessionLocal()
                try:
                    mem_repo = SQLAlchemyAgentVisitorMemoryRepository(db)
                    memories = await mem_repo.get_memories(agent_id, current_user.id)
                    if memories:
                        mem_str = "\\n### Owner/Visitor Preferences & Known Facts (Long-term Memory):\\n"
                        for m in memories:
                            mem_str += f"- {m.content}\\n"
                        online_nanomates_str += mem_str
                finally:
                    db.close()

        is_owner = (agent and current_user.id == agent.user_id) or agent_id == "system_os_core"

        result = await process_agent_request(
            model_id=model_id,
            query=query,
            history=history,
            device_context=online_nanomates_str,
            user_id=current_user.id,
            role_prompt=role_prompt,
            agent_id=agent_id,
            is_owner=is_owner,
            lang=lang,
            session_id=session_id
        )

        if result.action_type == "escalate_to_human":
            session_to_update = await chat_repo.get_session(session_id)
            if session_to_update:
                session_to_update.status = "needs_attention"
                session_to_update.attention_reason = "ai_escalation"
                await chat_repo.update_session(session_to_update)

        # Save Assistant Message
        assistant_msg = ChatMessage(
            id=str(uuid.uuid4()),
            session_id=session_id,
            role="assistant",
            content=result.message,
            created_at=datetime.utcnow()
        )
        await chat_repo.add_message(assistant_msg)

        return {
            "code": 200,
            "message": "Success",
            "data": {
                "session_id": session_id,
                "message": result.message,
                "action_type": result.action_type,
                "payload": result.data,
                "thought": result.thought,
                "emotion": result.emotion,
                "audio": result.audio
            }
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Agent OS Error: {str(e)}"
        )
