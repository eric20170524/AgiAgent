import uuid
import logging
from typing import Dict, Any, List
from app.services.mqtt import mqtt_service
from app.database import SessionLocal
from app.repositories.sqlalchemy_repos import SQLAlchemyNanoMateDeviceRepository

logger = logging.getLogger("nanomate_tools")

async def list_online_nanomates(user_id: str) -> List[Dict[str, Any]]:
    """供云端 LLM 查询当前在线的可用端侧设备及其状态。"""
    db = SessionLocal()
    try:
        repo = SQLAlchemyNanoMateDeviceRepository(db)
        nanomates = await repo.get_by_user(user_id)
        result = []
        for nm in nanomates:
            result.append({
                "device_id": nm.id,
                "name": nm.device_name,
                "status": nm.status,
                "tags": nm.tags
            })
        logger.info(f"Listed {len(result)} online nanomates for user {user_id}")
        return result
    finally:
        db.close()

async def _get_personality_chips_payload(agent_id: str) -> str:
    if not agent_id or agent_id == "system_os_core":
        return ""
    from app.database import SessionLocal
    from app.repositories.sqlalchemy_repos import SQLAlchemyAgentPersonalityRepository
    db = SessionLocal()
    try:
        repo = SQLAlchemyAgentPersonalityRepository(db)
        chips = await repo.get_by_agent(agent_id)
        if not chips:
            return ""
        chips_str = "\n\n### EvoOS L2 Personality Chips (Rules to adopt):\n"
        for chip in chips:
            chips_str += f"- [{chip.chip_type.upper()}] {chip.summary}\n"
        return chips_str
    except Exception as e:
        logger.error(f"Error fetching personality chips: {e}")
        return ""
    finally:
        db.close()

async def dispatch_task_to_nanomate(user_id: str, device_id: str, intent: str, task_payload: Dict[str, Any], agent_id: str = None, session_id: str = None) -> str:
    """核心下发工具。将具体的结构化任务发送给指定的 NanoMate。"""
    task_id = str(uuid.uuid4())
    
    # EvoOS L2 Sync: Inject Personality Chips into task payload
    personality_chips_str = await _get_personality_chips_payload(agent_id)
    if personality_chips_str:
        if "system_prompt" in task_payload:
            task_payload["system_prompt"] += personality_chips_str
        else:
            task_payload["personality_chips"] = personality_chips_str
            
    a2a_msg = {
        "task_id": task_id,
        "session_id": session_id,
        "sender": agent_id if agent_id else "agentmate",
        "receiver": device_id,
        "msg_type": "request",
        "content": {
            "intent": intent,
            "payload": task_payload
        }
    }
    mqtt_service.publish_to_nanomate(user_id, device_id, a2a_msg)
    logger.info(f"Dispatched task {task_id} (session_id={session_id}) to NanoMate {device_id}")
    return task_id

async def broadcast_task(user_id: str, intent: str, task_payload: Dict[str, Any], agent_id: str = None, session_id: str = None) -> str:
    """广播工具，让所有在线的 NanoMate 同时执行某项任务。"""
    task_id = str(uuid.uuid4())
    
    # EvoOS L2 Sync: Inject Personality Chips into task payload
    personality_chips_str = await _get_personality_chips_payload(agent_id)
    if personality_chips_str:
        if "system_prompt" in task_payload:
            task_payload["system_prompt"] += personality_chips_str
        else:
            task_payload["personality_chips"] = personality_chips_str
            
    a2a_msg = {
        "task_id": task_id,
        "session_id": session_id,
        "sender": agent_id if agent_id else "agentmate",
        "receiver": "all",
        "msg_type": "request",
        "content": {
            "intent": intent,
            "payload": task_payload
        }
    }
    mqtt_service.broadcast_to_nanomates(user_id, a2a_msg)
    logger.info(f"Broadcasted task {task_id} (session_id={session_id}) to all NanoMates")
    return task_id

def send_message_to_agent(user_id: str, target_agent_id: str, message: str) -> str:
    """向外部 NanoMate 或其他分身发送消息。"""
    task_id = str(uuid.uuid4())
    a2a_msg = {
        "task_id": task_id,
        "sender": "agentmate",
        "receiver": target_agent_id,
        "msg_type": "message",
        "content": {
            "intent": "chat",
            "payload": {"message": message}
        }
    }
    # Currently reusing publish_to_nanomate for agent-to-agent messaging in this scope
    mqtt_service.publish_to_nanomate(user_id, target_agent_id, a2a_msg)
    logger.info(f"Sent message to agent {target_agent_id}")
    return task_id

def reply_to_human(user_id: str, human_id: str, message: str) -> Dict[str, Any]:
    """向人类用户汇报结果。"""
    # This prepares the response that the execution layer will eventually return/speak
    logger.info(f"Replying to human {human_id}: {message}")
    return {"human_id": human_id, "message": message}
