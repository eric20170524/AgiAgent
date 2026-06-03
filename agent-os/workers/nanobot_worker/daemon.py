import os
import sys
import time
import signal
import uuid
import logging
import asyncio
import json
import traceback
import hashlib
from pathlib import Path
from typing import Optional, Dict, Any, List

# Add agent-os root and base_dir/nanobot_core to sys.path for importing local packages
agent_os_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if agent_os_root not in sys.path:
    sys.path.insert(0, agent_os_root)

base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../NanoMate"))
sys.path.append(base_dir)
sys.path.append(os.path.join(base_dir, "nanobot_core"))

from packages.shared.models import WorkerTask, WorkerResult, TaskStatus, Artifact, ArtifactType
from packages.shared.event_bus import EventBusManager
from packages.shared.sandbox import SandboxManager
from packages.shared.artifact_registry import ArtifactRegistry
from packages.shared.context_broker import ContextBroker
from packages.shared.dream_engine import DreamEngine
from packages.shared.policy_engine import PolicyEngine


# Import nanobot core components
from nanobot.config.loader import load_config
from nanobot.cli.commands import _make_provider
from nanobot.agent.loop import AgentLoop
from nanobot.bus.queue import MessageBus
from nanobot.cron.service import CronService
from nanobot.session.manager import SessionManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("WorkerDaemon")

