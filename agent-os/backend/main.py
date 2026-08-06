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
from packages.shared.capability_registry import CapabilityRegistry
from packages.shared.artifact_registry import ArtifactRegistry
from packages.shared.sqlite_db import SQLiteDB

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

# Connect to SQLite.
db = SQLiteDB()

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
    interactive: bool = False

class HITLResponseRequest(BaseModel):
    task_id: str
    decision: str


class DesignerSpecRequest(BaseModel):
    id: str = "designer"
    style: str = "通用"
    model: str = "anthropic/claude-sonnet-4.6"


class DesignJudgeAttachment(BaseModel):
    name: str
    content: str
    media_type: Optional[str] = "text/plain"
    size: Optional[int] = None
    truncated: Optional[bool] = False


class DesignJudgeRunRequest(BaseModel):
    requirement: str = ""
    designers: Optional[List[DesignerSpecRequest]] = None
    judge_model: Optional[str] = None
    temperature: float = 0.4
    attachments: Optional[List[DesignJudgeAttachment]] = None


class DesignJudgeProbeRequest(BaseModel):
    """Probe one or more OpenRouter models (default: full catalog)."""
    models: Optional[List[str]] = None
    concurrency: int = 3


def _load_openrouter_models_catalog() -> dict:
    catalog_path = Path(agent_os_root) / "config" / "openrouter_models.json"
    if not catalog_path.exists():
        return {"models": [], "defaults": {}, "notes": ["catalog missing"]}
    try:
        return json.loads(catalog_path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning(f"Failed to load openrouter_models.json: {e}")
        return {"models": [], "defaults": {}, "notes": [str(e)]}


def seed_projects():
    try:
        logger.info("Checking SQLite project seed state...")
        with db.get_connection() as conn:
            cursor = conn.execute("SELECT COUNT(*) as count FROM projects")
            count = cursor.fetchone()["count"]
            if count == 0:
                logger.info("No projects found in SQLite. Seeding default projects...")
                # Seed home directory
                home_dir = "/Users/lm"
                if os.path.exists(home_dir):
                    conn.execute(
                        "INSERT INTO projects (id, name, path, created_at) VALUES (?, ?, ?, ?)",
                        ("proj_home", home_dir, home_dir, time.time())
                    )
                    
                    # Sibling folders in pyProj
                    pyproj_dir = Path("/Users/lm/pyProj")
                    if pyproj_dir.exists() and pyproj_dir.is_dir():
                        for item in pyproj_dir.iterdir():
                            if item.is_dir() and not item.name.startswith("."):
                                proj_id = f"proj_{item.name.lower()}"
                                conn.execute(
                                    "INSERT INTO projects (id, name, path, created_at) VALUES (?, ?, ?, ?)",
                                    (proj_id, item.name, str(item.resolve()), time.time())
                                )
                                logger.info(f"Seeded project: {item.name} -> {item}")
                    conn.commit()
                else:
                    # Fallback to current workspace
                    current_proj_path = os.path.abspath(os.path.join(agent_os_root, ".."))
                    proj_name = os.path.basename(current_proj_path)
                    proj_id = f"proj_{proj_name.lower()}"
                    conn.execute(
                        "INSERT INTO projects (id, name, path, created_at) VALUES (?, ?, ?, ?)",
                        (proj_id, proj_name, current_proj_path, time.time())
                    )
                    conn.commit()
                    logger.info(f"Seeded fallback project: {proj_name} -> {current_proj_path}")
    except Exception as e:
        logger.warning(f"Database unavailable while seeding default projects: {e}")

# Run seeding on startup
seed_projects()

def save_dag_to_db(dag: TaskDAG):
    with db.get_connection() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO dags (dag_id, project_id, data, updated_at) VALUES (?, ?, ?, ?)",
            (dag.dag_id, dag.project_id, dag.model_dump_json(), time.time())
        )
        conn.commit()

