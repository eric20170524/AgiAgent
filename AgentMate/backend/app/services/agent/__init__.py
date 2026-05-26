from typing import List, Dict, Any
import logging
import json
from .perception import build_context
from .decision import make_decision
from .execution import execute_decision, ExecutionResult

logger = logging.getLogger("agent_init")

async def process_agent_request(model_id: str, query: str, history: List[Dict[str, Any]] = None, voice_id: str = None, device_context: str = "", user_id: str = "mock_user", role_prompt: str = "", agent_id: str = None, is_owner: bool = False, lang: str = "en", session_id: str = None) -> ExecutionResult:
    max_iter = 3
    curr_iter = 0
    c_query = query
    c_hist = history or []

    while curr_iter < max_iter:
        context = build_context(c_query, c_hist, device_context, role_prompt)
        decision = await make_decision(model_id, context, is_owner=is_owner)
        result = await execute_decision(decision, voice_id, user_id, agent_id, lang=lang, session_id=session_id)
        result.thought = decision.thought

        if getattr(decision, "payload", None) and hasattr(decision.payload, "tool_call"):
            tool_name = decision.payload.tool_call.tool_name
            
            # Special handling for Playwright Automation (retry on failure)
            if tool_name == "PlaywrightAutomation":
                status = result.data.get("status") if result.data else "failed"
                if status == "failed":
                    err = str(result.data.get("response", ""))
                    logger.warning("Tool failed, triggering ReAct")
                    c_hist.append({"role": "assistant", "content": f"[Tried to execute {tool_name}]"})
                    c_query = f"Error: {err} Please fix the script."
                    curr_iter += 1
                    continue
                else:
                    logger.info("Tool executed successfully.")
                    if hasattr(result, "message"):
                        # Success message is already localized in execute_decision
                        pass
                    break
            
            # Special handling for Kernel System Tools (format output via LLM)
            elif tool_name in ["ReadSystemLogs", "CheckSystemMetrics", "QueryDatabaseStats", "ListOnlineNanoMates"]:
                if tool_name == "ListOnlineNanoMates":
                    devices = result.data.get("response", {}).get("devices", [])
                    raw_output = f"Online NanoMate Devices:\n" + json.dumps(devices, indent=2)
                else:
                    raw_output = result.data.get("raw_output", str(result.data))
                
                c_hist.append({"role": "assistant", "content": f"[Executed {tool_name}]"})
                c_query = f"Tool returned:\n{raw_output}\n\nPlease format this data into a clear Markdown response for the user. If it's a list of devices, use a Markdown table with columns for ID, Name, Status, and Tags."
                curr_iter += 1
                continue
                
        break
    return result

async def process_agent_callback(model_id: str, payload: Dict[str, Any], voice_id: str = None, user_id: str = "mock_user", lang: str = "en", session_id: str = None, is_progress: bool = False, history: List[Dict[str, Any]] = None) -> ExecutionResult:
    """
    Handles callbacks from NanoMate devices.
    Uses the LLM to summarize the execution result and reply to the human.
    """
    from .perception import build_context
    
    # 1. Perception Layer: Build context for callback
    if is_progress:
        base_query = f"A NanoMate device has reported a progress update. Here is the payload:\n{payload}\n\nCRITICAL INSTRUCTION: You MUST translate or summarize this progress very briefly (UNDER 5 WORDS) in the user's language based on the chat history. DO NOT write long explanations. Choose ReplyToHuman tool to echo this brief text to the user."
    else:
        base_query = f"A NanoMate device has completed a task. Here is the callback payload:\n{payload}\n\nPlease summarize this result naturally in the same language as the chat history. Decide whether to just chat the summary to the user or use a tool if further action is needed."
    
    # Anti-hallucination injection
    payload_str = str(payload)
    if any(marker in payload_str for marker in ["CRITICAL_SYSTEM_ERROR", "Error calling LLM:", "litellm.", "Exception:", "Traceback (most recent"]):
        base_query += "\n\nCRITICAL INSTRUCTION: The payload contains a SYSTEM ERROR. You MUST stop the task and output the technical error details exactly as they appear in the payload IN THE USER'S LANGUAGE. DO NOT hallucinate or use polite excuses like 'experiencing high load' or 'network is busy'. Tell the user exactly what went wrong technically."

    context = build_context(query=base_query, history=history)

    # 2. Decision Layer: LLM decides what to do based on the callback context
    decision = await make_decision(model_id, context)

    # 3. Execution Layer: Perform the action
    result = await execute_decision(decision, voice_id, user_id, lang=lang, session_id=session_id)

    # Attach thought process for observability
    result.thought = decision.thought

    return result
