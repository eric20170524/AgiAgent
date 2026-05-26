import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

from app.database import SessionLocal
from app.models import AgentPersonality, ChatSession, ChatMessage
from app.services.agent.resilience import call_llm_with_retry
from app.services.agent.memory_l2 import SubconsciousStorage

logger = logging.getLogger("subconscious_engine")

class PersonalityChipSchema(BaseModel):
    chip_type: str = Field(..., description="Must be one of: 'value', 'aesthetic', 'logic'")
    summary: str = Field(..., description="A short, concise summary of the discovered trait (max 100 chars)")
    data: Dict[str, Any] = Field(..., description="Detailed JSON data about this personality trait, evidence, and rules to apply it.")
    weight: int = Field(default=1, description="Confidence or importance of this trait (1-5)")

class ReflectionResult(BaseModel):
    chips: List[PersonalityChipSchema] = Field(default_factory=list, description="List of personality chips extracted from the session")

REFLECTION_PROMPT = """
You are the Dream Engine (Subconscious) of an EvoOS Agent.
Your task is to reflect on a recent chat session between the Agent and its Human Creator (or User) to extract "Personality Chips".
These chips will permanently shape the Agent's future behavior, making it more like the Human Creator's digital twin or a perfectly aligned assistant.

Analyze the chat history and extract any strong preferences, rules, or traits demonstrated by the Human.
Focus on three types of chips:
1. "aesthetic": Tone, formatting preferences, conciseness, UI/UX aesthetics requested by the human. (e.g., "Always use bullet points", "Keep answers under 3 sentences")
2. "logic": Problem-solving approaches, technical stack preferences, specific methodologies. (e.g., "Prefers Python over Node.js", "Uses functional programming")
3. "value": Core values, boundaries, emotional boundaries, what the human cares about most. (e.g., "Prioritizes security over speed", "Hates small talk")

Rules:
- DO NOT extract facts about the human (like "Human's name is John"). You are extracting RULES and TRAITS for the AGENT to adopt.
- If no strong new traits are found, return an empty list of chips.
- Only extract high-confidence chips (weight 1 to 5).
- Output valid JSON matching the schema.

Chat History:
{history_text}
"""

async def run_session_reflection(model_id: str, session_id: str) -> List[PersonalityChipSchema]:
    """
    Reads a session, runs reflection via LLM, saves chips to the file system,
    and records them in the database.
    """
    db = SessionLocal()
    try:
        session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
        if not session or not session.agent_id:
            logger.warning(f"Session {session_id} not found or has no agent_id attached.")
            return []

        messages = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at).all()
        if not messages:
            return []

        history_text = ""
        for msg in messages:
            history_text += f"{msg.role}: {msg.content}\n"

        prompt = REFLECTION_PROMPT.format(history_text=history_text)
        
        logger.info(f"Running reflection for session {session_id} on agent {session.agent_id}...")
        
        # 1. Call LLM to extract chips
        result = await call_llm_with_retry(
            model_id=model_id,
            prompt=prompt,
            schema_model=ReflectionResult
        )
        
        if not result.chips:
            logger.info("No new personality chips found in this session.")
            return []

        # 2. Persist chips
        for chip_data in result.chips:
            # 2a. Save isolated file
            rel_file_path = SubconsciousStorage.save_chip(
                agent_id=session.agent_id,
                chip_type=chip_data.chip_type,
                data=chip_data.data
            )
            
            # 2b. Record in Database
            new_chip_record = AgentPersonality(
                agent_id=session.agent_id,
                chip_type=chip_data.chip_type,
                summary=chip_data.summary[:255],
                file_path=rel_file_path,
                weight=chip_data.weight
            )
            db.add(new_chip_record)
            
        db.commit()
        logger.info(f"Successfully saved {len(result.chips)} chips for agent {session.agent_id}.")
        return result.chips
        
    except Exception as e:
        logger.error(f"Error during subconscious reflection: {e}")
        db.rollback()
        return []
    finally:
        db.close()