def attach_capability_snapshot_audit(dag: TaskDAG) -> TaskDAG:
    audit = dag.capability_audit if isinstance(dag.capability_audit, dict) else {}
    planning_trace = dag.planning_trace if isinstance(dag.planning_trace, dict) else {}
    snapshot = planning_trace.get("capability_contract_snapshot")
    try:
        audit["capability_snapshot"] = CapabilityRegistry().compare_capability_snapshot(
            snapshot if isinstance(snapshot, dict) else None
        )
        dag.capability_audit = audit
    except Exception as e:
        logger.warning(f"Failed to attach capability snapshot audit for DAG {dag.dag_id}: {e}")
    return dag

def get_dag_from_db(dag_id: str) -> Optional[TaskDAG]:
    with db.get_connection() as conn:
        row = conn.execute("SELECT data FROM dags WHERE dag_id = ?", (dag_id,)).fetchone()
        if row:
            return attach_capability_snapshot_audit(TaskDAG.model_validate_json(row["data"]))
    return None
running_dags = set()

async def run_dag_background(dag_id: str, goal: str, project_id: Optional[str] = None, interactive: bool = False, resume: bool = False):
    running_dags.add(dag_id)
    try:
        # Load existing DAG from database if it exists
        dag = get_dag_from_db(dag_id)
        
        is_placeholder = False
        if dag:
            planning_node_id = f"{dag_id}:planning"
            if len(dag.nodes) == 1 and planning_node_id in dag.nodes:
                node = dag.nodes[planning_node_id]
                if node.status == DAGNodeStatus.RUNNING and node.result is None:
                    is_placeholder = True
        
        if not dag or is_placeholder:
            logger.info(f"Background runner started for DAG {dag_id} with goal: {goal} and project_id: {project_id}")
            default_workspaces_dir = os.path.join(agent_os_root, "workspaces")
            
            # Resolve project path if project_id is provided
            project_path = default_workspaces_dir
            if project_id:
                try:
                    with db.get_connection() as conn:
                        row = conn.execute("SELECT path FROM projects WHERE id = ?", (project_id,)).fetchone()
                        if row:
                            project_path = row["path"]
                            logger.info(f"Resolved project path: {project_path}")
                except Exception as e:
                    logger.error(f"Failed to resolve project path for {project_id}: {e}")

            # Initialize Orchestrator
            orchestrator = Orchestrator()
            
            # 1. Plan the DAG
            try:
                dag = await orchestrator.plan_dag(goal, dag_id, project_path)
                dag.project_id = project_id
                save_dag_to_db(dag)
                
                if interactive and not resume:
                    logger.info(f"Interactive mode enabled. Pausing DAG {dag_id} after planning.")
                    return
            except Exception as e:
                logger.error(f"Failed to plan DAG {dag_id}: {e}", exc_info=True)
                # Create a dummy failed DAG to report planning errors
                failed_dag = TaskDAG(
                    dag_id=dag_id,
                    project_id=project_id,
                    planning_trace=getattr(orchestrator, "last_planning_trace", {}),
                )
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
                save_dag_to_db(failed_dag)
                return
        else:
            logger.info(f"Resumed existing DAG {dag_id} from database with {len(dag.nodes)} nodes.")
            orchestrator = Orchestrator()
            
            if interactive and not resume:
                logger.info(f"Interactive mode enabled. Pausing DAG {dag_id} after planning.")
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
                save_dag_to_db(dag)
                await asyncio.sleep(1.0)
                
            # Save final state
            save_dag_to_db(dag)
            logger.info(f"Background runner completed for DAG {dag_id}")
        except Exception as e:
            logger.error(f"Error executing DAG {dag_id}: {e}", exc_info=True)
            # Mark running nodes as failed
            for node in dag.nodes.values():
                if node.status in (DAGNodeStatus.RUNNING, DAGNodeStatus.PENDING):
                    node.status = DAGNodeStatus.FAILED
            save_dag_to_db(dag)
    finally:
        running_dags.discard(dag_id)
@app.get("/api/health")
def health():
    try:
        with db.get_connection() as conn:
            conn.execute("SELECT 1")
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "database": f"disconnected: {e}"}


