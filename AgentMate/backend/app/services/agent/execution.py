import urllib.parse
import uuid
import json
import logging
from app.services.agent.schema import AgentDecision
from app.services.agent.tools import TOOL_REGISTRY
from app.services.tts import tts_service
from app.services.mqtt import mqtt_service
from app.core.i18n_messages import get_message

logger = logging.getLogger("agent_execution")

class ExecutionResult:
    def __init__(self, message: str, action_type: str, data: dict = None, emotion: str = "neutral", audio: str = None):
        self.message = message
        self.action_type = action_type
        self.data = data or {}
        self.emotion = emotion
        self.audio = audio

async def execute_decision(decision: AgentDecision, voice_id: str = None, user_id: str = "mock_user", agent_id: str = None, lang: str = "en", session_id: str = None) -> ExecutionResult:
    """
    Executes the decision made by the Agent OS.
    If the action is EXECUTE_TOOL, it builds a frontend entry URL or dispatches via MQTT.
    """
    action_type = decision.action_type
    payload = decision.payload
    emotion = getattr(payload, "emotion", "neutral")
    
    logger.info(f"execute_decision: action_type={action_type}, user_id={user_id}, lang={lang}, session_id={session_id}")
    
    # Determine voice name
    voice_name = voice_id if voice_id else "Kore"
    
    if action_type == "CHAT":
        audio = await tts_service.generate_speech(payload.response, voice_name=voice_name)
        return ExecutionResult(
            message=payload.response,
            action_type="chat",
            emotion=emotion,
            audio=audio
        )
        
    elif action_type == "ASK_USER":
        # Compile questions for missing parameters
        # We now trust the LLM to generate these in the correct language
        missing_msg = ""
        for i, param in enumerate(payload.missing_params):
            missing_msg += f"{param.question}"
            if i < len(payload.missing_params) - 1:
                missing_msg += "\n"
            
        audio = await tts_service.generate_speech(missing_msg, voice_name=voice_name)
        return ExecutionResult(
            message=missing_msg,
            action_type="ask_user",
            data={"tool": payload.tool_name, "missing": [p.dict() for p in payload.missing_params]},
            emotion=emotion,
            audio=audio
        )
        
    elif action_type == "EXECUTE_TOOL":
        tool_call = payload.tool_call
        tool_name = tool_call.tool_name
        params = tool_call.parameters
        
        logger.info(f"execute_decision: EXECUTE_TOOL name={tool_name}, params={params}")
        
        # Check if the tool exists in our registry
        if tool_name not in TOOL_REGISTRY:
            msg = get_message("tool_not_registered", lang=lang, tool_name=tool_name)
            audio = await tts_service.generate_speech(msg, voice_name=voice_name)
            return ExecutionResult(
                message=msg,
                action_type="chat",
                emotion="sad",
                audio=audio
            )
            
        if tool_name == "EscalateToHuman":
            reason = params.get("reason", "unknown")
            summary = params.get("summary", "")
            msg = get_message("escalate_human", lang=lang, reason=reason)
            audio = await tts_service.generate_speech(msg, voice_name=voice_name)
            
            return ExecutionResult(
                message=msg,
                action_type="escalate_to_human",
                data={
                    "tool_name": tool_name,
                    "reason": reason,
                    "summary": summary
                },
                emotion="worried",
                audio=audio
            )
            
        # Handle Weather and WebSearch tools (External APIs)
        
        # System OS Core Tools
        if tool_name == "ReadSystemLogs":
            lines = params.get("lines", 50)
            try:
                log_path = "logs/agentmate.log"
                import os
                if not os.path.exists(log_path):
                    raw_output = get_message("log_not_found", lang=lang, log_path=log_path)
                else:
                    with open(log_path, "r", encoding="utf-8") as lf:
                        all_lines = lf.readlines()
                        raw_output = "".join(all_lines[-lines:])
            except Exception as e:
                raw_output = f"Error reading logs: {e}"
            return ExecutionResult(message=get_message("read_logs_success", lang=lang), action_type="read_system_logs", data={"raw_output": raw_output}, emotion="neutral")

        if tool_name == "CheckSystemMetrics":
            import psutil
            try:
                cpu = psutil.cpu_percent(interval=1)
                mem = psutil.virtual_memory()
                disk = psutil.disk_usage('/')
                raw_output = f"CPU Usage: {cpu}%\nMemory Usage: {mem.percent}% (Used: {mem.used / (1024**3):.2f}GB / Total: {mem.total / (1024**3):.2f}GB)\nDisk Usage: {disk.percent}% (Free: {disk.free / (1024**3):.2f}GB)"
            except Exception as e:
                raw_output = f"Error reading metrics: {e}"
            return ExecutionResult(message=get_message("metrics_retrieved", lang=lang), action_type="check_system_metrics", data={"raw_output": raw_output}, emotion="neutral")

        if tool_name == "QueryDatabaseStats":
            try:
                from app.database import SessionLocal
                from app.models import User, Agent, Avatar, NanoMateDevice
                db = SessionLocal()
                try:
                    users_count = db.query(User).count()
                    agents_count = db.query(Agent).count()
                    avatars_count = db.query(Avatar).count()
                    devices_count = db.query(NanoMateDevice).count()
                    raw_output = get_message("db_summary", lang=lang, users=users_count, agents=agents_count, avatars=avatars_count, devices=devices_count)
                finally:
                    db.close()
            except Exception as e:
                raw_output = f"Error querying database: {e}"
            return ExecutionResult(message=get_message("db_stats_retrieved", lang=lang), action_type="query_database_stats", data={"raw_output": raw_output}, emotion="neutral")

        if tool_name in ["Weather", "WebSearch"]:
            import requests
            
            if tool_name == "Weather":
                location = params.get("location", "Unknown")
                try:
                    # wttr.in format 3 returns a simple one-line string, format j1 is json
                    url = f"https://wttr.in/{urllib.parse.quote(location)}?format=3"
                    resp = requests.get(url, timeout=5)
                    weather_str = resp.text.strip()
                    if resp.status_code == 200 and weather_str:
                        msg = get_message("weather_report", lang=lang, weather_str=weather_str)
                        response_data = {"location": location, "result": weather_str}
                    else:
                        raise ValueError("Invalid response from wttr.in")
                except Exception as e:
                    logger.error(f"Weather API error: {e}")
                    msg = get_message("weather_error", lang=lang, location=location)
                    response_data = {"location": location, "error": str(e)}
                    
            else: # WebSearch (Wikipedia OpenSearch)
                query = params.get("query", "")
                max_results = params.get("max_results", 3)
                try:
                    url = f"https://en.wikipedia.org/w/api.php?action=opensearch&search={urllib.parse.quote(query)}&limit={max_results}&namespace=0&format=json"
                    headers = {"User-Agent": "AgentMate/1.0"}
                    resp = requests.get(url, headers=headers, timeout=5).json()
                    
                    # Wikipedia opensearch returns: [query, [titles], [snippets], [links]]
                    titles = resp[1]
                    snippets = resp[2]
                    links = resp[3]
                    
                    results = []
                    for i in range(len(titles)):
                        results.append({
                            "title": titles[i],
                            "snippet": snippets[i],
                            "link": links[i]
                        })
                        
                    if results:
                        msg = get_message("search_results", lang=lang, count=len(results), query=query)
                    else:
                        msg = get_message("search_no_results", lang=lang, query=query)
                    response_data = {"query": query, "results": results}
                except Exception as e:
                    logger.error(f"WebSearch API error: {e}")
                    msg = get_message("search_error", lang=lang, query=query)
                    response_data = {"query": query, "error": str(e)}
            
            audio = await tts_service.generate_speech(msg, voice_name=voice_name)
            return ExecutionResult(
                message=msg,
                action_type="tool_output",
                data={
                    "tool_name": tool_name,
                    "parameters": params,
                    "response": response_data,
                    "status": "completed" if "error" not in response_data else "failed"
                },
                emotion=emotion if "error" not in response_data else "worried",
                audio=audio
            )

        # Handle specialized NanoMate/Agent tools natively via MQTT
        if tool_name in ["DispatchTaskToNanoMate", "BroadcastTask", "SendMessageToAgent", "ReplyToHuman", "ListOnlineNanoMates"]:
            from app.services.agent.nanomate_tools import (
                list_online_nanomates, dispatch_task_to_nanomate, 
                broadcast_task, send_message_to_agent, reply_to_human
            )
            
            task_id = None
            response_data = None
            
            if tool_name == "ListOnlineNanoMates":
                online_devices = await list_online_nanomates(user_id)
                msg = get_message("devices_found", lang=lang, count=len(online_devices))
                response_data = {"devices": online_devices}
            elif tool_name == "DispatchTaskToNanoMate":
                task_id = await dispatch_task_to_nanomate(
                    user_id, params.get("device_id"), params.get("intent", ""), params.get("task_payload", {}), agent_id, session_id
                )
                msg = get_message("task_dispatched", lang=lang, device_id=params.get('device_id'))
            elif tool_name == "BroadcastTask":
                task_id = await broadcast_task(user_id, params.get("intent", ""), params.get("task_payload", {}), agent_id, session_id)
                msg = get_message("broadcast_success", lang=lang)
            elif tool_name == "SendMessageToAgent":
                task_id = send_message_to_agent(user_id, params.get("target_agent_id"), params.get("message", ""))
                msg = get_message("message_sent", lang=lang, target_id=params.get('target_agent_id'))
            elif tool_name == "ReplyToHuman":
                response_data = reply_to_human(user_id, params.get("human_id", user_id), params.get("message", ""))
                msg = params.get("message", "Sent.")
            
            audio = await tts_service.generate_speech(msg, voice_name=voice_name)
            
            return ExecutionResult(
                message=msg,
                action_type="backend_tool_exec",
                data={
                    "task_id": task_id,
                    "tool_name": tool_name,
                    "parameters": params,
                    "response": response_data,
                    "status": "completed" if response_data else "published"
                },
                emotion=emotion,
                audio=audio
            )


        if tool_name == "PlaywrightAutomation":
            import tempfile
            import os
            import asyncio
            
            script_content = params.get("script_content", "")
            timeout = params.get("timeout", 30)
            
            with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
                f.write(script_content)
                temp_file_name = f.name
            
            try:
                logger.info(f"Running Playwright script: {temp_file_name} with timeout {timeout}")
                # We use asyncio subprocess to execute it and capture output
                proc = await asyncio.create_subprocess_exec(
                    "python3", temp_file_name,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                
                try:
                    stdout_bytes, stderr_bytes = await asyncio.wait_for(proc.communicate(), timeout=timeout)
                except asyncio.TimeoutError:
                    proc.kill()
                    stdout_bytes, stderr_bytes = await proc.communicate()
                    return ExecutionResult(
                        message=get_message("playwright_timeout", lang=lang, timeout=timeout),
                        action_type="tool_output",
                        data={"tool_name": tool_name, "parameters": params, "response": "TimeoutError", "status": "failed"},
                        emotion="worried",
                        audio=None
                    )
                finally:
                    # Clean up
                    if os.path.exists(temp_file_name):
                        os.unlink(temp_file_name)
                        
                stdout_str = stdout_bytes.decode('utf-8')
                stderr_str = stderr_bytes.decode('utf-8')
                combined_output = f"STDOUT:\n{stdout_str}\nSTDERR:\n{stderr_str}"
                
                is_success = proc.returncode == 0
                msg = get_message("playwright_success" if is_success else "playwright_failed", lang=lang)
                audio = await tts_service.generate_speech(msg, voice_name=voice_name)
                
                return ExecutionResult(
                    message=msg,
                    action_type="tool_output",
                    data={
                        "tool_name": tool_name,
                        "parameters": params,
                        "response": combined_output,
                        "status": "completed" if is_success else "failed"
                    },
                    emotion="happy" if is_success else "sad",
                    audio=audio
                )
            except Exception as e:
                if os.path.exists(temp_file_name):
                    os.unlink(temp_file_name)
                return ExecutionResult(
                    message=get_message("playwright_exec_error", lang=lang, error=str(e)),
                    action_type="tool_output",
                    data={"tool_name": tool_name, "parameters": params, "response": str(e), "status": "failed"},
                    emotion="worried",
                    audio=None
                )

        # Fallback for unhandled tools but registered in TOOL_REGISTRY
        msg = get_message("logic_missing", lang=lang, tool_name=tool_name)
        return ExecutionResult(
            message=msg,
            action_type="tool_output",
            data={"status": "failed", "response": msg},
            emotion="confused",
            audio=None
        )
    
    return ExecutionResult(
        message=get_message("not_sure", lang=lang),
        action_type="unknown",
        emotion="confused"
    )
