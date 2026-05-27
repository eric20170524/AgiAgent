from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.agentos_bridge import AgentOSBridge, AgentOSBridgeError
from app.services.engineering_thread_store import EngineeringThreadStore
from app.services.engineering_report import FinalReportBuilder
from app.utils.logger import api_logger


router = APIRouter()
thread_store = EngineeringThreadStore()


class EngineeringSubmitRequest(BaseModel):
    message: str = Field(..., min_length=1)
    thread_id: str = "local-chat:default"
    source: str = "local_chat"
    project_id: Optional[str] = None
    project_path: Optional[str] = None
    agentos_port: Optional[int] = None
    agentos_api_url: Optional[str] = None


class HITLRespondRequest(BaseModel):
    task_id: str = Field(..., min_length=1)
    decision: str = Field(..., min_length=1)
    thread_id: str = "local-chat:default"
    agentos_port: Optional[int] = None
    agentos_api_url: Optional[str] = None


@router.post("/submit")
async def submit_engineering_task(request: EngineeringSubmitRequest) -> Dict[str, Any]:
    """
    Submit a complex engineering task from NanoMate to Agent-OS.

    If the conversation already has a selected project, callers may omit the
    project fields for follow-up iterations.
    """
    thread = thread_store.load(request.thread_id)
    project_id = request.project_id or thread.get("project_id")
    project_path = request.project_path or thread.get("project_path")

    if not project_id and not project_path:
        thread_store.append_event(request.thread_id, {
            "type": "needs_project",
            "source": request.source,
            "message": request.message,
        })
        return {
            "status": "needs_project",
            "thread_id": request.thread_id,
            "message": "需要先选择或创建一个项目目录，再交给 Agent-OS 执行。",
            "required_fields": ["project_path"],
        }

    bridge = _bridge(request.agentos_api_url, request.agentos_port)
    try:
        project = await bridge.resolve_project(project_id=project_id, project_path=project_path)
        resolved_project_id = project.get("id") if project else project_id
        resolved_project_path = project.get("path") if project else project_path
        goal = _build_goal_with_context(request.message, thread)
        submit_result = await bridge.submit_goal(goal, resolved_project_id)
        dag_id = submit_result.get("dag_id")

        thread_store.append_event(request.thread_id, {
            "type": "submit",
            "source": request.source,
            "message": request.message,
            "dag_id": dag_id,
            "project_id": resolved_project_id,
            "project_path": resolved_project_path,
        })
        thread_store.update(
            request.thread_id,
            active_dag_id=dag_id,
            project_id=resolved_project_id,
            project_path=resolved_project_path,
            last_user_goal=request.message,
            last_submit_status=submit_result.get("status"),
        )

        status: Dict[str, Any] = {}
        if dag_id:
            try:
                status = await bridge.collect_status(dag_id, thread_id=request.thread_id)
            except AgentOSBridgeError as exc:
                api_logger.warning(f"[Engineering] Submitted {dag_id}, but initial status is not ready: {exc}")
                status = {
                    "thread_id": request.thread_id,
                    "dag_id": dag_id,
                    "project_id": resolved_project_id,
                    "phase": "planning",
                    "summary": "Agent-OS accepted the task and is preparing the plan.",
                    "progress": {
                        "total": 0,
                        "success": 0,
                        "failed": 0,
                        "running": 0,
                        "pending": 0,
                        "suspended": 0,
                        "cancelled": 0,
                    },
                    "current_nodes": [],
                    "hitl_pending": [],
                    "worker_heartbeats": [],
                    "artifacts": [],
                    "errors": [],
                }
        return {
            "status": "submitted",
            "thread_id": request.thread_id,
            "dag_id": dag_id,
            "project": project,
            "agentos": {
                "base_url": bridge.base_url,
                "submit_status": submit_result.get("status"),
            },
            "task_status": status,
        }
    except AgentOSBridgeError as exc:
        api_logger.error(f"[Engineering] Submit failed: {exc}")
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/status/{dag_id}")
async def get_engineering_status(
    dag_id: str,
    thread_id: str = Query("local-chat:default"),
    agentos_port: Optional[int] = Query(None),
    agentos_api_url: Optional[str] = Query(None),
) -> Dict[str, Any]:
    bridge = _bridge(agentos_api_url, agentos_port)
    try:
        status = await bridge.collect_status(dag_id, thread_id=thread_id)
        thread = thread_store.load(thread_id)
        updates: Dict[str, Any] = {
            "active_dag_id": dag_id,
            "project_id": status.get("project_id") or thread.get("project_id"),
            "last_status": status,
        }
        if status.get("phase") in {"completed", "failed"}:
            updates["last_finished_dag_id"] = dag_id
            updates["last_artifacts"] = status.get("artifacts", [])
            updates["last_summary"] = status.get("summary")
            
            # Generate final report
            project_path = thread.get("project_path") or ""
            project_name = Path(project_path).name if project_path else "Unknown Project"
            user_goal = thread.get("last_user_goal") or ""
            report = FinalReportBuilder.build_report(
                status,
                project_name=project_name,
                project_path=project_path,
                user_goal=user_goal
            )
            status["final_report"] = report
            updates["last_report"] = report
            
            if thread.get("active_dag_id") == dag_id:
                updates["active_dag_id"] = None
        thread_store.update(thread_id, **updates)
        return status
    except AgentOSBridgeError as exc:
        api_logger.error(f"[Engineering] Status failed for {dag_id}: {exc}")
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/thread/{thread_id}")
async def get_engineering_thread(thread_id: str) -> Dict[str, Any]:
    return thread_store.load(thread_id)


@router.post("/hitl/respond")
async def respond_to_hitl(request: HITLRespondRequest) -> Dict[str, Any]:
    bridge = _bridge(request.agentos_api_url, request.agentos_port)
    try:
        result = await bridge.respond_hitl(request.task_id, request.decision)
        thread_store.append_event(request.thread_id, {
            "type": "hitl_response",
            "task_id": request.task_id,
            "decision": request.decision,
        })
        return result
    except AgentOSBridgeError as exc:
        api_logger.error(f"[Engineering] HITL response failed: {exc}")
        raise HTTPException(status_code=503, detail=str(exc))


def _bridge(agentos_api_url: Optional[str], agentos_port: Optional[int]) -> AgentOSBridge:
    return AgentOSBridge(base_url=agentos_api_url, port=agentos_port)


def _build_goal_with_context(message: str, thread: Dict[str, Any]) -> str:
    previous_dag = thread.get("last_finished_dag_id") or thread.get("active_dag_id")
    previous_summary = thread.get("last_summary")
    previous_artifacts = thread.get("last_artifacts") or []
    if not previous_dag:
        return message

    artifact_lines = []
    for artifact in previous_artifacts[:8]:
        path = artifact.get("path")
        artifact_type = artifact.get("type")
        if path:
            artifact_lines.append(f"- {artifact_type or 'artifact'}: {path}")

    context = [
        "This is a follow-up request from the same NanoMate conversation.",
        f"Previous DAG: {previous_dag}",
    ]
    if previous_summary:
        context.append(f"Previous status summary: {previous_summary}")
    if artifact_lines:
        context.append("Relevant artifacts from prior iteration:\n" + "\n".join(artifact_lines))

    return "\n\n".join([
        "\n".join(context),
        "New user request:",
        message,
    ])
