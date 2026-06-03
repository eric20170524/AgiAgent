import os
import sys
import json
import time
import logging
import asyncio
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

from .models import TaskDAG, DAGNode, DAGNodeStatus, WorkerTask, WorkerResult, TaskStatus
from .event_bus import EventBusManager

# Add base_dir to sys.path to resolve nanobot_core imports
base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../NanoMate"))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)
    sys.path.insert(0, os.path.join(base_dir, "nanobot_core"))

try:
    from nanobot.config.loader import load_config
    from nanobot.cli.commands import _make_provider
    NANOBOT_CORE_AVAILABLE = True
except ImportError:
    NANOBOT_CORE_AVAILABLE = False

logger = logging.getLogger("Orchestrator")

class Orchestrator:
    """
    Antigravity Orchestrator Brain.
    Plans goals into a TaskDAG using LLM, schedules concurrent task execution on
    Redis Streams, and manages O-T-A-R (Pain Feedback Self-Healing / Retries).
    """
    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        tasks_stream: str = "agent-os:tasks",
        results_stream: str = "agent-os:results",
        orchestrator_group: str = "orchestrator-group",
        orchestrator_id: str = "orchestrator-brain",
        max_retries: int = 3
    ):
        self.event_bus = EventBusManager(redis_url)
        self.tasks_stream = tasks_stream
        self.results_stream = results_stream
        self.orchestrator_group = orchestrator_group
        self.orchestrator_id = orchestrator_id
        self.max_retries = max_retries
        self.llm_provider = None
        
        # Load LLM provider from runtime config
        if NANOBOT_CORE_AVAILABLE:
            try:
                self.config = load_config()
                self.llm_provider = _make_provider(self.config)
                logger.info("Successfully loaded LLMProvider for Orchestrator")
            except Exception as e:
                logger.warning(f"Failed to load standard LLMProvider: {e}. Fallback to mock/none allowed in tests.")

    async def plan_dag(self, goal: str, dag_id: str, default_artifacts_out: str) -> TaskDAG:
        """
        Calls LLM to break down a high-level goal into a structured TaskDAG.
        """
        if not self.llm_provider:
            raise RuntimeError("LLMProvider not initialized; cannot plan DAG.")

        system_prompt = (
            "You are the Antigravity Orchestrator Brain. Your role is to break down a user's high-level goal "
            "into a Directed Acyclic Graph (DAG) of sub-tasks for execution by localized edge workers.\n"
            "Each task must have:\n"
            "1. 'task_id': A unique short identifier (e.g. 'repo_scan', 'test_run').\n"
            "2. 'goal': Specific instructions for this task.\n"
            "3. 'skills': List of required worker skills (e.g. 'vibe-coder', 'shell-executor').\n"
            "4. 'constraints': List of compliance/safety boundaries (e.g. 'only edit file X').\n"
            "5. 'dependencies': List of task_ids that this task depends on (must complete before this starts).\n\n"
            "Output must be a valid JSON object matching this schema:\n"
            "{\n"
            "  \"tasks\": [\n"
            "    {\n"
            "      \"task_id\": \"task_id_1\",\n"
            "      \"goal\": \"goal instructions\",\n"
            "      \"skills\": [\"skill1\"],\n"
            "      \"constraints\": [],\n"
            "      \"dependencies\": []\n"
            "    }\n"
            "  ]\n"
            "}\n"
            "Make sure dependencies are acyclic. Return only the JSON object."
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Please plan a task DAG for the goal: {goal}"}
        ]

        logger.info(f"Planning DAG for goal: {goal}")
        response = await self.llm_provider.chat_with_retry(messages=messages, temperature=0.2)
        if response.finish_reason == "error":
            raise RuntimeError(f"DAG planning failed due to LLM error: {response.content}")
        content = response.content or ""
        
        try:
            parsed = self._parse_json_response(content)
            tasks_list = parsed.get("tasks", [])
        except Exception as e:
            logger.error(f"Failed to parse DAG JSON from LLM: {content}. Error: {e}")
            raise ValueError(f"Invalid JSON returned by DAG Planner: {e}")

        workspace_root = Path(default_artifacts_out).resolve()
        task_artifacts_root = workspace_root / ".agentos" / "tasks"

        dag = TaskDAG(dag_id=dag_id)
        for t_dict in tasks_list:
            task_id = t_dict["task_id"]
            # Enforce task_id suffix or mapping to unique IDs for execution
            execution_task_id = f"{dag_id}:{task_id}"
            
            # Map sub-task dependencies to execution task IDs
            execution_deps = [f"{dag_id}:{dep}" for dep in t_dict.get("dependencies", [])]
            
            task = WorkerTask(
                task_id=execution_task_id,
                goal=t_dict["goal"],
                context_refs={
                    "workspace_root": str(workspace_root),
                    "artifacts_out": str(task_artifacts_root / task_id),
                },
                skills=t_dict.get("skills", []),
                constraints=t_dict.get("constraints", []),
                workspace_root=str(workspace_root),
                artifacts_out=str(task_artifacts_root / task_id)
            )
            
            node = DAGNode(
                task=task,
                dependencies=execution_deps,
                status=DAGNodeStatus.PENDING
            )
            dag.nodes[execution_task_id] = node

        # Validate that the DAG is acyclic
        self._validate_dag(dag)
        logger.info(f"Planned TaskDAG {dag_id} with {len(dag.nodes)} nodes")
        return dag

    def _parse_json_response(self, content: str) -> dict:
        content = content.strip()
        if content.startswith("```"):
            lines = content.splitlines()
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines[-1].startswith("```"):
                lines = lines[:-1]
            content = "\n".join(lines).strip()
        
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            start = content.find("{")
            end = content.rfind("}")
            if start != -1 and end != -1:
                try:
                    return json.loads(content[start:end+1])
                except json.JSONDecodeError:
                    pass
            raise

    def _validate_dag(self, dag: TaskDAG):
        """
        Validates that there are no dependency cycles and all dependencies exist.
        """
        # Build adjacency list
        graph = {node_id: node.dependencies for node_id, node in dag.nodes.items()}
        
        # Verify all referenced dependencies exist
        for node_id, deps in graph.items():
            for dep in deps:
                if dep not in dag.nodes:
                    raise ValueError(f"Task '{node_id}' depends on non-existent task '{dep}'")

        # DFS Cycle Detection
        visited = {} # None: unvisited, 1: visiting, 2: visited
        def visit(node):
            if visited.get(node) == 1:
                raise ValueError(f"Dependency cycle detected in TaskDAG! Loop includes '{node}'")
            if visited.get(node) == 2:
                return
            visited[node] = 1
            for dep in graph.get(node, []):
                visit(dep)
            visited[node] = 2

        for node in graph:
            visit(node)

    async def execute_dag(self, dag: TaskDAG, poll_interval_s: float = 1.0) -> bool:
        """
        Scheduler Loop: Runs the DAG until complete (all SUCCESS or failure abort).
        """
        logger.info(f"Starting execution of TaskDAG {dag.dag_id}")
        self.event_bus.register_consumer_group(self.results_stream, self.orchestrator_group, start_id="0")
        
        while not self._is_dag_complete(dag):
            # 1. Dispatch runnable tasks
            await self._dispatch_runnable_tasks(dag)
            
            # 2. Check and consume results
            await self._poll_results(dag)
            
            # 3. Poll for orchestrator-level HITL responses
            await self._poll_hitl_responses_for_failures(dag)
            
            await asyncio.sleep(poll_interval_s)
            
        success = all(node.status == DAGNodeStatus.SUCCESS for node in dag.nodes.values())
        logger.info(f"Completed TaskDAG {dag.dag_id}. Overall Success: {success}")
        return success

    def _is_dag_complete(self, dag: TaskDAG) -> bool:
        """
        DAG is complete if all nodes are in terminal status (SUCCESS, FAILED, CANCELLED)
        or if we have reached a state where no progress is possible (deadlock due to failures).
        """
        all_terminal = all(node.status in (DAGNodeStatus.SUCCESS, DAGNodeStatus.FAILED, DAGNodeStatus.CANCELLED) for node in dag.nodes.values())
        if all_terminal:
            return True
            
        # Check if there are active running/suspended tasks or runnable tasks
        has_running = any(node.status in (DAGNodeStatus.RUNNING, DAGNodeStatus.SUSPENDED) for node in dag.nodes.values())
        has_runnable = len(self._get_runnable_nodes(dag)) > 0
        
        # If no tasks are running and none can be run, we are stuck (failed dependencies)
        if not has_running and not has_runnable:
            logger.warning("DAG scheduler is stuck: no tasks are running or runnable. Marking incomplete nodes as FAILED/CANCELLED.")
            for node_id, node in dag.nodes.items():
                if node.status not in (DAGNodeStatus.SUCCESS, DAGNodeStatus.FAILED, DAGNodeStatus.CANCELLED):
                    node.status = DAGNodeStatus.CANCELLED
            return True
            
        return False

    def _get_runnable_nodes(self, dag: TaskDAG) -> List[str]:
        runnable = []
        for node_id, node in dag.nodes.items():
            if node.status == DAGNodeStatus.PENDING:
                # Check dependencies
                deps_satisfied = True
                for dep in node.dependencies:
                    dep_node = dag.nodes.get(dep)
                    if not dep_node or dep_node.status != DAGNodeStatus.SUCCESS:
                        deps_satisfied = False
                        break
                if deps_satisfied:
                    runnable.append(node_id)
        return runnable

    async def _dispatch_runnable_tasks(self, dag: TaskDAG):
        runnable_ids = self._get_runnable_nodes(dag)
        for node_id in runnable_ids:
            node = dag.nodes[node_id]
            node.status = DAGNodeStatus.RUNNING
            self._attach_dependency_context(dag, node_id)
            logger.info(f"Scheduling task {node_id} to execution queue.")
            try:
                self.event_bus.publish_task(self.tasks_stream, node.task)
            except Exception as e:
                logger.error(f"Failed to publish task {node_id}: {e}")
                node.status = DAGNodeStatus.PENDING # Revert so we try again

    def _attach_dependency_context(self, dag: TaskDAG, node_id: str):
        """
        Adds completed dependency artifact paths to the task payload before dispatch.
        Dependencies already gate execution; this makes their outputs discoverable too.
        """
        node = dag.nodes[node_id]
        refs = dict(node.task.context_refs or {})
        dependency_artifacts = []
        files = list(refs.get("files", []))
        seen_files = set(files)

        for dep_id in node.dependencies:
            dep_node = dag.nodes.get(dep_id)
            if not dep_node or not dep_node.result:
                continue

            dep_entries = []
            for artifact in dep_node.result.artifacts:
                path = artifact.path
                if ".venv" in Path(path).parts:
                    continue
                entry = {
                    "task_id": dep_id,
                    "artifact_id": artifact.id,
                    "type": artifact.type.value if hasattr(artifact.type, "value") else str(artifact.type),
                    "path": path,
                }
                dependency_artifacts.append(entry)
                dep_entries.append(entry)
                if path not in seen_files:
                    files.append(path)
                    seen_files.add(path)

            if dep_entries:
                logger.info(f"Attached {len(dep_entries)} dependency artifacts from {dep_id} to {node_id}.")

        refs["dependency_artifacts"] = dependency_artifacts
        if files:
            refs["files"] = files
        refs["workspace_root"] = node.task.workspace_root
        refs["artifacts_out"] = node.task.artifacts_out
        node.task.context_refs = refs

    async def _poll_results(self, dag: TaskDAG):
        """
        Polls results from Redis stream and updates DAG nodes.
        """
        try:
            results = self.event_bus.consume_results(
                self.results_stream,
                self.orchestrator_group,
                self.orchestrator_id,
                count=10,
                block_ms=100
            )
            
            for msg_id, result in results:
                node_id = result.task_id
                if node_id in dag.nodes:
                    node = dag.nodes[node_id]
                    if node.status == DAGNodeStatus.RUNNING:
                        # Process completion
                        if result.status == TaskStatus.SUCCESS:
                            # Enforce artifact constraints
                            if not result.artifacts:
                                logger.warning(f"Task {node_id} succeeded but returned empty artifacts!")
                            else:
                                for art in result.artifacts:
                                    if not art.id.startswith("artifact://"):
                                        logger.warning(f"Task {node_id} returned invalid artifact ID format: {art.id}")
                            node.status = DAGNodeStatus.SUCCESS
                            node.result = result
                            logger.info(f"Task {node_id} completed successfully in {result.duration_ms:.1f}ms.")
                        elif result.status == TaskStatus.CANCELLED:
                            node.status = DAGNodeStatus.CANCELLED
                            node.result = result
                            logger.warn(f"Task {node_id} was cancelled.")
                        else:  # FAILED
                            logger.warn(f"Task {node_id} failed. Error: {result.error}")
                            await self._handle_task_failure(dag, node_id, result)
                        
                        # ACK the result message in the stream to clean up
                        self.event_bus.ack_message(self.results_stream, self.orchestrator_group, msg_id)
                        self.event_bus.delete_message(self.results_stream, msg_id)
        except Exception as e:
            logger.error(f"Error polling task results: {e}")

    async def _handle_task_failure(self, dag: TaskDAG, node_id: str, result: WorkerResult):
        """
        O-T-A-R Self-healing loop: Analyzes failure and determines whether to retry or fail.
        """
        node = dag.nodes[node_id]
        node.result = result
        
        if node.retry_count < self.max_retries:
            node.retry_count += 1
            logger.info(f"Triggering O-T-A-R healing for task {node_id} (Attempt {node.retry_count}/{self.max_retries})")
            
            # Consult LLM for self-healing strategy
            recovery_decision = await self._plan_recovery(node.task, result)
            action = recovery_decision.get("action", "retry").lower()
            
            if action == "retry":
                # We update the goal to include the LLM's recommended feedback/fixing instructions
                feedback = recovery_decision.get("feedback", "")
                if feedback:
                    logger.info(f"Self-healing generated feedback for task {node_id}: {feedback}")
                    original_goal = node.task.goal
                    # We inject the pain feedback/guideline into constraints/goal
                    node.task.goal = f"{original_goal}\n\n[OTAR SELF-HEALING PAIN FEEDBACK]:\nYour previous run failed with: {result.error}\nFix/correction guideline:\n{feedback}"
                
                node.status = DAGNodeStatus.PENDING
                logger.info(f"Rescheduled failed task {node_id} for retry.")
                
            elif action == "compensate":
                # Generate a brand new remediation/compensating task, insert it before this task
                compensate_task_dict = recovery_decision.get("compensate_task", {})
                if compensate_task_dict:
                    comp_id = f"{node_id}:compensate-{node.retry_count}"
                    comp_task = WorkerTask(
                        task_id=comp_id,
                        goal=compensate_task_dict.get("goal", "Run repair operations"),
                        context_refs={
                            "workspace_root": node.task.workspace_root,
                            "artifacts_out": str(Path(node.task.artifacts_out).parent / f"compensate-{node.retry_count}"),
                        },
                        skills=compensate_task_dict.get("skills", []),
                        constraints=compensate_task_dict.get("constraints", []),
                        workspace_root=node.task.workspace_root,
                        artifacts_out=str(Path(node.task.artifacts_out).parent / f"compensate-{node.retry_count}")
                    )
                    comp_node = DAGNode(
                        task=comp_task,
                        dependencies=list(node.dependencies), # It runs after whatever this node depended on
                        status=DAGNodeStatus.PENDING
                    )
                    # The original node now depends on this compensate task
                    node.dependencies.append(comp_id)
                    node.status = DAGNodeStatus.PENDING
                    
                    dag.nodes[comp_id] = comp_node
                    logger.info(f"Dynamically inserted compensation task {comp_id} to fix failure of {node_id}.")
                else:
                    # Fallback to normal retry if compensate details are missing
                    node.status = DAGNodeStatus.PENDING
            else: # abort or invalid action
                logger.warn(f"OTAR planned abort/invalid action for task {node_id}. Suspending task for human intervention.")
                await self._suspend_task_for_hitl(dag, node_id, f"OTAR planned abort. Reason: {result.error}")
        else:
            logger.error(f"Task {node_id} exceeded maximum retries. Suspending task for human intervention.")
            await self._suspend_task_for_hitl(dag, node_id, f"Exceeded maximum retries ({self.max_retries}). Error: {result.error}")

    async def _suspend_task_for_hitl(self, dag: TaskDAG, node_id: str, reason: str):
        node = dag.nodes[node_id]
        node.status = DAGNodeStatus.SUSPENDED
        
        # Publish request to SQLite cancellations/message queue
        try:
            self.event_bus.publish_hitl_request(
                task_id=node_id,
                worker_id="orchestrator",
                reason=reason,
                command="OTAR_RETRY_WITH_FEEDBACK"
            )
            logger.info(f"Published orchestrator HITL suspension request for task {node_id}: {reason}")
        except Exception as e:
            logger.error(f"Failed to publish orchestrator HITL request: {e}")

    async def _poll_hitl_responses_for_failures(self, dag: TaskDAG):
        """
        Polls the hitl_responses table for decisions on suspended tasks.
        """
        suspended_nodes = [node_id for node_id, node in dag.nodes.items() if node.status == DAGNodeStatus.SUSPENDED]
        if not suspended_nodes:
            return
            
        try:
            responses = self.event_bus.get_hitl_responses()
            
            decisions = {}
            for msg_id, fields in responses:
                tid = fields.get("task_id")
                if tid in suspended_nodes:
                    decisions[tid] = (msg_id, fields)
                    
            for node_id in suspended_nodes:
                if node_id in decisions:
                    msg_id, fields = decisions[node_id]
                    decision = fields.get("decision", "").strip().lower()
                    
                    logger.info(f"Orchestrator received HITL response for suspended task {node_id}: decision='{decision}'")
                    node = dag.nodes[node_id]
                    
                    if decision in ("reject", "abort"):
                        node.status = DAGNodeStatus.FAILED
                        logger.error(f"User rejected/aborted recovery for task {node_id}.")
                        self._propagate_cancellation(dag, node_id)
                    else:
                        logger.info(f"User approved retry for task {node_id}. Resetting retry count and scheduling.")
                        node.retry_count = 0
                        original_goal = node.task.goal
                        if "[HUMAN RECOVERY FEEDBACK]" in original_goal:
                            parts = original_goal.split("[HUMAN RECOVERY FEEDBACK]")
                            original_goal = parts[0].strip()
                            
                        user_feedback = decision if decision not in ("approve", "retry") else "Retry execution."
                        node.task.goal = f"{original_goal}\n\n[HUMAN RECOVERY FEEDBACK]:\n{user_feedback}"
                        node.status = DAGNodeStatus.PENDING
                        
                    try:
                        self.event_bus.delete_hitl_response(msg_id)
                    except Exception as e:
                        logger.error(f"Failed to delete response message: {e}")
        except Exception as e:
            logger.error(f"Error polling HITL responses in orchestrator: {e}")

    def _propagate_cancellation(self, dag: TaskDAG, failed_node_id: str):
        """
        Recursively marks all downstream tasks dependent on the failed task as CANCELLED.
        """
        for node_id, node in dag.nodes.items():
            if failed_node_id in node.dependencies and node.status not in (DAGNodeStatus.SUCCESS, DAGNodeStatus.FAILED, DAGNodeStatus.CANCELLED):
                logger.warn(f"Cancelling downstream task {node_id} due to dependency failure: {failed_node_id}")
                node.status = DAGNodeStatus.CANCELLED
                self._propagate_cancellation(dag, node_id)

    async def _plan_recovery(self, task: WorkerTask, result: WorkerResult) -> dict:
        """
        Queries LLM with failed task, stdout logs and stderr to plan a recovery action.
        """
        if not self.llm_provider:
            # Fallback for testing/missing provider
            return {"action": "retry", "feedback": "Retry execution directly."}

        system_prompt = (
            "You are the Antigravity O-T-A-R (Pain Feedback Self-Healing) Engine.\n"
            "An execution task failed. Your job is to analyze the task, its constraints, the execution log, "
            "and the error details to decide the recovery strategy.\n\n"
            "Choose one of the following recovery actions:\n"
            "1. 'retry': Re-run the task. You MUST provide 'feedback' explaining what went wrong and "
            "how to fix it (e.g. how to modify code or parameters to avoid the error).\n"
            "2. 'compensate': Dynamically inject a temporary remediation task (like installing a missing dependency "
            "or running a cleanup script) to run before retrying this task. Provide the 'compensate_task' parameters "
            "(goal, skills, constraints).\n"
            "3. 'abort': If the error is fatal, completely unrecoverable, or represents an insolvable issue.\n\n"
            "Output must be a valid JSON object matching this schema:\n"
            "{\n"
            "  \"action\": \"retry\" | \"compensate\" | \"abort\",\n"
            "  \"feedback\": \"detailed instructions/guidelines for the model on the retry\",\n"
            "  \"compensate_task\": {\n"
            "    \"goal\": \"goal of compensating task\",\n"
            "    \"skills\": [\"skill1\"],\n"
            "    \"constraints\": []\n"
            "  }\n"
            "}\n"
            "Return only the JSON object."
        )

        user_content = (
            f"Failed Task ID: {task.task_id}\n"
            f"Original Task Goal: {task.goal}\n"
            f"Task Constraints: {task.constraints}\n"
            f"Error Details:\n{result.error or 'Unknown error'}\n\n"
            f"Tail-end Execution Logs:\n{result.logs[-5000:]}\n"
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content}
        ]

        logger.info(f"Querying OTAR healing strategy for {task.task_id}...")
        try:
            response = await self.llm_provider.chat_with_retry(messages=messages, temperature=0.2)
            if response.finish_reason == "error":
                raise RuntimeError(f"OTAR failed due to LLM error: {response.content}")
            return self._parse_json_response(response.content or "")
        except Exception as e:
            logger.error(f"Error querying OTAR model: {e}")
            return {"action": "retry", "feedback": f"Auto-retry after error: {e}"}