@app.get("/api/design-judge/health")
def design_judge_health():
    """OpenRouter + LangGraph readiness for Design Judge feature."""
    from packages.shared.openrouter_llm import openrouter_configured
    from packages.shared.design_judge_graph import LANGGRAPH_AVAILABLE

    status = openrouter_configured()
    ok = bool(status.get("configured")) and LANGGRAPH_AVAILABLE
    return {
        "status": "ready" if ok else "not_ready",
        "openrouter": status,
        "langgraph_available": LANGGRAPH_AVAILABLE,
        "gateway": "openrouter",
    }


@app.get("/api/design-judge/models")
def design_judge_models():
    """
    Curated OpenRouter model catalog for language / coding LLMs.

    Model ids are OpenRouter-style (provider/model). Actual availability
    depends on the OpenRouter account; custom ids are still accepted by /run.
    """
    from packages.shared.openrouter_llm import openrouter_configured

    catalog = _load_openrouter_models_catalog()
    readiness = openrouter_configured()
    return {
        "gateway": catalog.get("gateway", "openrouter"),
        "api_base": catalog.get("api_base") or readiness.get("api_base"),
        "notes": catalog.get("notes") or [],
        "defaults": catalog.get("defaults") or {},
        "models": catalog.get("models") or [],
        "openrouter": readiness,
    }


@app.post("/api/design-judge/run")
async def design_judge_run(req: DesignJudgeRunRequest):
    """
    Parallel design proposals (fan-out) + LLM-as-Judge (fan-in) via LangGraph.

    All LLM calls go through NanoMate LiteLLMProvider with OpenRouter gateway.
    Optional ``attachments`` embeds file text into the requirement context.
    """
    from packages.shared.openrouter_llm import OpenRouterNotConfiguredError, openrouter_configured
    from packages.shared.design_judge_graph import LANGGRAPH_AVAILABLE, run_design_judge

    if not LANGGRAPH_AVAILABLE:
        raise HTTPException(
            status_code=503,
            detail="langgraph is not installed. Run: cd agent-os && uv add langgraph && uv sync",
        )
    if not openrouter_configured().get("configured"):
        raise HTTPException(
            status_code=503,
            detail=(
                "OpenRouter is not configured. Set providers.openrouter.api_key "
                "in ~/.nanobot/config.json or OPENROUTER_API_KEY."
            ),
        )

    requirement = (req.requirement or "").strip()
    attachments = [a.model_dump() for a in (req.attachments or [])]
    if not requirement and not attachments:
        raise HTTPException(status_code=400, detail="requirement or attachments is required")

    designers = None
    if req.designers:
        designers = [d.model_dump() for d in req.designers]
    else:
        defaults = _load_openrouter_models_catalog().get("defaults") or {}
        designers = defaults.get("designers")

    judge_model = req.judge_model
    if not judge_model:
        defaults = _load_openrouter_models_catalog().get("defaults") or {}
        judge_model = defaults.get("judge_model")

    try:
        result = await run_design_judge(
            requirement=requirement,
            designers=designers,
            judge_model=judge_model,
            temperature=req.temperature,
            attachments=attachments,
        )
        # Drop internal-only fields
        result.pop("provider_owned", None)
        return result
    except OpenRouterNotConfiguredError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Design judge failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Design judge failed: {e}")


@app.post("/api/design-judge/probe-models")
async def design_judge_probe_models(req: Optional[DesignJudgeProbeRequest] = None):
    """
    Test whether recommended (or specified) OpenRouter models accept a tiny chat call.

    Uses NanoMate LiteLLMProvider — same path as production Design Judge.
    """
    from packages.shared.openrouter_llm import (
        OpenRouterNotConfiguredError,
        openrouter_configured,
        probe_models,
    )

    if req is None:
        req = DesignJudgeProbeRequest()

    if not openrouter_configured().get("configured"):
        raise HTTPException(
            status_code=503,
            detail=(
                "OpenRouter is not configured. Set providers.openrouter.api_key "
                "in ~/.nanobot/config.json or OPENROUTER_API_KEY."
            ),
        )

    catalog = _load_openrouter_models_catalog()
    model_ids = req.models
    if not model_ids:
        model_ids = [m.get("id") for m in (catalog.get("models") or []) if m.get("id")]
    if not model_ids:
        raise HTTPException(status_code=400, detail="no models to probe")

    try:
        results = await probe_models(
            model_ids,
            concurrency=max(1, min(int(req.concurrency or 3), 6)),
        )
    except OpenRouterNotConfiguredError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        logger.error(f"Model probe failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Model probe failed: {e}")

    ok_count = sum(1 for r in results if r.get("ok"))
    return {
        "gateway": "openrouter",
        "total": len(results),
        "ok": ok_count,
        "failed": len(results) - ok_count,
        "results": results,
    }

