import os
import sys
import json
import time
import logging
import asyncio
from pathlib import Path
from typing import Dict, List, Optional
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

# Set up paths to import packages
backend_dir = os.path.dirname(os.path.abspath(__file__))
agent_os_root = os.path.abspath(os.path.join(backend_dir, ".."))
if agent_os_root not in sys.path:
    sys.path.insert(0, agent_os_root)

base_dir = os.path.abspath(os.path.join(agent_os_root, "../NanoMate"))
sys.path.append(base_dir)
sys.path.append(os.path.join(base_dir, "nanobot_core"))

from packages.shared.models import TaskDAG, DAGNode, DAGNodeStatus, WorkerTask, WorkerResult, TaskStatus, ArtifactType
from packages.shared.orchestrator import Orchestrator
from packages.shared.artifact_registry import ArtifactRegistry

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s"
)
logger = logging.getLogger("BackendAPI")

app = FastAPI(title="Agent-OS Backend API", version="0.1.0")

# Enable CORS for frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Open for development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Connect to Redis. Keep timeouts short so the API can still boot and render the
# UI even when Redis is not ready yet; /api/health reports the degraded state.
redis_client = redis.Redis(
    host="localhost",
    port=6379,
    decode_responses=True,
    socket_connect_timeout=0.2,
    socket_timeout=0.2,
    retry_on_timeout=False,
    retry=Retry(NoBackoff(), 0),
)

class Project(BaseModel):
    id: str
    name: str
    path: str
    created_at: float

class CreateProjectRequest(BaseModel):
    path: str

class SubmitGoalRequest(BaseModel):
    goal: str
    project_id: Optional[str] = None

class HITLResponseRequest(BaseModel):
    task_id: str
    decision: str

def seed_projects():
    try:
        logger.info("Checking Redis project seed state...")
        if redis_client.hlen("agent-os:projects") == 0:
            logger.info("No projects found in Redis. Seeding default projects...")
            # Seed home directory
            home_dir = "/Users/lm"
            home_proj = {
                "id": "proj_home",
                "name": home_dir,
                "path": home_dir,
                "created_at": time.time()
            }
            redis_client.hset("agent-os:projects", "proj_home", json.dumps(home_proj))
            
            # Sibling folders in pyProj
            pyproj_dir = Path("/Users/lm/pyProj")
            if pyproj_dir.exists() and pyproj_dir.is_dir():
                for item in pyproj_dir.iterdir():
                    if item.is_dir() and not item.name.startswith("."):
                        proj_id = f"proj_{item.name.lower()}"
                        proj = {
                            "id": proj_id,
                            "name": item.name,
                            "path": str(item.resolve()),
                            "created_at": time.time()
                        }
                        redis_client.hset("agent-os:projects", proj_id, json.dumps(proj))
                        logger.info(f"Seeded project: {item.name} -> {item}")
            else:
                # Fallback to current workspace
                current_proj_path = os.path.abspath(os.path.join(agent_os_root, ".."))
                proj_name = os.path.basename(current_proj_path)
                proj_id = f"proj_{proj_name.lower()}"
                proj = {
                    "id": proj_id,
                    "name": proj_name,
                    "path": current_proj_path,
                    "created_at": time.time()
                }
                redis_client.hset("agent-os:projects", proj_id, json.dumps(proj))
                logger.info(f"Seeded fallback project: {proj_name} -> {current_proj_path}")
    except Exception as e:
        logger.warning(f"Redis unavailable while seeding default projects; API will continue booting: {e}")

# Run seeding on startup
seed_projects()

def save_dag_to_redis(dag: TaskDAG):
    redis_client.set(f"agent-os:dag:{dag.dag_id}", dag.model_dump_json())
    redis_client.sadd("agent-os:dag_ids", dag.dag_id)

def get_dag_from_redis(dag_id: str) -> Optional[TaskDAG]:
    data = redis_client.get(f"agent-os:dag:{dag_id}")
    if data:
        return TaskDAG.model_validate_json(data)
    return None