class WorkerDaemon:
    """
    Worker Daemon sidecar process that consumes tasks from Redis Streams,
    provisions OS-level sandbox venvs, executes nanobot_core AgentLoop restricted
    to sandbox, registers immutable Artifacts via ArtifactRegistry, and manages
    heartbeats and active cancellation monitoring.
    """
    _WORKSPACE_SCAN_EXCLUDED_DIRS = {
        ".agentos",
        ".git",
        ".venv",
        "__pycache__",
        "node_modules",
    }

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        tasks_stream: str = "agent-os:tasks",
        results_stream: str = "agent-os:results",
        group_name: str = "workers-group",
        worker_id: Optional[str] = None,
        workspaces_dir: Optional[str] = None,
        registry_file: Optional[str] = None
    ):
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self.event_bus = EventBusManager(redis_url)
        self.tasks_stream = tasks_stream
        self.results_stream = results_stream
        self.group_name = group_name
        self.running = False
        self._current_task_id: Optional[str] = None
        
        self.sandbox_manager = SandboxManager(workspaces_dir)
        self.artifact_registry = ArtifactRegistry(registry_file)
        
        logger.info(f"Initialized WorkerDaemon with ID: {self.worker_id}")

    def _resolve_workspace_dir(self, task: WorkerTask, sandbox_dir: Path) -> Path:
        """
        Returns the real project workspace for task execution.
        Falls back to the per-task sandbox for legacy tasks without workspace_root.
        """
        if task.workspace_root:
            return Path(task.workspace_root).expanduser().resolve()
        return sandbox_dir.resolve()

    def _resolve_artifacts_dir(self, task: WorkerTask, workspace_dir: Path) -> Path:
        artifacts_dir = Path(task.artifacts_out).expanduser()
        if not artifacts_dir.is_absolute():
            artifacts_dir = workspace_dir / artifacts_dir
        return artifacts_dir.resolve()

    def _file_signature(self, file_path: Path) -> tuple[int, int, str]:
        stat = file_path.stat()
        digest = ""
        if stat.st_size <= 5_000_000:
            digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
        return (stat.st_mtime_ns, stat.st_size, digest)

    def _snapshot_workspace(self, workspace_dir: Path, max_files: int = 20000) -> Dict[str, tuple[int, int, str]]:
        """
        Tracks file mtimes/sizes before execution so modified project files can be
        registered without crawling virtualenvs, dependencies, or Agent-OS metadata.
        """
        snapshot: Dict[str, tuple[int, int, str]] = {}
        if not workspace_dir.exists() or not workspace_dir.is_dir():
            return snapshot

        for p in workspace_dir.rglob("*"):
            if not p.is_file():
                continue
            try:
                rel = p.relative_to(workspace_dir)
            except ValueError:
                continue
            if any(part in self._WORKSPACE_SCAN_EXCLUDED_DIRS for part in rel.parts):
                continue
            try:
                signature = self._file_signature(p)
            except OSError:
                continue
            snapshot[str(rel)] = signature
            if len(snapshot) >= max_files:
                logger.warning(f"Workspace snapshot hit max_files={max_files}; changed-file artifact scan will be partial.")
                break
        return snapshot

    def _changed_workspace_files(self, workspace_dir: Path, before: Dict[str, tuple[int, int, str]]) -> List[Path]:
        changed: List[Path] = []
        if not workspace_dir.exists() or not workspace_dir.is_dir():
            return changed

        for p in workspace_dir.rglob("*"):
            if not p.is_file():
                continue
            try:
                rel = p.relative_to(workspace_dir)
            except ValueError:
                continue
            if any(part in self._WORKSPACE_SCAN_EXCLUDED_DIRS for part in rel.parts):
                continue
            try:
                current = self._file_signature(p)
            except OSError:
                continue
            key = str(rel)
            if before.get(key) != current:
                changed.append(p)
        return changed

    def _build_execution_context(self, task: WorkerTask, workspace_dir: Path, artifacts_dir: Path, sandbox_dir: Path) -> str:
        refs = task.context_refs or {}
        dependency_artifacts = refs.get("dependency_artifacts") or []
        lines = [
            "# === AGENT-OS EXECUTION WORKSPACE ===",
            f"- Shared project workspace: {workspace_dir}",
            f"- Task artifact output directory: {artifacts_dir}",
            f"- Runtime sandbox directory: {sandbox_dir}",
            "- Execute commands from the shared project workspace unless the task explicitly says otherwise.",
            "- Put durable project code and documents in the shared project workspace.",
            "- Put task-specific reports, screenshots, exports, and handoff notes in the task artifact output directory.",
        ]

        if dependency_artifacts:
            lines.append("")
            lines.append("# === UPSTREAM DEPENDENCY ARTIFACTS ===")
            for item in dependency_artifacts:
                lines.append(f"- {item.get('task_id')}: {item.get('path')} ({item.get('type')})")

        return "\n".join(lines)

    def setup(self):
        """
        Sets up the consumer group on the tasks stream.
        """
        logger.info(f"Setting up consumer group {self.group_name} on stream {self.tasks_stream}")
        self.event_bus.register_consumer_group(self.tasks_stream, self.group_name, start_id="0")

    def run(self):
        """
        Runs the async loop using asyncio.run.
        """
        asyncio.run(self.run_async())

    async def run_async(self):
        """
        Main worker execution loop (Async).
        """
        self.setup()
        self.running = True
        
        # Setup signal handlers for graceful shutdown in async context
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, lambda s=sig: self.handle_shutdown_signal(s))
            except NotImplementedError:
                # signal.add_signal_handler not supported on Windows, handled by typical process management
                pass

        logger.info("WorkerDaemon is polling for tasks...")
        while self.running:
            try:
                # Consume 1 task, block for up to 1000ms
                tasks = await asyncio.to_thread(
                    self.event_bus.consume_tasks,
                    self.tasks_stream,
                    self.group_name,
                    self.worker_id,
                    count=1,
                    block_ms=1000
                )
                
                if not tasks:
                    await asyncio.sleep(0.1)
                    continue

                message_id, task = tasks[0]
                logger.info(f"Received task {task.task_id} (Message ID: {message_id})")
                
                # Execute task (with active cancellation & heartbeat monitoring)
                await self.execute_task_wrapper(message_id, task)

            except Exception as e:
                logger.error(f"Error in daemon polling loop: {e}", exc_info=True)
                await asyncio.sleep(2)  # Avoid tight-looping on Redis connection errors

        logger.info("WorkerDaemon stopped.")

    def handle_shutdown_signal(self, sig):
        logger.info(f"Signal {sig} received. Stopping worker daemon gracefully...")
        self.running = False

    async def execute_task_wrapper(self, message_id: str, task: WorkerTask):
        """
        Active Monitor wrapper that:
        1. Dynamically creates the OS-level sandbox.
        2. Configures the AgentLoop to be restricted to the sandbox workspace.
        3. Prepend sandbox venv path to execute commands inside the sandboxed venv.
        4. Actively monitors loop execution, updating heartbeats and checking cancellations.
        5. Gathers logs and registers immutable Artifacts via ArtifactRegistry.
        """
        self._current_task_id = task.task_id
        # Ensure self.running is True during task execution so that HITL loops can run.
        # This is useful when executing a task directly without calling run_async (e.g. in tests).
        was_running = self.running
        self.running = True
        start_time = time.time()
        status = TaskStatus.SUCCESS
        error_msg = None
        logs: List[str] = []
        artifacts: List[Artifact] = []

        def log_event(msg: str):
            logger.info(f"[{task.task_id}] {msg}")
            logs.append(f"{time.strftime('%Y-%m-%d %H:%M:%S')} - {msg}")

        # 1. Create Sandbox venv
        log_event(f"Creating isolated sandbox environment for task {task.task_id}")
        try:
            sandbox_dir = self.sandbox_manager.create_sandbox(task.task_id)
            log_event(f"Sandbox created successfully at {sandbox_dir}")
        except Exception as e:
            status = TaskStatus.FAILED
            error_msg = f"Failed to initialize sandbox: {str(e)}"
            log_event(error_msg)
            # Create a fallback workspace dir to write logs
            sandbox_dir = Path(task.artifacts_out).resolve()
            sandbox_dir.mkdir(parents=True, exist_ok=True)

        workspace_dir = self._resolve_workspace_dir(task, sandbox_dir)
        artifacts_dir = self._resolve_artifacts_dir(task, workspace_dir)
        workspace_snapshot: Dict[str, tuple[int, int, str]] = {}

        try:
            workspace_dir.mkdir(parents=True, exist_ok=True)
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            if task.workspace_root:
                workspace_snapshot = self._snapshot_workspace(workspace_dir)
            log_event(f"Execution workspace resolved to {workspace_dir}")
            log_event(f"Task artifact output directory resolved to {artifacts_dir}")
        except Exception as e:
            status = TaskStatus.FAILED
            error_msg = f"Failed to prepare execution workspace: {str(e)}"
            log_event(error_msg)

        agent_loop_task = None
        try:
            if status != TaskStatus.FAILED:
                # 2. Configure AgentLoop and LLM provider
                config = load_config()
                restrict_to_workspace = bool(task.workspace_root)
                # Execute in the shared project workspace; keep sandbox for venv/session/runtime state.
                config.agents.defaults.workspace = str(workspace_dir)
                config.tools.restrict_to_workspace = restrict_to_workspace
                
                # Prepend sandbox venv bin/ directory to path_append to execute commands inside task venv
                venv_bin_dir = sandbox_dir / ".venv" / ("Scripts" if sys.platform == "win32" else "bin")
                config.tools.exec.path_append = str(venv_bin_dir.resolve()) + os.pathsep + config.tools.exec.path_append

                provider = _make_provider(config)
                session_manager = SessionManager(sandbox_dir)
                cron_store_path = sandbox_dir / "cron"
                cron = CronService(cron_store_path)
                
                bus = MessageBus()
                
                agent = AgentLoop(
                    bus=bus,
                    provider=provider,
                    workspace=workspace_dir,
                    model=config.agents.defaults.model,
                    max_iterations=config.agents.defaults.max_tool_iterations,
                    context_window_tokens=config.agents.defaults.context_window_tokens,
                    web_search_config=config.tools.web.search,
                    web_proxy=config.tools.web.proxy or None,
                    exec_config=config.tools.exec,
                    cron_service=cron,
                    restrict_to_workspace=restrict_to_workspace,
                    session_manager=session_manager,
                    mcp_servers=config.tools.mcp_servers,
                    channels_config=config.channels,
                )
                
                # Register PolicyEngine as the HITL Manager in tool registry
                agent.tools.hitl_manager = PolicyEngine()
                
                async def on_progress(text: str, *, tool_hint: bool = False):
                    log_event(f"[Progress] {text}")
                    
                async def on_stream(delta: str):
                    pass
                    
                # 3. Check cancellation before starting
                if self.event_bus.is_cancelled(task.task_id):
                    status = TaskStatus.CANCELLED
                    log_event("Task cancelled before AgentLoop execution started.")
                else:
                    # Context Layering: build layered context from global rules, vector db and task refs
                    broker = ContextBroker()
                    enriched_goal = broker.build_layered_context(task.goal, task.context_refs)
                    execution_context = self._build_execution_context(task, workspace_dir, artifacts_dir, sandbox_dir)
                    enriched_goal = f"{execution_context}\n\n{enriched_goal}"
                    log_event(f"Context layering prepared. Enriched goal: {enriched_goal[:300]}...")
                    
                    loop_input = enriched_goal
                    while status == TaskStatus.SUCCESS:
                        if self.event_bus.is_cancelled(task.task_id):
                            status = TaskStatus.CANCELLED
                            log_event("Task cancelled before starting AgentLoop turn.")
                            break
                            
                        log_event(f"Launching AgentLoop task execution turn.")
                        agent_loop_task = asyncio.create_task(
                            agent.process_direct(
                                content=loop_input,
                                session_key=task.task_id,
                                channel="system",
                                chat_id=f"worker:{self.worker_id}",
                                on_progress=on_progress,
                                on_stream=on_stream
                            )
                        )
                        
                        # 4. Active Monitor Loop
                        while not agent_loop_task.done():
                            # Check cancellation
                            if self.event_bus.is_cancelled(task.task_id):
                                log_event("Cancellation request detected by Active Monitor! Cancelling AgentLoop...")
                                agent_loop_task.cancel()
                                status = TaskStatus.CANCELLED
                                break
                            
                            # Update heartbeat
                            self.update_heartbeat(task.task_id)
                            await asyncio.sleep(0.5)

                        if status == TaskStatus.CANCELLED:
                            try:
                                await agent_loop_task
                            except asyncio.CancelledError:
                                log_event("AgentLoop task has been successfully cancelled and cleaned up.")
                            break
                        
                        outbound_msg = await agent_loop_task
                        if not outbound_msg:
                            log_event("AgentLoop executed but did not return any outbound message.")
                            break
                            
                        # If the agent needs user approval (HITL safety gate triggered)
                        if outbound_msg.metadata and outbound_msg.metadata.get("action_required"):
                            reason = outbound_msg.content
                            pending = agent._pending_approvals.get(task.task_id, {})
                            tool_calls = pending.get("pending_tool_calls", [])
                            command_details = ""
                            if tool_calls:
                                command_details = json.dumps([{"name": tc.name, "arguments": tc.arguments} for tc in tool_calls])
                                
                            # Publish request to SQLite cancellations/message queue
                            try:
                                self.event_bus.publish_hitl_request(
                                    task_id=task.task_id,
                                    worker_id=self.worker_id,
                                    reason=reason,
                                    command=command_details
                                )
                                log_event(f"HITL safety interception published: {reason}")
                            except Exception as e:
                                logger.error(f"Failed to publish HITL request to SQLite: {e}")
                                status = TaskStatus.FAILED
                                error_msg = f"Failed to publish HITL request to SQLite: {e}"
                                break
                                
                            # Suspended state: wait for a response in SQLite hitl_responses
                            decision = None
                            log_event(f"Task suspended. Awaiting HITL response for task: {task.task_id}...")
                            hitl_start_time = time.time()
                            hitl_timeout_s = 300.0 # 5 minutes
                            
                            while self.running and not decision:
                                if time.time() - hitl_start_time > hitl_timeout_s:
                                    log_event(f"HITL approval timed out after {hitl_timeout_s} seconds. Defaulting to REJECT.")
                                    decision = "reject"
                                    break
                                    
                                if self.event_bus.is_cancelled(task.task_id):
                                    log_event("Task cancelled while waiting for HITL approval.")
                                    status = TaskStatus.CANCELLED
                                    break
                                    
                                self.update_heartbeat(task.task_id)
                                
                                try:
                                    decision_val = await asyncio.to_thread(
                                        self.event_bus.get_hitl_response_for_task,
                                        task.task_id
                                    )
                                    if decision_val:
                                        decision = decision_val.strip().lower()
                                        log_event(f"Received HITL decision: {decision}")
                                        break
                                    else:
                                        await asyncio.sleep(0.5)
                                except Exception as e:
                                    logger.error(f"Error polling HITL responses: {e}")
                                    await asyncio.sleep(1.0)
                                    
                            if status == TaskStatus.CANCELLED:
                                break
                                
                            if decision == "reject":
                                status = TaskStatus.CANCELLED
                                error_msg = "User rejected the safety check and aborted the task."
                                log_event("HITL safety check rejected by user. Aborting task execution.")
                                break
                                
                            if decision != "approve":
                                status = TaskStatus.FAILED
                                error_msg = f"No valid HITL decision received: {decision}"
                                log_event(error_msg)
                                break
                                
                            # Resume AgentLoop by feeding the decision
                            loop_input = decision
                        else:
                            log_event("AgentLoop execution completed successfully.")
                            log_event(f"Response: {outbound_msg.content}")
                            break
                            
                # Trigger Dream Engine memory consolidation
                if provider and status != TaskStatus.CANCELLED:
                    try:
                        log_event("Triggering Dream Engine memory consolidation...")
                        dream_engine = DreamEngine()
                        # Construct a temporary WorkerResult to pass to consolidate_task_run
                        temp_res = WorkerResult(
                            task_id=task.task_id,
                            worker_id=self.worker_id,
                            status=status,
                            artifacts=[],
                            logs="\n".join(logs),
                            error=error_msg,
                            duration_ms=(time.time() - start_time) * 1000
                        )
                        await dream_engine.consolidate_task_run(
                            task=task,
                            result=temp_res,
                            provider=provider,
                            model=config.agents.defaults.model
                        )
                        log_event("Dream Engine consolidation completed successfully.")
                    except Exception as e:
                        logger.error(f"Dream Engine consolidation failed: {e}", exc_info=True)
                        log_event(f"Dream Engine consolidation failed: {e}")


            # 5. Gather and Register Artifacts (Runs in SUCCESS, FAILED or CANCELLED status)
            # Write execution log file
            log_file = sandbox_dir / "execution.log"
            log_file.write_text("\n".join(logs), encoding="utf-8")
            registered_paths = set()
            
            # Register execution log file
            try:
                log_artifact = self.artifact_registry.register_file(
                    task_id=task.task_id,
                    worker_id=self.worker_id,
                    file_path=log_file,
                    artifact_type=ArtifactType.RUN_LOG
                )
                artifacts.append(log_artifact)
                registered_paths.add(str(log_file.resolve()))
            except Exception as e:
                logger.error(f"Failed to register log artifact: {e}")

            # Register task-scoped artifacts first; they are the canonical handoff surface.
            try:
                scanned = self.artifact_registry.scan_and_register_dir(
                    task_id=task.task_id,
                    worker_id=self.worker_id,
                    dir_path=artifacts_dir
                )
                for art in scanned:
                    if art.path not in registered_paths:
                        artifacts.append(art)
                        registered_paths.add(art.path)
            except Exception as e:
                logger.error(f"Failed to scan and register task artifact output dir: {e}")

            # For shared-workspace tasks, also register project files changed during the run.
            if task.workspace_root:
                try:
                    for changed_file in self._changed_workspace_files(workspace_dir, workspace_snapshot):
                        resolved = str(changed_file.resolve())
                        if resolved in registered_paths:
                            continue
                        art = self.artifact_registry.register_file(
                            task_id=task.task_id,
                            worker_id=self.worker_id,
                            file_path=changed_file,
                            artifact_type=ArtifactType.FILE
                        )
                        artifacts.append(art)
                        registered_paths.add(art.path)
                except Exception as e:
                    logger.error(f"Failed to register changed workspace files: {e}")

            # Legacy fallback: tasks without workspace_root still generate files in the sandbox.
            if not task.workspace_root:
                try:
                    scanned = self.artifact_registry.scan_and_register_dir(
                        task_id=task.task_id,
                        worker_id=self.worker_id,
                        dir_path=sandbox_dir
                    )
                    for art in scanned:
                        if art.path not in registered_paths:
                            artifacts.append(art)
                            registered_paths.add(art.path)
                except Exception as e:
                    logger.error(f"Failed to scan and register sandbox artifacts: {e}")

        except Exception as e:
            status = TaskStatus.FAILED
            error_msg = f"AgentLoop execution crashed: {str(e)}\n{traceback.format_exc()}"
            log_event(error_msg)
            logger.error(f"Execution crashed on task {task.task_id}: {e}", exc_info=True)
            
            # Re-write log file with traceback
            try:
                log_file = sandbox_dir / "execution.log"
                log_file.write_text("\n".join(logs), encoding="utf-8")
            except Exception:
                pass
        finally:
            self._current_task_id = None
            self.clear_heartbeat()
            # If daemon was not originally running in a loop, restore its state
            # unless a shutdown signal changed self.running to False.
            if not was_running and self.running:
                self.running = False
            if agent_loop_task and not agent_loop_task.done():
                agent_loop_task.cancel()
                try:
                    await agent_loop_task
                except Exception:
                    pass

        duration_ms = (time.time() - start_time) * 1000
        
        # Build WorkerResult
        result = WorkerResult(
            task_id=task.task_id,
            worker_id=self.worker_id,
            status=status,
            artifacts=artifacts,
            logs="\n".join(logs),
            error=error_msg,
            duration_ms=duration_ms
        )
        
        # Publish result to Redis Stream
        try:
            self.event_bus.publish_result(self.results_stream, result)
            self.event_bus.ack_message(self.tasks_stream, self.group_name, message_id)
            self.event_bus.delete_message(self.tasks_stream, message_id)
            logger.info(f"Task {task.task_id} execution result published. Stream message ACKed & Cleaned.")
        except Exception as e:
            logger.error(f"Failed to publish result or ACK message for task {task.task_id}: {e}")

    def update_heartbeat(self, task_id: str):
        """
        Updates worker heartbeat in SQLite.
        """
        try:
            self.event_bus.set_heartbeat(self.worker_id, task_id, "RUNNING")
            logger.debug(f"Heartbeat updated for worker {self.worker_id} on task {task_id}")
        except Exception as e:
            logger.warning(f"Failed to update heartbeat in SQLite: {e}")

    def clear_heartbeat(self):
        """
        Clears worker heartbeat from SQLite.
        """
        try:
            self.event_bus.clear_heartbeat(self.worker_id)
        except Exception as e:
            logger.warning(f"Failed to clear heartbeat in SQLite: {e}")

if __name__ == "__main__":
    daemon = WorkerDaemon()
    daemon.run()