@app.get("/api/capabilities")
def capability_catalog():
    try:
        registry = CapabilityRegistry()
        skills = registry.list_skills()
        known_skills = set(skills)
        profiles = [
            {
                "name": profile.name,
                "description": profile.description,
                "default_skills": profile.default_skills,
                "required_tools": profile.required_tools,
                "execution_route": registry.resolve_execution_route(profile),
                "model_policy": registry.resolve_model_policy(profile),
                "hook_policy": registry.resolve_hook_policy(profile),
                "context_budget_policy": registry.resolve_context_budget_policy(profile),
                "handoff_contract": registry.normalize_handoff_contract(profile.handoff_contract),
                "planning_template": registry.planning_template_for(profile),
                "infer_keywords": profile.infer_keywords,
                "context_files": profile.context_files,
                "runtime_briefing": registry.build_profile_briefing(
                    profile.name,
                    [skill for skill in profile.default_skills if skill in known_skills],
                    [tool for tool in profile.required_tools if tool in registry.planner_allowed_tools],
                    registry.normalize_handoff_contract(profile.handoff_contract),
                    registry.resolve_execution_route(profile),
                    registry.resolve_model_policy(profile),
                    registry.resolve_hook_policy(profile),
                ),
            }
            for profile in registry.list_profiles().values()
        ]
        return {
            "profiles": profiles,
            "dag_patterns": registry.dag_patterns,
            "skills": [
                {
                    "name": name,
                    "description": meta.get("description", name),
                    "path": meta.get("path"),
                }
                for name, meta in sorted(skills.items())
            ],
            "allowed_tools": sorted(registry.planner_allowed_tools),
            "blocked_tools": sorted(registry.BLOCKED_TOOLS),
            "planning_quality_gate": registry.pattern_quality_gate_for(),
            "capability_label_gate": registry.capability_label_gate_for(),
            "context_budget_gate": registry.context_budget_gate_for(),
            "config_path": str(registry.profiles_path),
            "diagnostics": registry.validate_catalog(),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read capability catalog: {e}")

@app.get("/api/projects")
def list_projects():
    try:
        with db.get_connection() as conn:
            rows = conn.execute("SELECT * FROM projects").fetchall()
        projects = [dict(r) for r in rows]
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
    
    try:
        with db.get_connection() as conn:
            conn.execute(
                "INSERT INTO projects (id, name, path, created_at) VALUES (?, ?, ?, ?)",
                (project_id, name, str(path), time.time())
            )
            conn.commit()
        return {
            "id": project_id,
            "name": name,
            "path": str(path),
            "created_at": time.time()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save project: {e}")

@app.delete("/api/projects/{project_id}")
def delete_project(project_id: str):
    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            res = cursor.rowcount
            conn.commit()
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
    
    # Initialize a placeholder DAG in SQLite
    initial_dag = TaskDAG(dag_id=dag_id, project_id=req.project_id)
    initial_dag.nodes[f"{dag_id}:planning"] = DAGNode(
        task=WorkerTask(
            task_id=f"{dag_id}:planning",
            goal=f"Planning tasks for goal: {req.goal}",
            artifacts_out=""
        ),
        status=DAGNodeStatus.RUNNING
    )
    save_dag_to_db(initial_dag)
    
    # Dispatch planning & execution to background
    background_tasks.add_task(run_dag_background, dag_id, req.goal, req.project_id, req.interactive, False)
    
    return {"dag_id": dag_id, "status": "planning"}

@app.put("/api/dag/{dag_id}")
def update_dag(dag_id: str, updated_dag: TaskDAG):
    existing = get_dag_from_db(dag_id)
    if not existing:
        raise HTTPException(status_code=404, detail="DAG not found")
    save_dag_to_db(updated_dag)
    return {"status": "ok"}

@app.post("/api/dag/{dag_id}/approve")
def approve_dag(dag_id: str, background_tasks: BackgroundTasks):
    dag = get_dag_from_db(dag_id)
    if not dag:
        raise HTTPException(status_code=404, detail="DAG not found")
    
    main_goal = "Unknown goal"
    planning_node = dag.nodes.get(f"{dag_id}:planning")
    if planning_node:
        main_goal = planning_node.task.goal.replace("Planning tasks for goal: ", "").replace("Plan execution for goal: ", "")
    elif dag.nodes:
        main_goal = list(dag.nodes.values())[0].task.goal
        
    background_tasks.add_task(run_dag_background, dag_id, main_goal, dag.project_id, False, True)
    return {"status": "ok"}

import subprocess

@app.post("/api/dag/rollback/{task_id}")
def rollback_task(task_id: str):
    dag_id = task_id.split(":")[0]
    dag = get_dag_from_db(dag_id)
    if not dag:
        raise HTTPException(status_code=404, detail="DAG not found")
        
    project_path = None
    if dag.project_id:
        with db.get_connection() as conn:
            row = conn.execute("SELECT path FROM projects WHERE id = ?", (dag.project_id,)).fetchone()
            if row:
                project_path = row["path"]
    if not project_path:
        project_path = os.path.join(agent_os_root, "workspaces")
        
    if not os.path.exists(os.path.join(project_path, ".git")):
        raise HTTPException(status_code=400, detail="Workspace is not a git repository. Rollback unavailable.")
        
    try:
        stash_list = subprocess.check_output(["git", "stash", "list"], cwd=project_path, text=True)
        target_stash = None
        for line in stash_list.splitlines():
            if f"checkpoint: pre-task {task_id}" in line:
                target_stash = line.split(":")[0]
                break
                
        if not target_stash:
            raise HTTPException(status_code=404, detail=f"No checkpoint stash found for task {task_id}")
            
        subprocess.check_call(["git", "stash", "apply", target_stash], cwd=project_path)
        
        if task_id in dag.nodes:
            dag.nodes[task_id].status = DAGNodeStatus.PENDING
            save_dag_to_db(dag)
            
        return {"status": "ok", "message": f"Rolled back task {task_id} using {target_stash}"}
    except subprocess.CalledProcessError as e:
        raise HTTPException(status_code=500, detail=f"Git command failed: {e}")

@app.get("/api/dags")
def list_dags():
    try:
        with db.get_connection() as conn:
            rows = conn.execute("SELECT data FROM dags ORDER BY updated_at DESC").fetchall()
        dags_summary = []
        for row in rows:
            dag = attach_capability_snapshot_audit(TaskDAG.model_validate_json(row["data"]))
            dag_id = dag.dag_id
            capability_snapshot = dag.capability_audit.get("capability_snapshot") if isinstance(dag.capability_audit, dict) else {}
            if not isinstance(capability_snapshot, dict):
                capability_snapshot = {}
            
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
                "project_id": dag.project_id,
                "capability_snapshot": {
                    "available": bool(capability_snapshot.get("available")),
                    "drifted": bool(capability_snapshot.get("drifted")),
                    "drift_count": int(capability_snapshot.get("drift_count") or 0),
                }
            })
        return dags_summary
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list DAGs: {e}")