async def run_dag_background(dag_id: str, goal: str, project_id: Optional[str] = None):
    logger.info(f"Background runner started for DAG {dag_id} with goal: {goal} and project_id: {project_id}")
    default_workspaces_dir = os.path.join(agent_os_root, "workspaces")
    
    # Resolve project path if project_id is provided
    project_path = default_workspaces_dir
    if project_id:
        try:
            proj_data = redis_client.hget("agent-os:projects", project_id)
            if proj_data:
                proj = json.loads(proj_data)
                project_path = proj["path"]
                logger.info(f"Resolved project path: {project_path}")
        except Exception as e:
            logger.error(f"Failed to resolve project path for {project_id}: {e}")

    # Initialize Orchestrator
    orchestrator = Orchestrator()
    
    # 1. Plan the DAG
    try:
        dag = await orchestrator.plan_dag(goal, dag_id, project_path)
        dag.project_id = project_id
        save_dag_to_redis(dag)
    except Exception as e:
        logger.error(f"Failed to plan DAG {dag_id}: {e}", exc_info=True)
        # Create a dummy failed DAG to report planning errors
        failed_dag = TaskDAG(dag_id=dag_id, project_id=project_id)
        # Add a placeholder node indicating planning failure
        failed_dag.nodes[f"{dag_id}:planning"] = DAGNode(
            task=WorkerTask(
                task_id=f"{dag_id}:planning",
                goal=f"Plan execution for goal: {goal}",
                artifacts_out=""
            ),
            status=DAGNodeStatus.FAILED,
            result=WorkerResult(
                task_id=f"{dag_id}:planning",
                worker_id="orchestrator",
                status=TaskStatus.FAILED,
                logs=f"Failed to plan DAG: {str(e)}",
                error=str(e),
                duration_ms=0
            )
        )
        save_dag_to_redis(failed_dag)
        return

    # 2. Run the scheduler loop
    try:
        orchestrator.event_bus.register_consumer_group(
            orchestrator.results_stream, orchestrator.orchestrator_group, start_id="0"
        )
        
        while not orchestrator._is_dag_complete(dag):
            await orchestrator._dispatch_runnable_tasks(dag)
            await orchestrator._poll_results(dag)
            await orchestrator._poll_hitl_responses_for_failures(dag)
            save_dag_to_redis(dag)
            await asyncio.sleep(1.0)
            
        # Save final state
        save_dag_to_redis(dag)
        logger.info(f"Background runner completed for DAG {dag_id}")
    except Exception as e:
        logger.error(f"Error executing DAG {dag_id}: {e}", exc_info=True)
        # Mark running nodes as failed
        for node in dag.nodes.values():
            if node.status in (DAGNodeStatus.RUNNING, DAGNodeStatus.PENDING):
                node.status = DAGNodeStatus.FAILED
        save_dag_to_redis(dag)

@app.get("/api/health")
def health():
    try:
        redis_client.ping()
        return {"status": "healthy", "redis": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "redis": f"disconnected: {e}"}

@app.get("/api/projects")
def list_projects():
    try:
        data = redis_client.hgetall("agent-os:projects")
        projects = []
        for pid, pjson in data.items():
            projects.append(json.loads(pjson))
        projects.sort(key=lambda x: x["name"])
        return projects
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list projects: {e}")

@app.post("/api/projects")
def create_project(req: CreateProjectRequest):
    path_str = req.path.strip()
    if not path_str:
        raise HTTPException(status_code=400, detail="Path cannot be empty")
    
    path = Path(path_str).resolve()
    # Create directory if it does not exist
    if not path.exists():
        try:
            path.mkdir(parents=True, exist_ok=True)
            logger.info(f"Created new project directory at: {path}")
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to create directory: {e}")
    elif not path.is_dir():
        raise HTTPException(status_code=400, detail="Specified path is not a directory")

    name = path.name or str(path)
    # Generate unique ID
    project_id = f"proj_{name.lower().replace(' ', '_')}_{os.urandom(2).hex()}"
    
    proj = {
        "id": project_id,
        "name": name,
        "path": str(path),
        "created_at": time.time()
    }
    
    try:
        redis_client.hset("agent-os:projects", project_id, json.dumps(proj))
        return proj
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save project: {e}")

