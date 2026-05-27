"""Agent-OS bridge tool for NanoMate conversations."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx

from nanobot.agent.tools.base import Tool


class AgentOSTaskTool(Tool):
    """Submit and monitor complex engineering work through Agent-OS."""

    def __init__(self):
        self._default_channel = "cli"
        self._default_chat_id = "direct"

    def set_context(self, channel: str, chat_id: str, message_id: str | None = None) -> None:
        self._default_channel = channel
        self._default_chat_id = chat_id

    @property
    def name(self) -> str:
        return "agentos_task"

    @property
    def description(self) -> str:
        return (
            "Delegate complex engineering tasks to Agent-OS Orchestrator. "
            "Use submit for multi-step code changes, project creation, repository work, or long-running implementation. "
            "Use status to report progress for a DAG, and approve/reject to answer pending Agent-OS HITL requests. "
            "For follow-up iterations, include the previous DAG ID in the goal or use status first."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["submit", "status", "approve", "reject"],
                    "description": "Agent-OS action to perform",
                },
                "goal": {
                    "type": "string",
                    "description": "Engineering goal to submit. Required for submit.",
                },
                "project_path": {
                    "type": "string",
                    "description": "Local project directory. Agent-OS will create it if missing.",
                },
                "project_id": {
                    "type": "string",
                    "description": "Existing Agent-OS project ID.",
                },
                "dag_id": {
                    "type": "string",
                    "description": "DAG ID for status checks.",
                },
                "task_id": {
                    "type": "string",
                    "description": "HITL task ID for approve/reject.",
                },
            },
            "required": ["action"],
        }

    async def execute(
        self,
        action: str,
        goal: str | None = None,
        project_path: str | None = None,
        project_id: str | None = None,
        dag_id: str | None = None,
        task_id: str | None = None,
        **kwargs: Any,
    ) -> str:
        base_url = self._base_url()
        try:
            async with httpx.AsyncClient(base_url=base_url, timeout=20.0) as client:
                if action == "submit":
                    return await self._submit(client, goal=goal, project_path=project_path, project_id=project_id)
                if action == "status":
                    return await self._status(client, dag_id=dag_id)
                if action in {"approve", "reject"}:
                    return await self._respond_hitl(client, task_id=task_id, decision=action)
                return f"Error: Unsupported action '{action}'"
        except httpx.RequestError as exc:
            return f"Error: Agent-OS is not reachable at {base_url}: {exc}"
        except httpx.HTTPStatusError as exc:
            return f"Error: Agent-OS API {exc.response.status_code}: {exc.response.text[:500]}"
        except Exception as exc:
            return f"Error: Agent-OS task tool failed: {exc}"

    async def _submit(
        self,
        client: httpx.AsyncClient,
        *,
        goal: str | None,
        project_path: str | None,
        project_id: str | None,
    ) -> str:
        if not goal or not goal.strip():
            return "Error: goal is required when action is submit."

        resolved_project_id = project_id
        project = None
        if not resolved_project_id and project_path:
            target = str(Path(project_path).expanduser().resolve())
            projects = await self._request(client, "GET", "/api/projects")
            for item in projects if isinstance(projects, list) else []:
                existing_path = item.get("path")
                if existing_path and str(Path(existing_path).expanduser().resolve()) == target:
                    project = item
                    break
            if not project:
                project = await self._request(client, "POST", "/api/projects", json={"path": target})
            resolved_project_id = project.get("id")

        if not resolved_project_id:
            return "Error: project_path or project_id is required for Agent-OS engineering tasks."

        result = await self._request(
            client,
            "POST",
            "/api/dag/submit",
            json={"goal": goal.strip(), "project_id": resolved_project_id},
        )
        return self._json({
            "status": "submitted",
            "dag_id": result.get("dag_id"),
            "project_id": resolved_project_id,
            "project": project,
            "message": "Agent-OS accepted the engineering task. Use agentos_task status with this dag_id for progress.",
        })

    async def _status(self, client: httpx.AsyncClient, *, dag_id: str | None) -> str:
        if not dag_id:
            return "Error: dag_id is required when action is status."
        dag = await self._request(client, "GET", f"/api/dag/status/{dag_id}")
        hitl = await self._request(client, "GET", "/api/hitl/pending")
        artifacts = await self._request(client, "GET", "/api/artifacts")
        return self._json({
            "dag": self._summarize_dag(dag),
            "hitl_pending": hitl,
            "artifacts": artifacts,
        })

    async def _respond_hitl(self, client: httpx.AsyncClient, *, task_id: str | None, decision: str) -> str:
        if not task_id:
            return "Error: task_id is required when action is approve or reject."
        mapped = "approve" if decision == "approve" else "reject"
        result = await self._request(client, "POST", "/api/hitl/respond", json={"task_id": task_id, "decision": mapped})
        return self._json(result)

    async def _request(self, client: httpx.AsyncClient, method: str, path: str, **kwargs: Any) -> Any:
        response = await client.request(method, path, **kwargs)
        response.raise_for_status()
        if not response.content:
            return {}
        return response.json()

    def _base_url(self) -> str:
        env_url = os.environ.get("AGENTOS_API_URL")
        if env_url:
            return env_url.rstrip("/")
        env_port = os.environ.get("AGENTOS_PORT") or os.environ.get("API_PORT")
        if env_port:
            return f"http://127.0.0.1:{env_port}"
        return "http://127.0.0.1:18080"

    @staticmethod
    def _summarize_dag(dag: dict[str, Any]) -> dict[str, Any]:
        nodes = dag.get("nodes") or {}
        counts = {"total": len(nodes), "success": 0, "failed": 0, "running": 0, "pending": 0, "suspended": 0}
        current = []
        for node_id, node in nodes.items():
            status = str(node.get("status") or "PENDING").lower()
            if status in counts:
                counts[status] += 1
            if status in {"running", "suspended", "failed"}:
                task = node.get("task") or {}
                result = node.get("result") or {}
                current.append({
                    "node_id": node_id,
                    "task_id": task.get("task_id") or node_id,
                    "goal": task.get("goal"),
                    "status": node.get("status"),
                    "error": result.get("error"),
                })
        phase = "running" if counts["running"] else "needs_approval" if counts["suspended"] else "failed" if counts["failed"] else "completed" if counts["total"] and counts["success"] == counts["total"] else "pending"
        return {
            "dag_id": dag.get("dag_id"),
            "project_id": dag.get("project_id"),
            "phase": phase,
            "progress": counts,
            "current_nodes": current,
        }

    @staticmethod
    def _json(data: Any) -> str:
        return json.dumps(data, ensure_ascii=False, indent=2)
