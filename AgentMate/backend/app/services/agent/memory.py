from typing import List, Dict, Any
from pydantic import BaseModel, Field
from app.services.agent.resilience import call_llm_with_retry

class MemoryExtractionResult(BaseModel):
    facts: List[str] = Field(..., description="A list of distinct facts about the visitor's identity, preferences, or intent extracted from the chat.")

MEMORY_EXTRACT_PROMPT = """
You are a memory consolidation engine for an AI Agent.
Analyze the provided chat history between an AI Agent and a Visitor.
Your goal is to extract new, lasting facts about the Visitor that the Agent should remember for future encounters.

Examples of facts:
- Visitor's name or nickname.
- Visitor's professional background (e.g., "Visitor is a Python developer").
- Visitor's interests or hobbies.
- Visitor's specific preferences regarding the Agent or its owner.
- Visitor's specific intent or purpose for visiting (if it's a recurring theme).

Rules:
1. Only extract high-quality, distinct facts.
2. Avoid temporary or conversational filler.
3. Keep facts concise and in the third person (e.g., "Visitor likes...").
4. If no new lasting facts are found, return an empty list.

Chat History:
{history_text}

Output a raw JSON matching this schema:
{{
  "facts": ["fact1", "fact2", ...]
}}
"""

async def extract_visitor_memories(model_id: str, history: List[Dict[str, Any]]) -> List[str]:
    history_text = ""
    for msg in history:
        role = msg.get("role", "User")
        content = msg.get("content", "")
        history_text += f"{role}: {content}\\n"
    
    prompt = MEMORY_EXTRACT_PROMPT.format(history_text=history_text)
    
    try:
        result = await call_llm_with_retry(
            model_id=model_id,
            prompt=prompt,
            schema_model=MemoryExtractionResult
        )
        return result.facts
    except Exception as e:
        print(f"Error extracting visitor memories: {e}")
        return []