@app.get("/api/dag/status/{dag_id}")
def dag_status(dag_id: str):
    dag = get_dag_from_db(dag_id)
    if not dag:
        raise HTTPException(status_code=404, detail="DAG not found")
    return dag

@app.get("/api/workers/heartbeats")
def worker_heartbeats():
    from packages.shared.event_bus import EventBusManager
    bus = EventBusManager(db=db)
    return bus.get_heartbeats()

@app.get("/api/workers/lanes")
def worker_lanes():
    try:
        registry = CapabilityRegistry()
        from packages.shared.event_bus import EventBusManager
        bus = EventBusManager(db=db)
        heartbeats = bus.get_heartbeats()

        lanes: dict[str, dict] = {}
        for profile in registry.list_profiles().values():
            route = registry.resolve_execution_route(profile)
            pool = str(route.get("worker_pool") or "default")
            lane = lanes.setdefault(pool, {
                "worker_pool": pool,
                "profiles": [],
                "online_workers": 0,
                "idle_workers": 0,
                "running_workers": 0,
                "compatible_workers": 0,
                "status": "offline",
                "workers": [],
            })
            lane["profiles"].append(profile.name)

        wildcard_workers = [
            item for item in heartbeats
            if str(item.get("worker_pool") or "*") == "*"
        ]

        for item in heartbeats:
            pool = str(item.get("worker_pool") or "*")
            lane = lanes.setdefault(pool, {
                "worker_pool": pool,
                "profiles": [],
                "online_workers": 0,
                "idle_workers": 0,
                "running_workers": 0,
                "compatible_workers": 0,
                "status": "online",
                "workers": [],
            })
            lane["online_workers"] += 1
            if item.get("status") == "IDLE":
                lane["idle_workers"] += 1
            elif item.get("status") == "RUNNING":
                lane["running_workers"] += 1
            lane["workers"].append(item)

        for pool, lane in lanes.items():
            if lane["online_workers"] > 0:
                lane["status"] = "online"
            elif pool != "*" and wildcard_workers:
                lane["status"] = "covered_by_wildcard"
                lane["compatible_workers"] = len(wildcard_workers)
            else:
                lane["status"] = "offline"

        return sorted(lanes.values(), key=lambda item: (item["status"] == "offline", item["worker_pool"]))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read worker lanes: {e}")

