from typing import Any, List, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Body
from app.api.deps import get_agent_repo, get_nanomate_repo, get_current_user
from app.repositories.base import AgentRepository, NanoMateDeviceRepository
from app.models import Agent, User
from app.services.llm_universal import LlmUniversal
import uuid
from datetime import datetime

router = APIRouter()

def serialize_agent(agent: Agent) -> Dict[str, Any]:
    return {
        "id": agent.id,
        "name": agent.name,
        "description": agent.description,
        "system_instruction": agent.system_prompt,
        "avatar_id": agent.avatar_id,
        "voice_id": agent.voice_id,
        "greeting": agent.greeting,
        "suggested_questions": agent.suggested_questions,
        "is_active": agent.is_active,
        "is_public": agent.is_public,
        "creator_name": agent.user.full_name or agent.user.email if agent.user else None,
        "linked_nanomate_ids": [n.id for n in agent.linked_nanomates] if agent.linked_nanomates else [],
        "created_at": agent.created_at,
        "updated_at": agent.updated_at
    }

@router.get("", response_model=List[Dict[str, Any]], summary="List all agents")
async def list_agents(
    agent_repo: AgentRepository = Depends(get_agent_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    user_id = "all" if current_user.role == "admin" or current_user.id == "root_mate" else current_user.id
    agents = await agent_repo.get_all(user_id)
    return [serialize_agent(a) for a in agents]

@router.post("", response_model=Dict[str, Any], summary="Create a new agent")
async def create_agent(
    agent_repo: AgentRepository = Depends(get_agent_repo),
    nanomate_repo: NanoMateDeviceRepository = Depends(get_nanomate_repo),
    current_user: User = Depends(get_current_user),
    name: str = Body(..., embed=True),
    description: Optional[str] = Body(None, embed=True),
    system_instruction: Optional[str] = Body(None, embed=True),
    avatar_id: Optional[str] = Body(None, embed=True),
    voice_id: Optional[str] = Body(None, embed=True),
    greeting: Optional[str] = Body(None, embed=True),
    suggested_questions: Optional[List[str]] = Body(None, embed=True),
    is_public: Optional[bool] = Body(False, embed=True),
    linked_nanomate_ids: Optional[List[str]] = Body(None, embed=True)
) -> Any:
    nanomates = []
    if linked_nanomate_ids is not None:
        for nid in linked_nanomate_ids:
            nm = await nanomate_repo.get_by_id(nid)
            if nm: nanomates.append(nm)

    avatar_id = None if avatar_id == "" else avatar_id
    voice_id = None if voice_id == "" else voice_id

    new_agent = Agent(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        name=name,
        description=description,
        system_prompt=system_instruction,
        avatar_id=avatar_id,
        voice_id=voice_id,
        greeting=greeting,
        suggested_questions=suggested_questions,
        is_active=True,
        is_public=is_public,
        linked_nanomates=nanomates,
        created_at=datetime.utcnow()
    )
    created = await agent_repo.create(new_agent)
    return serialize_agent(created)

@router.get("/starred/me", response_model=List[Dict[str, Any]], summary="List starred agents")
async def list_starred_agents(
    agent_repo: AgentRepository = Depends(get_agent_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    agents = await agent_repo.get_starred_agents(current_user.id)
    return [serialize_agent(a) for a in agents]

@router.post("/{agent_id}/star", summary="Star an agent")
async def star_agent(
    agent_id: str,
    agent_repo: AgentRepository = Depends(get_agent_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    success = await agent_repo.star_agent(current_user.id, agent_id)
    if not success:
        raise HTTPException(status_code=404, detail="Agent not found")
    return {"message": "Agent starred successfully"}

@router.delete("/{agent_id}/star", summary="Unstar an agent")
async def unstar_agent(
    agent_id: str,
    agent_repo: AgentRepository = Depends(get_agent_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    success = await agent_repo.unstar_agent(current_user.id, agent_id)
    if not success:
        raise HTTPException(status_code=404, detail="Agent not found")
    return {"message": "Agent unstarred successfully"}

@router.get("/discover", response_model=List[Dict[str, Any]], summary="Get random discoverable agents")
async def discover_agents(
    limit: int = 6,
    agent_repo: AgentRepository = Depends(get_agent_repo)
) -> Any:
    agents = await agent_repo.get_discoverable_agents(limit=limit)
    return [serialize_agent(a) for a in agents]

@router.get("/{agent_id}", response_model=Dict[str, Any], summary="Get agent details")
async def get_agent(
    agent_id: str,
    agent_repo: AgentRepository = Depends(get_agent_repo)
) -> Any:
    agent = await agent_repo.get_by_id(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    
    return serialize_agent(agent)

@router.put("/{agent_id}", response_model=Dict[str, Any], summary="Update agent")
async def update_agent(
    agent_id: str,
    agent_repo: AgentRepository = Depends(get_agent_repo),
    nanomate_repo: NanoMateDeviceRepository = Depends(get_nanomate_repo),
    current_user: User = Depends(get_current_user),
    name: Optional[str] = Body(None, embed=True),
    description: Optional[str] = Body(None, embed=True),
    system_instruction: Optional[str] = Body(None, embed=True),
    avatar_id: Optional[str] = Body(None, embed=True),
    voice_id: Optional[str] = Body(None, embed=True),
    greeting: Optional[str] = Body(None, embed=True),
    suggested_questions: Optional[List[str]] = Body(None, embed=True),
    is_active: Optional[bool] = Body(None, embed=True),
    is_public: Optional[bool] = Body(None, embed=True),
    linked_nanomate_ids: Optional[List[str]] = Body(None, embed=True)
) -> Any:
    agent = await agent_repo.get_by_id(agent_id)
    if not agent:
        # Create a new agent if it doesn't exist (Upsert logic for mock agents)
        nanomates = []
        if linked_nanomate_ids is not None:
            for nid in linked_nanomate_ids:
                nm = await nanomate_repo.get_by_id(nid)
                if nm: nanomates.append(nm)

        new_agent = Agent(
            id=agent_id,
            user_id=current_user.id,
            name=name or "New Agent",
            description=description,
            system_prompt=system_instruction,
            avatar_id=None if avatar_id == "" else avatar_id,
            voice_id=None if voice_id == "" else voice_id,
            greeting=greeting,
            suggested_questions=suggested_questions,
            is_active=is_active if is_active is not None else True,
            is_public=is_public if is_public is not None else False,
            linked_nanomates=nanomates,
            created_at=datetime.utcnow()
        )
        updated = await agent_repo.create(new_agent)
        return serialize_agent(updated)
        
    if agent.user_id != current_user.id and current_user.role != "admin" and current_user.id != "root_mate":
        raise HTTPException(status_code=403, detail="Forbidden")
    
    if name is not None: agent.name = name
    if description is not None: agent.description = description
    if system_instruction is not None: agent.system_prompt = system_instruction
    if avatar_id is not None: agent.avatar_id = None if avatar_id == "" else avatar_id
    if voice_id is not None: agent.voice_id = None if voice_id == "" else voice_id
    if greeting is not None: agent.greeting = greeting
    if suggested_questions is not None: agent.suggested_questions = suggested_questions
    if is_active is not None: agent.is_active = is_active
    if is_public is not None: agent.is_public = is_public
    
    if linked_nanomate_ids is not None:
        nanomates = []
        for nid in linked_nanomate_ids:
            nm = await nanomate_repo.get_by_id(nid)
            if nm: nanomates.append(nm)
        agent.linked_nanomates = nanomates
    
    updated = await agent_repo.update(agent)
    return serialize_agent(updated)

@router.post("/generate-prompt", response_model=Dict[str, Any], summary="Generate System Prompt via LLM")
async def generate_prompt(
    current_user: User = Depends(get_current_user),
    description: str = Body(..., embed=True),
    name: Optional[str] = Body(None, embed=True)
) -> Any:
    prompt_instruction = f"""
    You are an expert AI persona designer. Based on the following role description, create a detailed and highly effective 'System Instruction' (Prompt) for an AI assistant.
    The instruction should define the agent's identity, tone, knowledge base, behavior, and any limitations. It should be written in the first person ("You are...").
    If the description is in Chinese, generate the prompt in Chinese. If it's in English, use English.
    
    Agent Name: {name or 'Unnamed'}
    Role Description: {description}
    
    Return ONLY the raw generated prompt text. Do not include introductory or concluding remarks.
    """
    
    try:
        result = await LlmUniversal.execute("", prompt_instruction)
        return {"prompt": result.content.strip()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{agent_id}", summary="Delete agent")
async def delete_agent(
    agent_id: str,
    agent_repo: AgentRepository = Depends(get_agent_repo),
    current_user: User = Depends(get_current_user)
) -> Any:
    agent = await agent_repo.get_by_id(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    if agent.user_id != current_user.id and current_user.role != "admin" and current_user.id != "root_mate":
        raise HTTPException(status_code=403, detail="Forbidden")
        
    success = await agent_repo.delete(agent_id)
    if not success:
        raise HTTPException(status_code=404, detail="Agent not found")
    return {"message": "Agent deleted successfully"}
