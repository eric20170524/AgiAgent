from typing import Any, List, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Body, Query
from app.api.deps import get_chat_repo, get_user_repo, get_agent_repo, get_current_user
from app.repositories.base import ChatRepository, UserRepository, AgentRepository
from app.models import ChatSession, ChatMessage, User
from pydantic import BaseModel
import uuid
from datetime import datetime
from app.services.agent.subconscious import run_session_reflection

router = APIRouter()

class ReflectionResponse(BaseModel):
    status: str
    message: str
    chips_extracted: int

@router.post("/{session_id}/reflect", response_model=ReflectionResponse, summary="Trigger subconscious reflection on a session")
async def trigger_subconscious_reflection(
    session_id: str,
    chat_repo: ChatRepository = Depends(get_chat_repo),
    agent_repo: AgentRepository = Depends(get_agent_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    """
    EvoOS L2 Memory: 触发一次“潜意识反思”，提炼性格芯片。
    """
    session = await chat_repo.get_session_by_id(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    # Check ownership
    agent = await agent_repo.get_by_id(session.agent_id)
    if not agent or agent.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to reflect on this agent's session")
    
    # Run the reflection logic using system default provider's model
    extracted_chips = await run_session_reflection("", session_id)    
    return ReflectionResponse(
        status="success",
        message=f"Reflection completed. Extracted {len(extracted_chips)} chips.",
        chips_extracted=len(extracted_chips)
    )

@router.get("/recent-agents", response_model=List[Dict[str, Any]], summary="List recently interacted agents")
async def list_recent_agents(
    chat_repo: ChatRepository = Depends(get_chat_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    results = await chat_repo.get_recent_interacted_agents(current_user.id)
    return [
        {
            "agent": {
                "id": r["agent"].id,
                "name": r["agent"].name,
                "avatar_id": r["agent"].avatar_id,
                "creator_name": r["agent"].user.full_name if r["agent"].user else None,
            },
            "last_message": r["last_message"],
            "updated_at": r["updated_at"]
        }
        for r in results
    ]

@router.get("/inbox", response_model=List[Dict[str, Any]], summary="Get all sessions for agents owned by the current user")
async def get_inbox(
    status: Optional[str] = Query("needs_attention", description="Filter by status: active, needs_attention, resolved. Pass 'all' for no filter."),
    chat_repo: ChatRepository = Depends(get_chat_repo),
    agent_repo: AgentRepository = Depends(get_agent_repo),
    user_repo: UserRepository = Depends(get_user_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    # 1. Get all agents owned by this user
    my_agents = await agent_repo.get_all(current_user.id)
    agent_ids = [a.id for a in my_agents]
    
    if not agent_ids:
        return []
    
    # 2. Get all sessions for these agents
    sessions = await chat_repo.get_agent_sessions(agent_ids, status=status)
    
    # 3. Enhance with last message and visitor info
    results = []
    for s in sessions:
        # Get the 50 most recent messages for this session
        messages = await chat_repo.get_messages(s.id, limit=50)
        has_leave_message = any(m.is_leave_message for m in messages)
        
        visitor = await user_repo.get_by_id(s.user_id)
        
        results.append({
            "id": s.id,
            "agent_id": s.agent_id,
            "agent_name": next((a.name for a in my_agents if a.id == s.agent_id), "Unknown"),
            "status": s.status,
            "attention_reason": s.attention_reason,
            "human_takeover": s.human_takeover,
            "visitor": {
                "id": visitor.id if visitor else s.user_id,
                "name": (visitor.full_name or visitor.email) if visitor else "Anonymous Visitor",
            },
            "last_message": messages[-1].content if messages else None,
            "has_leave_message": has_leave_message,
            "updated_at": s.updated_at
        })
    return results

@router.put("/inbox/{session_id}/resolve", response_model=Dict[str, Any], summary="Mark a session as resolved")
async def resolve_session(
    session_id: str,
    chat_repo: ChatRepository = Depends(get_chat_repo),
    agent_repo: AgentRepository = Depends(get_agent_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    session = await chat_repo.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    # Check ownership
    agent = await agent_repo.get_by_id(session.agent_id)
    if not agent or (agent.user_id != current_user.id and current_user.role != "admin" and current_user.id != "root_mate"):
        raise HTTPException(status_code=403, detail="Not authorized")
        
    session.status = "resolved"
    await chat_repo.update_session(session)
    return {"message": "Session resolved successfully"}

@router.post("/inbox/{session_id}/reply", response_model=Dict[str, Any], summary="Send a human reply and takeover the session")
async def reply_session(
    session_id: str,
    content: str = Body(..., embed=True),
    chat_repo: ChatRepository = Depends(get_chat_repo),
    agent_repo: AgentRepository = Depends(get_agent_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    session = await chat_repo.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    # Check ownership
    agent = await agent_repo.get_by_id(session.agent_id)
    if not agent or (agent.user_id != current_user.id and current_user.role != "admin" and current_user.id != "root_mate"):
        raise HTTPException(status_code=403, detail="Not authorized")
        
    # Update session status
    session.human_takeover = True
    session.status = "active" # Reset from needs_attention
    await chat_repo.update_session(session)
    
    # Add human message to chat
    # Note: We use role="assistant" but we could add metadata to distinguish human vs AI
    # For now, we format it slightly to indicate it's from the human
    msg = ChatMessage(
        session_id=session.id,
        role="model",
        content=content
    )
    await chat_repo.add_message(msg)
    
    return {
        "message": "Reply sent successfully",
        "chat_message": {
            "id": msg.id,
            "role": msg.role,
            "content": msg.content,
            "created_at": msg.created_at
        }
    }

@router.get("/agents/{agent_id}/latest-session", response_model=Dict[str, Any], summary="Get the latest session and its messages for an agent")
async def get_latest_session(
    agent_id: str,
    chat_repo: ChatRepository = Depends(get_chat_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    sessions = await chat_repo.get_user_sessions(current_user.id)
    # Filter by agent_id and sort by updated_at descending
    agent_sessions = sorted([s for s in sessions if s.agent_id == agent_id], key=lambda x: x.updated_at, reverse=True)
    if not agent_sessions:
        # Create a new session
        session_id = f"ws_session_{uuid.uuid4().hex[:8]}"
        new_session = ChatSession(
            id=session_id,
            user_id=current_user.id,
            agent_id=agent_id,
            title=f"Chat {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        await chat_repo.create_session(new_session)
        return {"id": session_id}
    
    return {"id": agent_sessions[0].id}

@router.get("/sessions", response_model=List[Dict[str, Any]], summary="List all chat sessions for the current user")
async def list_sessions(
    user_id: Optional[str] = Query(None, description="Filter by user ID (Admin only)"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    chat_repo: ChatRepository = Depends(get_chat_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    target_user_id = current_user.id
    if (current_user.role == "admin" or current_user.id == "root_mate") and user_id is not None:
        target_user_id = user_id

    sessions = await chat_repo.get_user_sessions(target_user_id, limit=limit, offset=offset)
    return [
        {
            "id": s.id,
            "title": s.title,
            "user_id": s.user_id,
            "agent_id": s.agent_id,
            "created_at": s.created_at,
            "updated_at": s.updated_at
        }
        for s in sessions
    ]

@router.post("/sessions", response_model=Dict[str, Any], summary="Create a new chat session")
async def create_session(
    chat_repo: ChatRepository = Depends(get_chat_repo),
    current_user: User = Depends(get_current_user),
    title: Optional[str] = Body(None, embed=True)
) -> Any:
    session_id = str(uuid.uuid4())
    new_session = ChatSession(
        id=session_id,
        user_id=current_user.id,
        title=title or f"Chat {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    created = await chat_repo.create_session(new_session)
    return {
        "id": created.id,
        "title": created.title,
        "message": "Session created successfully"
    }

@router.get("/sessions/{session_id}/messages", response_model=List[Dict[str, Any]], summary="Get all messages for a session")
async def get_messages(
    session_id: str,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    chat_repo: ChatRepository = Depends(get_chat_repo)
) -> Any:
    messages = await chat_repo.get_messages(session_id, limit=limit, offset=offset)
    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "tool_calls": m.tool_calls,
            "created_at": m.created_at
        }
        for m in messages
    ]