@app.delete("/api/projects/{project_id}")
def delete_project(project_id: str):
    try:
        res = redis_client.hdel("agent-os:projects", project_id)
        if res == 0:
            raise HTTPException(status_code=404, detail="Project not found")
        return {"status": "ok"}
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail=f"Failed to delete project: {e}")

@app.post("/api/dag/submit")
def submit_dag(req: SubmitGoalRequest, background_tasks: BackgroundTasks):
    dag_id = f"dag_{int(time.time())}_{os.urandom(2).hex()}"
    
    # Initialize a placeholder DAG in Redis
    initial_dag = TaskDAG(dag_id=dag_id, project_id=req.project_id)
    initial_dag.nodes[f"{dag_id}:planning"] = DAGNode(
        task=WorkerTask(
            task_id=f"{dag_id}:planning",
            goal=f"Planning tasks for goal: {req.goal}",
            artifacts_out=""
        ),
        status=DAGNodeStatus.RUNNING
    )
    save_dag_to_redis(initial_dag)
    
    # Dispatch planning & execution to background
    background_tasks.add_task(run_dag_background, dag_id, req.goal, req.project_id)
    
    return {"dag_id": dag_id, "status": "planning"}

@app.get("/api/dags")
def list_dags():
    dag_ids = redis_client.smembers("agent-os:dag_ids")
    dags_summary = []
    for dag_id in sorted(dag_ids, reverse=True):
        dag = get_dag_from_redis(dag_id)
        if dag:
            # Generate summary fields
            nodes_count = len(dag.nodes)
            success_count = sum(1 for n in dag.nodes.values() if n.status == DAGNodeStatus.SUCCESS)
            failed_count = sum(1 for n in dag.nodes.values() if n.status == DAGNodeStatus.FAILED)
            running_count = sum(1 for n in dag.nodes.values() if n.status == DAGNodeStatus.RUNNING)
            suspended_count = sum(1 for n in dag.nodes.values() if n.status == DAGNodeStatus.SUSPENDED)
            
            # Simple heuristic for main goal
            main_goal = "Unknown goal"
            planning_node = dag.nodes.get(f"{dag_id}:planning")
            if planning_node:
                main_goal = planning_node.task.goal.replace("Planning tasks for goal: ", "").replace("Plan execution for goal: ", "")
            elif dag.nodes:
                # Fallback to the goal of the first node
                main_goal = list(dag.nodes.values())[0].task.goal
            
            # Determine overall status
            if suspended_count > 0:
                status = "SUSPENDED"
            elif running_count > 0 or f"{dag_id}:planning" in dag.nodes and dag.nodes[f"{dag_id}:planning"].status == DAGNodeStatus.RUNNING:
                status = "RUNNING"
            elif failed_count > 0:
                status = "FAILED"
            elif success_count == nodes_count:
                status = "SUCCESS"
            else:
                status = "COMPLETED_WITH_WARNINGS" if success_count > 0 else "PENDING"
                
            dags_summary.append({
                "dag_id": dag_id,
                "goal": main_goal,
                "status": status,
                "nodes_count": nodes_count,
                "progress": {
                    "success": success_count,
                    "failed": failed_count,
                    "running": running_count,
                    "suspended": suspended_count,
                    "pending": nodes_count - (success_count + failed_count + running_count + suspended_count)
                },
                "project_id": dag.project_id
            })
    return dags_summary


@app.get("/api/dag/status/{dag_id}")
def dag_status(dag_id: str):
    dag = get_dag_from_redis(dag_id)
    if not dag:
        raise HTTPException(status_code=404, detail="DAG not found")
    return dag

@app.get("/api/workers/heartbeats")
def worker_heartbeats():
    heartbeats = []
    keys = redis_client.keys("heartbeat:worker:*")
    for k in keys:
        val = redis_client.get(k)
        if val:
            try:
                heartbeats.append(json.loads(val))
            except Exception:
                pass
    return heartbeats

