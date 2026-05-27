import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx


class AgentOSBridgeError(RuntimeError):
    pass


class AgentOSBridge:
    """Small async client that hides Agent-OS API details from NanoMate routes."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        port: Optional[int] = None,
        timeout: float = 20.0,
    ):
        self.base_url = self._resolve_base_url(base_url=base_url, port=port)
        self.timeout = timeout

    async def health(self) -> Dict[str, Any]:
        return await self._request("GET", "/api/health")

    async def list_projects(self) -> List[Dict[str, Any]]:
        data = await self._request("GET", "/api/projects")
        return data if isinstance(data, list) else []

    async def create_project(self, path: str) -> Dict[str, Any]:
        return await self._request("POST", "/api/projects", json={"path": str(Path(path).expanduser())})

    async def resolve_project(
        self,
        *,
        project_id: Optional[str] = None,
        project_path: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        if project_id:
            for project in await self.list_projects():
                if project.get("id") == project_id:
                    return project
            return {"id": project_id, "path": project_path}

        if not project_path:
            return None

        target = str(Path(project_path).expanduser().resolve())
        for project in await self.list_projects():
            existing_path = project.get("path")
            if existing_path and str(Path(existing_path).expanduser().resolve()) == target:
                return project

        return await self.create_project(target)

    async def submit_goal(self, goal: str, project_id: Optional[str] = None) -> Dict[str, Any]:
        return await self._request("POST", "/api/dag/submit", json={"goal": goal, "project_id": project_id})

    async def get_dag_status(self, dag_id: str) -> Dict[str, Any]:
        return await self._request("GET", f"/api/dag/status/{dag_id}")

    async def list_hitl_pending(self) -> List[Dict[str, Any]]:
        data = await self._request("GET", "/api/hitl/pending")
        return data if isinstance(data, list) else []

    async def respond_hitl(self, task_id: str, decision: str) -> Dict[str, Any]:
        return await self._request("POST", "/api/hitl/respond", json={"task_id": task_id, "decision": decision})

    async def list_worker_heartbeats(self) -> List[Dict[str, Any]]:
        data = await self._request("GET", "/api/workers/heartbeats")
        return data if isinstance(data, list) else []

    async def list_artifacts(self, task_id: Optional[str] = None) -> List[Dict[str, Any]]:
        params = {"task_id": task_id} if task_id else None
        data = await self._request("GET", "/api/artifacts", params=params)
        return data if isinstance(data, list) else []

    async def collect_status(self, dag_id: str, thread_id: Optional[str] = None) -> Dict[str, Any]:
        dag = await self.get_dag_status(dag_id)
        hitl = await self.list_hitl_pending()
        heartbeats = await self.list_worker_heartbeats()
        artifacts = await self.list_artifacts()
        return self.normalize_status(dag, hitl, heartbeats, artifacts, thread_id=thread_id)

    def normalize_status(
        self,
        dag: Dict[str, Any],
        hitl_pending: List[Dict[str, Any]],
        worker_heartbeats: List[Dict[str, Any]],
        artifacts: List[Dict[str, Any]],
        *,
        thread_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        nodes = dag.get("nodes") or {}
        node_values = list(nodes.values())
        counts = {
            "total": len(node_values),
            "success": 0,
            "failed": 0,
            "running": 0,
            "pending": 0,
            "suspended": 0,
            "cancelled": 0,
        }
        current_nodes: List[Dict[str, Any]] = []
        errors: List[Dict[str, str]] = []

        for node_id, node in nodes.items():
            status = str(node.get("status") or "PENDING").upper()
            task = node.get("task") or {}
            result = node.get("result") or {}
            key = status.lower()
            if key in counts:
                counts[key] += 1
            if status in {"RUNNING", "SUSPENDED"}:
                current_nodes.append(self._node_summary(node_id, node))
            if status == "FAILED":
                errors.append({
                    "task_id": task.get("task_id") or node_id,
                    "goal": task.get("goal") or "",
                    "error": result.get("error") or result.get("logs") or "Task failed",
                })

        pending_task_ids = {item.get("task_id") for item in hitl_pending if item.get("task_id")}
        if pending_task_ids and any((node.get("task") or {}).get("task_id") in pending_task_ids for node in node_values):
            phase = "needs_approval"
        elif counts["suspended"] > 0:
            phase = "needs_approval"
        elif counts["running"] > 0:
            phase = "running"
        elif counts["failed"] > 0:
            phase = "failed"
        elif counts["total"] > 0 and counts["success"] == counts["total"]:
            phase = "completed"
        elif counts["pending"] > 0:
            phase = "pending"
        else:
            phase = "unknown"

        if not current_nodes and errors:
            failed_ids = {item["task_id"] for item in errors[:3]}
            current_nodes = [
                self._node_summary(node_id, node)
                for node_id, node in nodes.items()
                if (node.get("task") or {}).get("task_id") in failed_ids
            ]

        summary = self._summary_for_phase(phase, counts)
        return {
            "thread_id": thread_id,
            "dag_id": dag.get("dag_id"),
            "project_id": dag.get("project_id"),
            "phase": phase,
            "summary": summary,
            "progress": counts,
            "current_nodes": current_nodes,
            "hitl_pending": hitl_pending,
            "worker_heartbeats": worker_heartbeats,
            "artifacts": artifacts,
            "errors": errors,
        }

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout) as client:
                response = await client.request(method, path, **kwargs)
                response.raise_for_status()
                if not response.content:
                    return {}
                return response.json()
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text
            try:
                detail = exc.response.json().get("detail", detail)
            except Exception:
                pass
            raise AgentOSBridgeError(f"Agent-OS API error {exc.response.status_code}: {detail}") from exc
        except httpx.RequestError as exc:
            raise AgentOSBridgeError(f"Agent-OS is not reachable at {self.base_url}: {exc}") from exc

    @staticmethod
    def _resolve_base_url(base_url: Optional[str], port: Optional[int]) -> str:
        if base_url:
            return base_url.rstrip("/")
        if port:
            return f"http://127.0.0.1:{port}"
        env_url = os.environ.get("AGENTOS_API_URL")
        if env_url:
            return env_url.rstrip("/")
        env_port = os.environ.get("AGENTOS_PORT") or os.environ.get("API_PORT")
        if env_port:
            return f"http://127.0.0.1:{env_port}"
        return "http://127.0.0.1:18080"

    @staticmethod
    def _node_summary(node_id: str, node: Dict[str, Any]) -> Dict[str, Any]:
        task = node.get("task") or {}
        result = node.get("result") or {}
        return {
            "node_id": node_id,
            "task_id": task.get("task_id") or node_id,
            "goal": task.get("goal") or "",
            "status": node.get("status") or "PENDING",
            "worker_id": result.get("worker_id"),
            "retry_count": node.get("retry_count", 0),
        }

    @staticmethod
    def _summary_for_phase(phase: str, counts: Dict[str, int]) -> str:
        if phase == "needs_approval":
            return "Agent-OS is waiting for approval before continuing."
        if phase == "running":
            return f"Agent-OS is running {counts['running']} task(s)."
        if phase == "completed":
            return "Agent-OS completed the task."
        if phase == "failed":
            return f"Agent-OS finished with {counts['failed']} failed task(s)."
        if phase == "pending":
            return "Agent-OS is waiting for runnable tasks."
        return "Agent-OS task state is not available yet."