@app.get("/api/hitl/pending")
def hitl_pending():
    from packages.shared.event_bus import EventBusManager
    bus = EventBusManager(db=db)
    pending = []
    try:
        requests = bus.get_hitl_requests()
        responses = bus.get_hitl_responses()
        
        decisions = {}
        for _, fields in responses:
            tid = fields.get("task_id")
            if tid:
                decisions[tid] = fields.get("decision")
                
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
def hitl_respond(req: HITLResponseRequest, background_tasks: BackgroundTasks):
    try:
        from packages.shared.event_bus import EventBusManager
        bus = EventBusManager(db=db)
        bus.publish_hitl_response(req.task_id, req.decision)
        logger.info(f"Published HITL response for task {req.task_id}: {req.decision}")
        
        # Resurrect orchestrator loop if it is not currently active
        dag_id = req.task_id.split(":")[0]
        if dag_id not in running_dags:
            logger.info(f"Orchestrator for DAG {dag_id} is not running. Resurrecting background runner...")
            dag = get_dag_from_db(dag_id)
            if dag:
                main_goal = "Unknown goal"
                planning_node = dag.nodes.get(f"{dag_id}:planning")
                if planning_node:
                    main_goal = planning_node.task.goal.replace("Planning tasks for goal: ", "").replace("Plan execution for goal: ", "")
                elif dag.nodes:
                    main_goal = list(dag.nodes.values())[0].task.goal
                
                background_tasks.add_task(run_dag_background, dag_id, main_goal, dag.project_id)
                logger.info(f"Successfully scheduled resurrection for DAG {dag_id}")
                
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Failed in hitl_respond: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to publish HITL response: {e}")

@app.get("/api/artifacts")
def list_artifacts(task_id: Optional[str] = None):
    try:
        registry = ArtifactRegistry()
        if task_id:
            arts = registry.get_artifacts_for_task(task_id)
        else:
            # Flatten all artifacts across all tasks
            arts = []
            for tid, entries in registry.data.items():
                for art_id, art_dict in entries.items():
                    arts.append(art_dict)
        
        # Filter out artifacts in .venv
        filtered_arts = []
        for art in arts:
            path = art.get("path", "")
            path_parts = Path(path).parts
            if ".venv" not in path_parts:
                filtered_arts.append(art)
        return filtered_arts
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