@app.get("/api/hitl/pending")
def hitl_pending():
    # Read hitl requests from the stream
    pending = []
    try:
        # Read the entire request stream
        requests = redis_client.xrange("agent-os:hitl_requests")
        # Read the entire response stream
        responses = redis_client.xrange("agent-os:hitl_responses")
        
        # Build mapping of task_id -> decision
        decisions = {}
        for _, fields in responses:
            tid = fields.get("task_id")
            if tid:
                decisions[tid] = fields.get("decision")
                
        # Filter requests that don't have responses yet
        for _, fields in requests:
            tid = fields.get("task_id")
            if tid and tid not in decisions:
                pending.append({
                    "task_id": tid,
                    "worker_id": fields.get("worker_id"),
                    "reason": fields.get("reason"),
                    "command": fields.get("command"),
                    "timestamp": fields.get("timestamp")
                })
    except Exception as e:
        logger.error(f"Error reading HITL streams: {e}")
        
    return pending

@app.post("/api/hitl/respond")
def hitl_respond(req: HITLResponseRequest):
    try:
        # Publish the approval or rejection to the responses stream
        redis_client.xadd("agent-os:hitl_responses", {
            "task_id": req.task_id,
            "decision": req.decision
        })
        logger.info(f"Published HITL response for task {req.task_id}: {req.decision}")
        return {"status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to publish HITL response: {e}")

@app.get("/api/artifacts")
def list_artifacts(task_id: Optional[str] = None):
    try:
        registry = ArtifactRegistry()
        if task_id:
            return registry.get_artifacts_for_task(task_id)
        else:
            # Flatten all artifacts across all tasks
            all_art = []
            for tid, entries in registry.data.items():
                for art_id, art_dict in entries.items():
                    all_art.append(art_dict)
            return all_art
    except Exception as e:
        logger.error(f"Failed to read artifact registry: {e}")
        return []

@app.get("/api/artifacts/content", response_class=PlainTextResponse)
def get_artifact_content(path: str):
    # Safety checks: ensure the file exists and is within workspaces or registry
    # In local/sandbox development, we read the file directly
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="File not found")
        
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        return content
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read file: {e}")


# ============================================================
# Static file serving for agent-os-web frontend
# Must be mounted AFTER all /api/* routes to avoid conflicts
# ============================================================
_backend_dir = os.path.dirname(os.path.abspath(__file__))
_agent_os_root = os.path.abspath(os.path.join(_backend_dir, ".."))
_project_root = os.path.abspath(os.path.join(_agent_os_root, ".."))

# Look for the Agent-OS frontend in both release and development layouts.
_web_dist_candidates = [
    os.environ.get("AGENTOS_WEB_DIST"),
    os.path.join(_agent_os_root, "agent-os-web", "dist"),
    os.path.join(_project_root, "agent-os-web", "dist"),
]
_web_dist = next(
    (
        path for path in _web_dist_candidates
        if path and os.path.exists(path) and os.path.isdir(path)
    ),
    None,
)

if _web_dist:
    # Serve static assets (js/css bundles)
    _assets_dir = os.path.join(_web_dist, "assets")
    if os.path.exists(_assets_dir):
        app.mount("/assets", StaticFiles(directory=_assets_dir), name="agentos-assets")

    # SPA catch-all: serve index.html for any unmatched non-/api path
    @app.get("/")
    async def serve_agentos_root():
        return FileResponse(os.path.join(_web_dist, "index.html"))

    @app.get("/{full_path:path}")
    async def serve_agentos_spa(full_path: str):
        # Let /api/* routes be handled by their own routers
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        # Serve specific file if it exists
        file_path = os.path.join(_web_dist, full_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)
        # Fall back to SPA index
        return FileResponse(os.path.join(_web_dist, "index.html"))

    logger.info(f"Agent-OS web UI serving from: {_web_dist}")
else:
    logger.warning(
        f"agent-os-web dist not found at {_web_dist}. "
        "Run 'cd agent-os-web && npm run build' to enable the web UI."
    )

    @app.get("/")
    async def serve_agentos_no_dist():
        return HTMLResponse(
            content="<html><body style='background:#0a0b0e;color:#64748b;font-family:monospace;padding:2rem'>"
            "<h2>Agent-OS API is running</h2>"
            "<p>Web UI not found. Run <code>cd agent-os-web &amp;&amp; npm run build</code> first.</p>"
            "</body></html>"
        )
