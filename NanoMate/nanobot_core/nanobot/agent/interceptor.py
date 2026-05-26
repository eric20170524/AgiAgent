"""RBAC Pre-flight Interceptor for NanoMate."""

import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from loguru import logger
from nanobot.agent.memory import MemoryStore

class PreflightInterceptor:
    """
    Intercepts incoming AgentMate commands before they reach the main LLM.
    Uses Profile and VectorDB to make fast AUTO_ACCEPT/AUTO_REJECT decisions.
    """
    
    def __init__(self, memory_store: MemoryStore, provider: Any = None, model: str = None):
        self.memory_store = memory_store
        self.provider = provider
        self.model = model

    async def check(self, intent: str, payload: Any, sender: str) -> Tuple[str, Optional[str], Any]:
        """
        Perform the pre-flight check.
        Returns: (decision, reason, payload)
        Decisions: "AUTO_ACCEPT", "AUTO_REJECT", "PASS_TO_AGENT"
        """
        logger.info(f"[INTERCEPTOR] Intercepting intent: {intent} from {sender}")
        
        # 1. Check Layer 1: Profile (Hard Rules)
        profile = self.memory_store.read_profile()
        rules = profile.get("rules", {})
        
        # Check explicit blacklist/whitelist based on intent
        if intent in rules.get("auto_reject_intents", []):
            return "AUTO_REJECT", f"Intent '{intent}' is explicitly blacklisted in user profile.", payload
        
        if intent in rules.get("auto_accept_intents", []):
            return "AUTO_ACCEPT", f"Intent '{intent}' is explicitly whitelisted in user profile.", payload

        # 2. Check Layer 3: Vector DB (Historical context/Deep preferences)
        # Convert intent + payload to a search query
        search_query = f"My policy on {intent} with {json.dumps(payload)}"
        
        # Minimal fake embedding to match our SimpleVectorDB (MVP)
        # In production, we would use self.provider.embed(search_query)
        fake_embedding = [0.1] * 128
        relevant_memories = self.memory_store.vector_db.search(fake_embedding, top_k=2, threshold=0.8)
        
        if relevant_memories:
            logger.info(f"[INTERCEPTOR] Found {len(relevant_memories)} relevant memories for decision.")
            # If we find a very strong memory, we can use it. 
            # For MVP, we'll pass to a "Fast LLM" check if available, otherwise PASS_TO_AGENT.
            if self.provider and self.model:
                decision, reason = await self._llm_fast_decision(intent, payload, relevant_memories)
                return decision, reason, payload

        return "PASS_TO_AGENT", "No clear automated rule found. Passing to main agent.", payload

    async def _llm_fast_decision(self, intent: str, payload: Any, memories: list) -> Tuple[str, Optional[str]]:
        """Use a very cheap/fast LLM call to decide based on recalled memories."""
        memory_text = "\n".join([f"- {m['text']}" for m in memories])
        
        prompt = f"""You are a security guard for an AI Agent. 
Decide if the following request should be AUTO_ACCEPT, AUTO_REJECT, or PASS_TO_AGENT based on the User's memories.

User Memories:
{memory_text}

Incoming Request:
Intent: {intent}
Payload: {json.dumps(payload)}

Decision rules:
- AUTO_ACCEPT: Only if it clearly matches a 'always allow' preference.
- AUTO_REJECT: Only if it clearly conflicts with a 'never allow' or 'busy' preference.
- PASS_TO_AGENT: If unsure or requires human nuance.

Return ONLY a JSON object: {{"decision": "...", "reason": "..."}}"""

        try:
            # Note: We use a low temperature and max tokens for speed
            response = await self.provider.chat(
                messages=[{"role": "user", "content": prompt}],
                model=self.model,
                temperature=0,
                max_tokens=100
            )
            
            # Simple parsing of the JSON response
            import json_repair
            data = json_repair.loads(response.content)
            decision = data.get("decision", "PASS_TO_AGENT")
            reason = data.get("reason", "Fast LLM decision")
            
            logger.info(f"[INTERCEPTOR] Fast decision: {decision} ({reason})")
            return decision, reason
        except Exception as e:
            logger.error(f"[INTERCEPTOR] Fast decision failed: {e}")
            return "PASS_TO_AGENT", "Error in fast decision logic."
