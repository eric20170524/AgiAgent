from typing import List, Dict, Any

def build_context(query: str, history: List[Dict[str, Any]] = None, device_context: str = "", role_prompt: str = "") -> str:
    """
    Builds a structured prompt context from the user query, chat history, and active devices.
    This simulates the Perception Layer by summarizing and formatting inputs.
    """
    if history is None:
        history = []

    context = ""
    if role_prompt:
        context += f"### System Notice:\\n{role_prompt}\\n\\n"

    if device_context:
        context += device_context + "\\n"        
    if history:
        context += "### Chat History:\\n"
        # Only take the last 5 messages for context
        for msg in history[-5:]:
            role = msg.get("role", "User")
            content = msg.get("content", "")
            context += f"**{role}**: {content}\\n"
        context += "\\n"
        
    context += "### Current Query:\\n"
    context += f"**User**: {query}\\n"
    
    return context
