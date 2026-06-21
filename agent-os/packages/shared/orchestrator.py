import os
import sys
import json
import time
import logging
import asyncio
import hashlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

from .models import TaskDAG, DAGNode, DAGNodeStatus, WorkerTask, WorkerResult, TaskStatus
from .event_bus import EventBusManager
from .capability_registry import CapabilityRegistry
from .context_broker import ContextBroker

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
        self.capabilities = CapabilityRegistry()
        self.last_planning_trace: dict[str, Any] = {}
        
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

        capability_catalog = self.capabilities.build_planner_catalog()
        capability_snapshot = self.capabilities.build_capability_contract_snapshot(capability_catalog)
        capability_snapshot_ref = self.capabilities.compact_capability_snapshot_ref(capability_snapshot)
        recommended_patterns = self.capabilities.recommend_dag_patterns(goal)
        planning_trace = self._new_planning_trace(goal, capability_catalog, recommended_patterns, capability_snapshot)
        self.last_planning_trace = planning_trace
        recommended_patterns_prompt = ""
        if recommended_patterns:
            recommended_patterns_prompt = (
                "Recommended dag_patterns for this goal, selected by keyword match:\n"
                f"{json.dumps(recommended_patterns, ensure_ascii=False, indent=2)}\n\n"
            )
        system_prompt = (
            "You are the Antigravity Orchestrator Brain. Your role is to break down a user's high-level goal "
            "into a capability-orchestrated Directed Acyclic Graph (DAG) of sub-tasks for execution by localized edge workers.\n"
            "Each task is a subagent execution unit. Choose an agent_profile, required tools, and NanoMate skills from "
            "the capability catalog below. Prefer concrete, available skills over generic labels.\n\n"
            "Capability catalog:\n"
            f"{capability_catalog}\n\n"
            f"{recommended_patterns_prompt}"
            "Use dag_patterns for common end-to-end decompositions before inventing a new structure. "
            "Use each profile's planning_template to decide when a node is needed, which nodes should usually precede "
            "or follow it, what to avoid, and what handoff evidence downstream nodes will need.\n\n"
            "Each task must have:\n"
            "1. 'task_id': A unique short identifier (e.g. 'repo_scan', 'test_run').\n"
            "2. 'agent_profile': One profile name from the catalog, such as 'frontend_designer' for page/UI work.\n"
            "3. 'goal': Specific instructions for this task.\n"
            "4. 'recommended_skills': NanoMate skill names from the catalog; leave empty if none fit.\n"
            "5. 'required_tools': Tool names this subagent is expected to use.\n"
            "6. 'constraints': Compliance/safety boundaries (e.g. 'only edit file X').\n"
            "7. 'handoff_contract': Expected artifacts plus optional evidence requirements for downstream tasks. "
            "Use {\"artifacts\": [...], \"evidence\": {artifact_name: [evidence_type]}} when a task needs concrete proof "
            "such as screenshot_artifact, file_artifact, report_artifact, run_log, response_excerpt, or artifact_name.\n"
            "8. 'target_paths': Workspace-relative files or directories this task is likely to inspect, edit, or verify; use [] if unknown.\n"
            "9. 'dependencies': List of task_ids that this task depends on (must complete before this starts).\n\n"
            "For frontend page or component design, use agent_profile='frontend_designer' and include "
            "'frontend-design', 'web-component-design', and 'webapp-testing' when available.\n"
            "Do not invent worker processes or subagent tools. The orchestrator derives execution_route from the selected profile.\n"
            "Output must be a valid JSON object matching this schema:\n"
            "{\n"
            "  \"tasks\": [\n"
            "    {\n"
            "      \"task_id\": \"task_id_1\",\n"
            "      \"agent_profile\": \"general_implementer\",\n"
            "      \"goal\": \"goal instructions\",\n"
            "      \"recommended_skills\": [\"skill1\"],\n"
            "      \"required_tools\": [\"read_file\", \"edit_file\"],\n"
            "      \"constraints\": [],\n"
            "      \"handoff_contract\": {\"artifacts\": [\"changed_files\"], \"evidence\": {\"changed_files\": [\"file_artifact\"]}},\n"
            "      \"target_paths\": [\"src\"],\n"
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
            tasks_list = self._planner_tasks_from_content(content)
            planning_trace["attempts"].append(
                self._planner_attempt_trace(1, "initial", content, tasks_list=tasks_list)
            )
        except Exception as e:
            planning_trace["attempts"].append(
                self._planner_attempt_trace(1, "initial", content, validation_error=str(e))
            )
            planning_trace["repair_attempted"] = True
            logger.warning(f"DAG planner output failed validation; requesting one repair. Error: {e}")
            content = await self._repair_planner_response(messages, content, str(e))
            try:
                tasks_list = self._planner_tasks_from_content(content)
                planning_trace["attempts"].append(
                    self._planner_attempt_trace(2, "repair", content, tasks_list=tasks_list)
                )
                planning_trace["repair_succeeded"] = True
            except Exception as repair_error:
                planning_trace["attempts"].append(
                    self._planner_attempt_trace(2, "repair", content, validation_error=str(repair_error))
                )
                planning_trace["repair_succeeded"] = False
                self.last_planning_trace = planning_trace
                logger.error(f"Failed to repair DAG planner JSON. Error: {repair_error}. Content: {content}")
                raise ValueError(f"Invalid JSON returned by DAG Planner after repair: {repair_error}") from repair_error
        planning_trace["pattern_alignment"] = self._pattern_alignment_trace(tasks_list, recommended_patterns)
        planning_trace["pattern_quality"] = self._pattern_quality_trace(planning_trace["pattern_alignment"])
        content, tasks_list = await self._maybe_repair_pattern_quality(
            planning_trace=planning_trace,
            messages=messages,
            content=content,
            tasks_list=tasks_list,
            recommended_patterns=recommended_patterns,
        )
        content, tasks_list = await self._maybe_repair_capability_labels(
            planning_trace=planning_trace,
            messages=messages,
            content=content,
            tasks_list=tasks_list,
        )
        planning_trace["pattern_alignment"] = self._pattern_alignment_trace(tasks_list, recommended_patterns)
        planning_trace["pattern_quality"] = self._pattern_quality_trace(planning_trace["pattern_alignment"])
        planning_trace["final_task_count"] = len(tasks_list)

        workspace_root = Path(default_artifacts_out).resolve()
        task_artifacts_root = workspace_root / ".agentos" / "tasks"

        dag = TaskDAG(dag_id=dag_id, planning_trace=planning_trace)
        for t_dict in tasks_list:
            task_id = t_dict["task_id"]
            capabilities = self.capabilities.resolve_task_capabilities(t_dict)
            target_paths = self._as_list(t_dict.get("target_paths"))
            # Enforce task_id suffix or mapping to unique IDs for execution
            execution_task_id = f"{dag_id}:{task_id}"
            
            # Map sub-task dependencies to execution task IDs
            execution_deps = [f"{dag_id}:{dep}" for dep in t_dict.get("dependencies", [])]
            
            context_refs = {
                "workspace_root": str(workspace_root),
                "artifacts_out": str(task_artifacts_root / task_id),
                "agent_profile": capabilities["agent_profile"],
                "active_skills": capabilities["skills"],
                "active_skill_context_chars": capabilities["active_skill_context_chars"],
                "required_tools": capabilities["required_tools"],
                "execution_route": capabilities["execution_route"],
                "model_policy": capabilities["model_policy"],
                "hook_policy": capabilities["hook_policy"],
                "tool_policy": capabilities["tool_policy"],
                "context_budget_policy": capabilities["context_budget_policy"],
                "handoff_contract": capabilities["handoff_contract"],
                "profile_briefing": capabilities["profile_briefing"],
                "profile_context_files": capabilities["profile_context_files"],
                "capability_binding": capabilities["capability_binding"],
                "capability_snapshot_ref": capability_snapshot_ref,
                "target_paths": target_paths,
                "unresolved_skills": capabilities["unresolved_skills"],
                "unresolved_tools": capabilities["unresolved_tools"],
            }
            context_refs["capability_contract"] = self._build_node_capability_contract(
                execution_task_id,
                capabilities,
                context_refs,
            )
            context_refs["context_manifest"] = ContextBroker().collect_context_manifest(context_refs)
            planning_trace["capability_bindings"].append(
                self._compact_capability_binding_trace(execution_task_id, capabilities["capability_binding"])
            )

            task = WorkerTask(
                task_id=execution_task_id,
                goal=t_dict["goal"],
                context_refs=context_refs,
                agent_profile=capabilities["agent_profile"],
                skills=capabilities["skills"],
                required_tools=capabilities["required_tools"],
                execution_route=capabilities["execution_route"],
                capability_contract=context_refs["capability_contract"],
                constraints=t_dict.get("constraints", []),
                handoff_contract=capabilities["handoff_contract"],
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
        self._apply_capability_label_gate(dag, workspace_root, task_artifacts_root)
        self._validate_dag(dag)
        self._apply_pattern_quality_gate(dag, workspace_root, task_artifacts_root)
        self._validate_dag(dag)
        self._refresh_capability_audit(dag)
        self.last_planning_trace = planning_trace
        logger.info(f"Planned TaskDAG {dag_id} with {len(dag.nodes)} nodes")
        return dag

    def _new_planning_trace(
        self,
        goal: str,
        capability_catalog: str,
        recommended_patterns: List[dict[str, Any]] | None = None,
        capability_snapshot: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            catalog = json.loads(capability_catalog)
        except json.JSONDecodeError:
            catalog = {}
        profiles = catalog.get("agent_profiles") if isinstance(catalog, dict) else []
        patterns = catalog.get("dag_patterns") if isinstance(catalog, dict) else []
        skills = catalog.get("skills") if isinstance(catalog, dict) else []
        tools = catalog.get("allowed_tools") if isinstance(catalog, dict) else []
        template_count = 0
        if isinstance(profiles, list):
            template_count = sum(
                1
                for profile in profiles
                if isinstance(profile, dict)
                and isinstance(profile.get("planning_template"), dict)
                and profile.get("planning_template")
            )
        return {
            "version": 1,
            "schema_gate": "planner_payload_v1",
            "goal_chars": len(goal or ""),
            "capability_catalog": {
                "profile_count": len(profiles) if isinstance(profiles, list) else 0,
                "dag_pattern_count": len(patterns) if isinstance(patterns, list) else 0,
                "skill_count": len(skills) if isinstance(skills, list) else 0,
                "allowed_tool_count": len(tools) if isinstance(tools, list) else 0,
                "planning_template_count": template_count,
                "catalog_sha256": hashlib.sha256(capability_catalog.encode("utf-8")).hexdigest()[:16],
                "snapshot_sha256": str((capability_snapshot or {}).get("snapshot_sha256") or ""),
            },
            "capability_contract_snapshot": capability_snapshot or {},
            "recommended_dag_patterns": [
                {
                    "name": str(pattern.get("name") or ""),
                    "matched_keywords": self._as_list(pattern.get("matched_keywords")),
                    "match_score": int(pattern.get("match_score") or 0),
                }
                for pattern in (recommended_patterns or [])
            ],
            "repair_attempted": False,
            "repair_succeeded": False,
            "quality_repair_attempted": False,
            "quality_repair_succeeded": False,
            "quality_repair_accepted": False,
            "capability_repair_attempted": False,
            "capability_repair_succeeded": False,
            "capability_repair_accepted": False,
            "capability_label_quality": {
                "version": 1,
                "ok": True,
                "issue_count": 0,
                "tasks_with_issues": 0,
                "issues": [],
            },
            "capability_binding_version": 1,
            "capability_bindings": [],
            "pattern_quality": {
                "version": 1,
                "gate_mode": "off",
                "action": "off",
                "ok": True,
                "warning_count": 0,
                "warnings": [],
            },
            "attempts": [],
        }

    def _compact_capability_binding_trace(self, node_id: str, binding: dict[str, Any]) -> dict[str, Any]:
        profile = binding.get("profile") if isinstance(binding, dict) else {}
        resolved = binding.get("resolved") if isinstance(binding, dict) else {}
        route = binding.get("route_binding") if isinstance(binding, dict) else {}
        model_policy = binding.get("model_policy_binding") if isinstance(binding, dict) else {}
        hook_policy = binding.get("hook_policy_binding") if isinstance(binding, dict) else {}
        filtered = binding.get("filtered") if isinstance(binding, dict) else {}
        skill_bindings = binding.get("skill_bindings") if isinstance(binding, dict) else []
        tool_bindings = binding.get("tool_bindings") if isinstance(binding, dict) else []
        if not isinstance(profile, dict):
            profile = {}
        if not isinstance(resolved, dict):
            resolved = {}
        if not isinstance(route, dict):
            route = {}
        if not isinstance(model_policy, dict):
            model_policy = {}
        if not isinstance(hook_policy, dict):
            hook_policy = {}
        if not isinstance(filtered, dict):
            filtered = {}
        return {
            "node_id": node_id,
            "agent_profile": str(resolved.get("agent_profile") or profile.get("name") or ""),
            "profile_source": str(profile.get("source") or ""),
            "requested_profile": str(profile.get("requested") or ""),
            "matched_keywords": self._as_list(profile.get("matched_keywords")),
            "worker_pool": str(route.get("worker_pool") or resolved.get("worker_pool") or ""),
            "model_policy_source": str(model_policy.get("source") or ""),
            "model_provider": str(model_policy.get("provider") or ""),
            "model": str(model_policy.get("model") or ""),
            "hook_policy_source": str(hook_policy.get("source") or ""),
            "hook_policy_mode": str(hook_policy.get("mode") or ""),
            "skill_sources": self._source_counts(skill_bindings),
            "tool_sources": self._source_counts(tool_bindings),
            "unresolved_skill_count": len(self._as_list(filtered.get("unresolved_skills"))),
            "unresolved_tool_count": len(filtered.get("unresolved_tools") or [])
            if isinstance(filtered.get("unresolved_tools"), list)
            else 0,
        }

    @staticmethod
    def _source_counts(items: Any) -> dict[str, int]:
        counts: dict[str, int] = {}
        if not isinstance(items, list):
            return counts
        for item in items:
            if not isinstance(item, dict):
                continue
            source = str(item.get("source") or "").strip()
            if source:
                counts[source] = counts.get(source, 0) + 1
        return dict(sorted(counts.items()))

    def _pattern_alignment_trace(
        self,
        tasks_list: List[dict[str, Any]],
        recommended_patterns: List[dict[str, Any]] | None,
    ) -> List[dict[str, Any]]:
        if not recommended_patterns:
            return []

        profile_by_task_id = {
            str(task.get("task_id") or ""): str(task.get("agent_profile") or "inferred")
            for task in tasks_list
            if task.get("task_id")
        }
        used_profiles = set(profile_by_task_id.values())
        edges = set()
        for task in tasks_list:
            target_profile = str(task.get("agent_profile") or "inferred")
            for dep in self._as_list(task.get("dependencies")):
                source_profile = profile_by_task_id.get(dep)
                if source_profile:
                    edges.add((source_profile, target_profile))

        alignment = []
        for pattern in recommended_patterns:
            expected_profiles = self._as_list(pattern.get("profiles"))
            dependency_flow = [
                pair
                for pair in pattern.get("dependency_flow") or []
                if isinstance(pair, list) and len(pair) == 2
            ]
            missing_profiles = [profile for profile in expected_profiles if profile not in used_profiles]
            matched_profiles = [profile for profile in expected_profiles if profile in used_profiles]
            missing_edges = [
                f"{pair[0]}->{pair[1]}"
                for pair in dependency_flow
                if (str(pair[0]), str(pair[1])) not in edges
            ]
            matched_edges = [
                f"{pair[0]}->{pair[1]}"
                for pair in dependency_flow
                if (str(pair[0]), str(pair[1])) in edges
            ]
            alignment.append({
                "name": str(pattern.get("name") or ""),
                "matched_keywords": self._as_list(pattern.get("matched_keywords")),
                "quality_gate": self.capabilities.pattern_quality_gate_for(pattern),
                "expected_profiles": expected_profiles,
                "matched_profiles": matched_profiles,
                "missing_profiles": missing_profiles,
                "matched_dependency_flow": matched_edges,
                "missing_dependency_flow": missing_edges,
            })
        return alignment

    def _pattern_quality_trace(self, pattern_alignment: List[dict[str, Any]] | None) -> dict[str, Any]:
        """Turn canonical pattern alignment gaps into an auditable warning-mode gate."""
        warnings: list[dict[str, Any]] = []
        for item in pattern_alignment or []:
            if not isinstance(item, dict):
                continue
            gate_policy = item.get("quality_gate") if isinstance(item.get("quality_gate"), dict) else {}
            gate_policy = self.capabilities.normalize_planning_quality_gate(gate_policy)
            gate_mode = str(gate_policy.get("mode") or "warn")
            if gate_mode == "off":
                continue
            missing_profiles = self._as_list(item.get("missing_profiles"))
            missing_flow = self._as_list(item.get("missing_dependency_flow"))
            if not missing_profiles and not missing_flow:
                continue

            expected_profiles = self._as_list(item.get("expected_profiles"))
            matched_profiles = self._as_list(item.get("matched_profiles"))
            matched_flow = self._as_list(item.get("matched_dependency_flow"))
            total_expected = len(expected_profiles) + len(missing_flow) + len(matched_flow)
            total_matched = len(matched_profiles) + len(matched_flow)
            coverage = 1.0
            if total_expected:
                coverage = round(total_matched / total_expected, 3)
            min_coverage = float(gate_policy.get("min_coverage", 1.0))
            if coverage >= min_coverage:
                continue

            warnings.append({
                "type": "dag_pattern_alignment_gap",
                "severity": "warning",
                "gate_mode": gate_mode,
                "pattern": str(item.get("name") or ""),
                "matched_keywords": self._as_list(item.get("matched_keywords")),
                "missing_profiles": missing_profiles,
                "missing_dependency_flow": missing_flow,
                "coverage": coverage,
                "min_coverage": min_coverage,
                "reason": self._pattern_quality_reason(str(item.get("name") or ""), missing_profiles, missing_flow),
            })

        action = self._pattern_quality_action(warnings)
        return {
            "version": 1,
            "gate_mode": action,
            "action": action,
            "ok": len(warnings) == 0,
            "warning_count": len(warnings),
            "warnings": warnings,
        }

    @staticmethod
    def _pattern_quality_action(warnings: list[dict[str, Any]]) -> str:
        priority = {"off": 0, "warn": 1, "hitl": 2, "block": 3}
        selected = "off"
        for warning in warnings:
            if not isinstance(warning, dict):
                continue
            mode = str(warning.get("gate_mode") or "warn").strip().lower()
            if priority.get(mode, 1) > priority.get(selected, 0):
                selected = mode if mode in priority else "warn"
        return selected if warnings else "off"

    @staticmethod
    def _pattern_quality_reason(pattern_name: str, missing_profiles: list[str], missing_flow: list[str]) -> str:
        parts = []
        if missing_profiles:
            parts.append(f"missing profiles: {', '.join(missing_profiles)}")
        if missing_flow:
            parts.append(f"missing dependency flow: {', '.join(missing_flow)}")
        detail = "; ".join(parts) if parts else "alignment gap"
        return f"Recommended DAG pattern '{pattern_name}' has {detail}."

    async def _maybe_repair_pattern_quality(
        self,
        planning_trace: dict[str, Any],
        messages: List[dict[str, str]],
        content: str,
        tasks_list: List[dict[str, Any]],
        recommended_patterns: List[dict[str, Any]] | None,
    ) -> tuple[str, List[dict[str, Any]]]:
        pattern_quality = planning_trace.get("pattern_quality") if isinstance(planning_trace.get("pattern_quality"), dict) else {}
        warnings = pattern_quality.get("warnings") if isinstance(pattern_quality, dict) else []
        action = str(pattern_quality.get("action") or pattern_quality.get("gate_mode") or "off").strip().lower()
        if action == "off" or not isinstance(warnings, list) or not warnings:
            planning_trace["quality_repair_attempted"] = False
            planning_trace["quality_repair_succeeded"] = False
            return content, tasks_list

        planning_trace["quality_repair_attempted"] = True
        planning_trace["quality_repair_succeeded"] = False
        planning_trace["quality_repair_accepted"] = False
        planning_trace["quality_repair_before"] = self._compact_pattern_quality_for_trace(pattern_quality)

        logger.warning("Planner DAG has canonical pattern gaps; requesting one quality repair before applying gate.")
        try:
            repaired_content = await self._repair_planner_pattern_quality(messages, content, pattern_quality)
            repaired_tasks = self._planner_tasks_from_content(repaired_content)
            repaired_alignment = self._pattern_alignment_trace(repaired_tasks, recommended_patterns)
            repaired_quality = self._pattern_quality_trace(repaired_alignment)
            planning_trace["attempts"].append(
                self._planner_attempt_trace(
                    len(planning_trace.get("attempts") or []) + 1,
                    "quality_repair",
                    repaired_content,
                    tasks_list=repaired_tasks,
                )
            )
            planning_trace["quality_repair_succeeded"] = True
            planning_trace["quality_repair_after"] = self._compact_pattern_quality_for_trace(repaired_quality)

            if self._pattern_quality_improved(pattern_quality, repaired_quality):
                planning_trace["quality_repair_accepted"] = True
                planning_trace["pattern_alignment"] = repaired_alignment
                planning_trace["pattern_quality"] = repaired_quality
                return repaired_content, repaired_tasks

            planning_trace["quality_repair_rejected_reason"] = "quality_not_improved"
            return content, tasks_list
        except Exception as repair_error:
            planning_trace["attempts"].append(
                self._planner_attempt_trace(
                    len(planning_trace.get("attempts") or []) + 1,
                    "quality_repair",
                    "",
                    validation_error=str(repair_error),
                )
            )
            planning_trace["quality_repair_error"] = str(repair_error)
            logger.warning(f"Planner quality repair failed; keeping original DAG before quality gate. Error: {repair_error}")
            return content, tasks_list

    async def _repair_planner_pattern_quality(
        self,
        original_messages: List[dict[str, str]],
        current_content: str,
        pattern_quality: dict[str, Any],
    ) -> str:
        repair_messages = list(original_messages)
        repair_messages.append({
            "role": "assistant",
            "content": (current_content or "")[:10000],
        })
        repair_messages.append({
            "role": "user",
            "content": (
                "The previous JSON is schema-valid but does not sufficiently cover the recommended canonical DAG pattern. "
                "Return only a corrected JSON object with a top-level 'tasks' array. Preserve useful existing tasks, "
                "but add or reconnect tasks so the missing profiles and dependency_flow are covered when they are relevant. "
                "Use only profiles, tools, skills, and handoff artifacts from the capability catalog. Do not add commentary.\n\n"
                "Pattern quality warnings:\n"
                f"{json.dumps(pattern_quality.get('warnings', []), ensure_ascii=False, indent=2)}"
            ),
        })
        response = await self.llm_provider.chat_with_retry(messages=repair_messages, temperature=0.0)
        if response.finish_reason == "error":
            raise RuntimeError(f"DAG pattern quality repair failed due to LLM error: {response.content}")
        return response.content or ""

    def _compact_pattern_quality_for_trace(self, pattern_quality: dict[str, Any]) -> dict[str, Any]:
        warnings = pattern_quality.get("warnings") if isinstance(pattern_quality, dict) else []
        compact_warnings = []
        if isinstance(warnings, list):
            for warning in warnings[:6]:
                if not isinstance(warning, dict):
                    continue
                compact_warnings.append({
                    "pattern": str(warning.get("pattern") or ""),
                    "gate_mode": str(warning.get("gate_mode") or ""),
                    "coverage": warning.get("coverage"),
                    "min_coverage": warning.get("min_coverage"),
                    "missing_profiles": self._as_list(warning.get("missing_profiles")),
                    "missing_dependency_flow": self._as_list(warning.get("missing_dependency_flow")),
                })
        return {
            "action": str(pattern_quality.get("action") or pattern_quality.get("gate_mode") or "off"),
            "warning_count": int(pattern_quality.get("warning_count") or len(compact_warnings)),
            "warnings": compact_warnings,
        }

    def _pattern_quality_improved(self, before: dict[str, Any], after: dict[str, Any]) -> bool:
        before_rank = self._pattern_quality_rank(before)
        after_rank = self._pattern_quality_rank(after)
        return after_rank < before_rank

    def _pattern_quality_rank(self, pattern_quality: dict[str, Any]) -> tuple[int, int, float]:
        priority = {"off": 0, "warn": 1, "hitl": 2, "block": 3}
        action = str(pattern_quality.get("action") or pattern_quality.get("gate_mode") or "off").strip().lower()
        warnings = pattern_quality.get("warnings") if isinstance(pattern_quality.get("warnings"), list) else []
        warning_count = int(pattern_quality.get("warning_count") or len(warnings))
        best_coverage = 1.0
        coverage_values = []
        for warning in warnings:
            if not isinstance(warning, dict):
                continue
            try:
                coverage_values.append(float(warning.get("coverage")))
            except (TypeError, ValueError):
                continue
        if coverage_values:
            best_coverage = max(coverage_values)
        return (priority.get(action, 1), warning_count, -best_coverage)

    async def _maybe_repair_capability_labels(
        self,
        planning_trace: dict[str, Any],
        messages: List[dict[str, str]],
        content: str,
        tasks_list: List[dict[str, Any]],
    ) -> tuple[str, List[dict[str, Any]]]:
        capability_quality = self._capability_label_quality(tasks_list)
        planning_trace["capability_label_quality"] = capability_quality
        if capability_quality.get("ok"):
            return content, tasks_list

        planning_trace["capability_repair_attempted"] = True
        planning_trace["capability_repair_before"] = self._compact_capability_label_quality(capability_quality)
        try:
            repaired_content = await self._repair_planner_capability_labels(
                messages,
                content,
                capability_quality,
            )
            repaired_tasks = self._planner_tasks_from_content(repaired_content)
            attempt_number = len(planning_trace.get("attempts") or []) + 1
            planning_trace["attempts"].append(
                self._planner_attempt_trace(
                    attempt_number,
                    "capability_repair",
                    repaired_content,
                    tasks_list=repaired_tasks,
                )
            )
            repaired_quality = self._capability_label_quality(repaired_tasks)
            planning_trace["capability_repair_succeeded"] = True
            planning_trace["capability_repair_after"] = self._compact_capability_label_quality(repaired_quality)

            if self._capability_label_quality_improved(capability_quality, repaired_quality):
                planning_trace["capability_repair_accepted"] = True
                planning_trace["capability_label_quality"] = repaired_quality
                return repaired_content, repaired_tasks

            planning_trace["capability_repair_rejected_reason"] = "capability_labels_not_improved"
            return content, tasks_list
        except Exception as repair_error:
            planning_trace["attempts"].append(
                self._planner_attempt_trace(
                    len(planning_trace.get("attempts") or []) + 1,
                    "capability_repair",
                    "",
                    validation_error=str(repair_error),
                )
            )
            planning_trace["capability_repair_error"] = str(repair_error)
            logger.warning(f"Planner capability repair failed; keeping registry-filtered capability labels. Error: {repair_error}")
            return content, tasks_list

    async def _repair_planner_capability_labels(
        self,
        original_messages: List[dict[str, str]],
        current_content: str,
        capability_quality: dict[str, Any],
    ) -> str:
        repair_messages = list(original_messages)
        repair_messages.append({
            "role": "assistant",
            "content": (current_content or "")[:10000],
        })
        repair_messages.append({
            "role": "user",
            "content": (
                "The previous JSON is schema-valid but uses unavailable capability labels. "
                "Return only a corrected JSON object with a top-level 'tasks' array. Preserve task_id, dependencies, "
                "goal, constraints, target_paths, and handoff_contract unless a capability label forces a minimal change. "
                "Fix only agent_profile, recommended_skills/skills, and required_tools where needed. Use only profiles, "
                "skills, and tools from the capability catalog. Remove orchestration-layer tools such as spawn, "
                "agentos_task, message, or subagent; do not replace them with subagent-launching tools.\n\n"
                "Capability label issues:\n"
                f"{json.dumps(capability_quality.get('issues', []), ensure_ascii=False, indent=2)}"
            ),
        })
        response = await self.llm_provider.chat_with_retry(messages=repair_messages, temperature=0.0)
        if response.finish_reason == "error":
            raise RuntimeError(f"DAG capability repair failed due to LLM error: {response.content}")
        return response.content or ""

    def _capability_label_quality(self, tasks_list: List[dict[str, Any]]) -> dict[str, Any]:
        issues = []
        profile_issue_count = 0
        skill_issue_count = 0
        tool_issue_count = 0

        for task in tasks_list:
            task_id = str(task.get("task_id") or "")
            try:
                capabilities = self.capabilities.resolve_task_capabilities(task)
            except Exception as e:
                issues.append({
                    "task_id": task_id,
                    "type": "capability_resolution_error",
                    "error": str(e),
                })
                profile_issue_count += 1
                continue

            binding = capabilities.get("capability_binding") if isinstance(capabilities.get("capability_binding"), dict) else {}
            profile = binding.get("profile") if isinstance(binding.get("profile"), dict) else {}
            filtered = binding.get("filtered") if isinstance(binding.get("filtered"), dict) else {}
            requested_profile = str(profile.get("requested") or task.get("agent_profile") or "").strip()
            profile_source = str(profile.get("source") or "")
            task_issue: dict[str, Any] = {
                "task_id": task_id,
                "resolved_profile": str(capabilities.get("agent_profile") or ""),
            }

            if profile_source != "planner":
                profile_issue_count += 1
                task_issue["profile"] = {
                    "type": "unavailable_profile" if requested_profile else "missing_profile",
                    "requested": requested_profile,
                    "resolved": str(capabilities.get("agent_profile") or ""),
                    "source": profile_source,
                    "reason": str(profile.get("reason") or ""),
                }

            unresolved_skills = self._as_list(capabilities.get("unresolved_skills")) or self._as_list(filtered.get("unresolved_skills"))
            if unresolved_skills:
                skill_issue_count += len(unresolved_skills)
                task_issue["unresolved_skills"] = unresolved_skills

            unresolved_tools = filtered.get("unresolved_tools") if isinstance(filtered.get("unresolved_tools"), list) else []
            compact_tools = []
            for tool in unresolved_tools:
                if isinstance(tool, dict):
                    compact_tools.append({
                        "name": str(tool.get("name") or ""),
                        "reason": str(tool.get("reason") or "unknown_tool"),
                    })
                else:
                    compact_tools.append({"name": str(tool), "reason": "unknown_tool"})
            if compact_tools:
                tool_issue_count += len(compact_tools)
                task_issue["unresolved_tools"] = compact_tools

            if any(key in task_issue for key in ("profile", "unresolved_skills", "unresolved_tools")):
                issues.append(task_issue)

        issue_count = profile_issue_count + skill_issue_count + tool_issue_count
        return {
            "version": 1,
            "ok": issue_count == 0,
            "issue_count": issue_count,
            "tasks_with_issues": len(issues),
            "profile_issue_count": profile_issue_count,
            "skill_issue_count": skill_issue_count,
            "tool_issue_count": tool_issue_count,
            "issues": issues[:20],
        }

    @staticmethod
    def _compact_capability_label_quality(capability_quality: dict[str, Any]) -> dict[str, Any]:
        return {
            "ok": bool(capability_quality.get("ok")),
            "issue_count": int(capability_quality.get("issue_count") or 0),
            "tasks_with_issues": int(capability_quality.get("tasks_with_issues") or 0),
            "profile_issue_count": int(capability_quality.get("profile_issue_count") or 0),
            "skill_issue_count": int(capability_quality.get("skill_issue_count") or 0),
            "tool_issue_count": int(capability_quality.get("tool_issue_count") or 0),
            "issues": capability_quality.get("issues") if isinstance(capability_quality.get("issues"), list) else [],
        }

    @staticmethod
    def _capability_label_quality_improved(before: dict[str, Any], after: dict[str, Any]) -> bool:
        before_rank = (
            int(before.get("issue_count") or 0),
            int(before.get("tasks_with_issues") or 0),
            int(before.get("profile_issue_count") or 0),
            int(before.get("skill_issue_count") or 0),
            int(before.get("tool_issue_count") or 0),
        )
        after_rank = (
            int(after.get("issue_count") or 0),
            int(after.get("tasks_with_issues") or 0),
            int(after.get("profile_issue_count") or 0),
            int(after.get("skill_issue_count") or 0),
            int(after.get("tool_issue_count") or 0),
        )
        return after_rank < before_rank

    def _apply_capability_label_gate(self, dag: TaskDAG, workspace_root: Path, task_artifacts_root: Path) -> None:
        planning_trace = dag.planning_trace if isinstance(dag.planning_trace, dict) else {}
        capability_quality = planning_trace.get("capability_label_quality") if isinstance(planning_trace.get("capability_label_quality"), dict) else {}
        issues = capability_quality.get("issues") if isinstance(capability_quality, dict) else []
        if bool(capability_quality.get("ok", True)) or not isinstance(issues, list) or not issues:
            return

        policy = self.capabilities.capability_label_gate_for()
        action = str(policy.get("mode") or "warn").strip().lower()
        capability_quality["gate_mode"] = action
        capability_quality["action"] = action
        planning_trace["capability_label_quality"] = capability_quality
        dag.planning_trace = planning_trace
        if action == "block":
            self.last_planning_trace = planning_trace
            reason = self._capability_label_gate_reason(issues)
            raise ValueError(f"DAG capability label gate blocked planning: {reason}")
        if action == "hitl":
            self._insert_capability_label_hitl_gate(dag, workspace_root, task_artifacts_root, issues)

    @staticmethod
    def _capability_label_gate_reason(issues: list[dict[str, Any]]) -> str:
        parts = []
        for issue in issues[:3]:
            if not isinstance(issue, dict):
                continue
            task_id = str(issue.get("task_id") or "unknown_task")
            snippets = []
            profile_issue = issue.get("profile") if isinstance(issue.get("profile"), dict) else {}
            if profile_issue:
                requested = str(profile_issue.get("requested") or "missing")
                resolved = str(profile_issue.get("resolved") or "unassigned")
                snippets.append(f"profile {requested}->{resolved}")
            skills = issue.get("unresolved_skills") if isinstance(issue.get("unresolved_skills"), list) else []
            if skills:
                snippets.append(f"skills={', '.join(str(item) for item in skills[:4])}")
            tools = issue.get("unresolved_tools") if isinstance(issue.get("unresolved_tools"), list) else []
            if tools:
                tool_names = [
                    str(item.get("name") or "")
                    for item in tools[:4]
                    if isinstance(item, dict) and item.get("name")
                ]
                if tool_names:
                    snippets.append(f"tools={', '.join(tool_names)}")
            if snippets:
                parts.append(f"{task_id}: {'; '.join(snippets)}")
        return " ".join(parts) if parts else "Planner capability labels require review."

    def _insert_capability_label_hitl_gate(
        self,
        dag: TaskDAG,
        workspace_root: Path,
        task_artifacts_root: Path,
        issues: list[dict[str, Any]],
    ) -> None:
        gate_id = f"{dag.dag_id}:capability_label_gate"
        if gate_id in dag.nodes:
            return

        reason = self._capability_label_gate_reason(issues)
        capability_snapshot_ref = self._capability_snapshot_ref_for_dag(dag)
        compact_issues = issues[:8]
        context_refs = {
            "workspace_root": str(workspace_root),
            "artifacts_out": str(task_artifacts_root / "capability_label_gate"),
            "capability_snapshot_ref": capability_snapshot_ref,
            "scheduler_wait_type": "capability_label_gate",
            "scheduler_wait_reason": reason,
            "capability_label_gate": {
                "action": "hitl",
                "issues": compact_issues,
            },
        }
        context_refs["capability_contract"] = {
            "version": 1,
            "contract_type": "capability_label_gate",
            "task_id": gate_id,
            "agent_profile": "capability_label_gate",
            "runtime": "orchestrator",
            "worker_pool": "orchestrator",
            "isolation": "hitl_gate",
            "handoff_mode": "approval",
            "active_skills": [],
            "required_tools": [],
            "tool_policy": {
                "allowed_tools": [],
                "preferred_tools": [],
                "blocked_orchestration_tools": [],
                "exec_policy": {},
            },
            "handoff_contract": {"artifacts": ["capability_label_decision"]},
            "capability_snapshot_ref": capability_snapshot_ref,
            "binding_sources": {"profile_source": "orchestrator_gate", "skill_sources": [], "tool_sources": []},
            "filtered": {"unresolved_skills": [], "unresolved_tools": []},
            "ready": True,
            "warnings": compact_issues,
        }
        context_refs["context_manifest"] = ContextBroker().collect_context_manifest(context_refs)
        gate_task = WorkerTask(
            task_id=gate_id,
            goal=(
                "Review unresolved capability labels before execution continues.\n\n"
                f"{reason}\n\n"
                "Approve to continue with registry-filtered capability contracts, or reject to abort downstream execution."
            ),
            context_refs=context_refs,
            agent_profile="capability_label_gate",
            skills=[],
            required_tools=[],
            execution_route={"runtime": "orchestrator", "worker_pool": "orchestrator", "isolation": "hitl_gate", "handoff_mode": "approval"},
            capability_contract=context_refs["capability_contract"],
            constraints=["This node is an orchestrator HITL gate and must not be dispatched to a worker."],
            handoff_contract={"artifacts": ["capability_label_decision"]},
            workspace_root=str(workspace_root),
            artifacts_out=str(task_artifacts_root / "capability_label_gate"),
        )
        dag.nodes[gate_id] = DAGNode(
            task=gate_task,
            dependencies=[],
            status=DAGNodeStatus.SUSPENDED,
        )

        for node_id, node in dag.nodes.items():
            if node_id == gate_id:
                continue
            if gate_id not in node.dependencies and not node.dependencies:
                node.dependencies.append(gate_id)

        planning_trace = dag.planning_trace if isinstance(dag.planning_trace, dict) else {}
        capability_quality = planning_trace.get("capability_label_quality") if isinstance(planning_trace.get("capability_label_quality"), dict) else {}
        if isinstance(capability_quality, dict):
            capability_quality["hitl_gate_node_id"] = gate_id
            planning_trace["capability_label_quality"] = capability_quality
            dag.planning_trace = planning_trace

        try:
            self.event_bus.publish_hitl_request(
                task_id=gate_id,
                worker_id="orchestrator",
                reason=reason,
                command="CAPABILITY_LABEL_GATE_REVIEW",
            )
            logger.info(f"Published capability label HITL gate for DAG {dag.dag_id}: {reason}")
        except Exception as e:
            logger.error(f"Failed to publish capability label HITL gate request: {e}")

    def _apply_pattern_quality_gate(self, dag: TaskDAG, workspace_root: Path, task_artifacts_root: Path) -> None:
        planning_trace = dag.planning_trace if isinstance(dag.planning_trace, dict) else {}
        pattern_quality = planning_trace.get("pattern_quality") if isinstance(planning_trace.get("pattern_quality"), dict) else {}
        warnings = pattern_quality.get("warnings") if isinstance(pattern_quality, dict) else []
        if not isinstance(warnings, list) or not warnings:
            return

        action = str(pattern_quality.get("action") or pattern_quality.get("gate_mode") or "warn").strip().lower()
        if action == "block":
            self.last_planning_trace = planning_trace
            reason = self._pattern_quality_gate_reason(warnings)
            raise ValueError(f"DAG pattern quality gate blocked planning: {reason}")
        if action == "hitl":
            self._insert_pattern_quality_hitl_gate(dag, workspace_root, task_artifacts_root, warnings)

    @staticmethod
    def _pattern_quality_gate_reason(warnings: list[dict[str, Any]]) -> str:
        parts = []
        for warning in warnings[:3]:
            if not isinstance(warning, dict):
                continue
            reason = str(warning.get("reason") or "").strip()
            if reason:
                parts.append(reason)
        return " ".join(parts) if parts else "DAG pattern alignment gaps require review."

    def _insert_pattern_quality_hitl_gate(
        self,
        dag: TaskDAG,
        workspace_root: Path,
        task_artifacts_root: Path,
        warnings: list[dict[str, Any]],
    ) -> None:
        gate_id = f"{dag.dag_id}:planning_quality_gate"
        if gate_id in dag.nodes:
            return

        reason = self._pattern_quality_gate_reason(warnings)
        capability_snapshot_ref = self._capability_snapshot_ref_for_dag(dag)
        context_refs = {
            "workspace_root": str(workspace_root),
            "artifacts_out": str(task_artifacts_root / "planning_quality_gate"),
            "capability_snapshot_ref": capability_snapshot_ref,
            "scheduler_wait_type": "planning_quality_gate",
            "scheduler_wait_reason": reason,
            "planning_quality_gate": {
                "action": "hitl",
                "warnings": warnings,
            },
        }
        context_refs["capability_contract"] = {
            "version": 1,
            "contract_type": "planning_quality_gate",
            "task_id": gate_id,
            "agent_profile": "planning_quality_gate",
            "runtime": "orchestrator",
            "worker_pool": "orchestrator",
            "isolation": "hitl_gate",
            "handoff_mode": "approval",
            "active_skills": [],
            "required_tools": [],
            "tool_policy": {
                "allowed_tools": [],
                "preferred_tools": [],
                "blocked_orchestration_tools": [],
                "exec_policy": {},
            },
            "handoff_contract": {"artifacts": ["planning_quality_decision"]},
            "capability_snapshot_ref": capability_snapshot_ref,
            "binding_sources": {"profile_source": "orchestrator_gate", "skill_sources": [], "tool_sources": []},
            "filtered": {"unresolved_skills": [], "unresolved_tools": []},
            "ready": True,
            "warnings": warnings,
        }
        context_refs["context_manifest"] = ContextBroker().collect_context_manifest(context_refs)
        gate_task = WorkerTask(
            task_id=gate_id,
            goal=(
                "Review canonical DAG pattern quality warnings before execution continues.\n\n"
                f"{reason}\n\n"
                "Approve to continue with this DAG, or reject to abort downstream execution."
            ),
            context_refs=context_refs,
            agent_profile="planning_quality_gate",
            skills=[],
            required_tools=[],
            execution_route={"runtime": "orchestrator", "worker_pool": "orchestrator", "isolation": "hitl_gate", "handoff_mode": "approval"},
            capability_contract=context_refs["capability_contract"],
            constraints=["This node is an orchestrator HITL gate and must not be dispatched to a worker."],
            handoff_contract={"artifacts": ["planning_quality_decision"]},
            workspace_root=str(workspace_root),
            artifacts_out=str(task_artifacts_root / "planning_quality_gate"),
        )
        dag.nodes[gate_id] = DAGNode(
            task=gate_task,
            dependencies=[],
            status=DAGNodeStatus.SUSPENDED,
        )

        for node_id, node in dag.nodes.items():
            if node_id == gate_id:
                continue
            if gate_id not in node.dependencies and not node.dependencies:
                node.dependencies.append(gate_id)

        planning_trace = dag.planning_trace if isinstance(dag.planning_trace, dict) else {}
        pattern_quality = planning_trace.get("pattern_quality") if isinstance(planning_trace.get("pattern_quality"), dict) else {}
        if isinstance(pattern_quality, dict):
            pattern_quality["hitl_gate_node_id"] = gate_id
            planning_trace["pattern_quality"] = pattern_quality
            dag.planning_trace = planning_trace

        try:
            self.event_bus.publish_hitl_request(
                task_id=gate_id,
                worker_id="orchestrator",
                reason=reason,
                command="PLANNING_QUALITY_GATE_REVIEW",
            )
            logger.info(f"Published planning quality HITL gate for DAG {dag.dag_id}: {reason}")
        except Exception as e:
            logger.error(f"Failed to publish planning quality HITL gate request: {e}")

    def _capability_snapshot_ref_for_dag(self, dag: TaskDAG) -> dict[str, Any]:
        planning_trace = dag.planning_trace if isinstance(dag.planning_trace, dict) else {}
        snapshot = planning_trace.get("capability_contract_snapshot")
        if isinstance(snapshot, dict) and snapshot:
            return self.capabilities.compact_capability_snapshot_ref(snapshot)
        return {}

    def _build_node_capability_contract(
        self,
        task_id: str,
        capabilities: dict[str, Any],
        context_refs: dict[str, Any],
        contract_type: str = "subagent_task",
    ) -> dict[str, Any]:
        route = capabilities.get("execution_route") if isinstance(capabilities.get("execution_route"), dict) else {}
        tool_policy = capabilities.get("tool_policy") if isinstance(capabilities.get("tool_policy"), dict) else {}
        binding = capabilities.get("capability_binding") if isinstance(capabilities.get("capability_binding"), dict) else {}
        binding_profile = binding.get("profile") if isinstance(binding.get("profile"), dict) else {}
        filtered = binding.get("filtered") if isinstance(binding.get("filtered"), dict) else {}
        unresolved_skills = self._as_list(capabilities.get("unresolved_skills")) or self._as_list(filtered.get("unresolved_skills"))
        unresolved_tools = self._as_list(capabilities.get("unresolved_tools"))
        filtered_tools = filtered.get("unresolved_tools") if isinstance(filtered, dict) else []
        if isinstance(filtered_tools, list):
            for item in filtered_tools:
                if isinstance(item, dict):
                    unresolved_tools.extend(self._as_list(item.get("name")))
                else:
                    unresolved_tools.extend(self._as_list(item))
        unresolved_tools = self._dedupe(unresolved_tools)

        raw_skill_bindings = binding.get("skill_bindings") if isinstance(binding.get("skill_bindings"), list) else []
        raw_tool_bindings = binding.get("tool_bindings") if isinstance(binding.get("tool_bindings"), list) else []
        skill_sources = [
            {
                "name": str(item.get("name") or ""),
                "source": str(item.get("source") or "unknown"),
            }
            for item in raw_skill_bindings
            if isinstance(item, dict) and item.get("name")
        ]
        tool_sources = [
            {
                "name": str(item.get("name") or ""),
                "source": str(item.get("source") or "unknown"),
            }
            for item in raw_tool_bindings
            if isinstance(item, dict) and item.get("name")
        ]
        warnings = []
        if unresolved_skills:
            warnings.append({"type": "unresolved_skills", "items": unresolved_skills})
        if unresolved_tools:
            warnings.append({"type": "unresolved_tools", "items": unresolved_tools})

        agent_profile = str(capabilities.get("agent_profile") or context_refs.get("agent_profile") or "unassigned")
        active_skills = self._as_list(capabilities.get("skills"))
        required_tools = self._as_list(capabilities.get("required_tools"))
        contract_ready = agent_profile != "unassigned" and bool(route)

        return {
            "version": 1,
            "contract_type": contract_type,
            "task_id": task_id,
            "agent_profile": agent_profile,
            "runtime": str(route.get("runtime") or "nanomate"),
            "worker_pool": str(route.get("worker_pool") or "default"),
            "isolation": str(route.get("isolation") or "task_session"),
            "handoff_mode": str(route.get("handoff_mode") or "artifact_contract"),
            "model_policy": capabilities.get("model_policy") if isinstance(capabilities.get("model_policy"), dict) else {},
            "hook_policy": capabilities.get("hook_policy") if isinstance(capabilities.get("hook_policy"), dict) else {},
            "active_skills": active_skills,
            "required_tools": required_tools,
            "tool_policy": {
                "allowed_tools": self._as_list(tool_policy.get("allowed_tools")),
                "preferred_tools": self._as_list(tool_policy.get("preferred_tools")),
                "blocked_orchestration_tools": self._as_list(tool_policy.get("blocked_orchestration_tools")),
                "exec_policy": tool_policy.get("exec_policy") if isinstance(tool_policy.get("exec_policy"), dict) else {},
            },
            "handoff_contract": capabilities.get("handoff_contract") if isinstance(capabilities.get("handoff_contract"), dict) else {},
            "context_budget_policy": capabilities.get("context_budget_policy") if isinstance(capabilities.get("context_budget_policy"), dict) else {},
            "capability_snapshot_ref": context_refs.get("capability_snapshot_ref") if isinstance(context_refs.get("capability_snapshot_ref"), dict) else {},
            "binding_sources": {
                "profile_source": str(binding_profile.get("source") or "unknown"),
                "skill_sources": skill_sources,
                "tool_sources": tool_sources,
            },
            "filtered": {
                "unresolved_skills": unresolved_skills,
                "unresolved_tools": unresolved_tools,
            },
            "ready": contract_ready,
            "warnings": warnings,
        }

    def _planner_attempt_trace(
        self,
        attempt: int,
        source: str,
        content: str,
        tasks_list: List[dict[str, Any]] | None = None,
        validation_error: str | None = None,
    ) -> dict[str, Any]:
        trace = {
            "attempt": attempt,
            "source": source,
            "ok": validation_error is None,
            "content_chars": len(content or ""),
            "content_sha256": hashlib.sha256((content or "").encode("utf-8")).hexdigest()[:16],
        }
        if validation_error:
            trace["validation_errors"] = self._planner_validation_error_list(validation_error)
        if tasks_list is not None:
            profile_counts: dict[str, int] = {}
            dependency_count = 0
            for task in tasks_list:
                profile = str(task.get("agent_profile") or "inferred")
                profile_counts[profile] = profile_counts.get(profile, 0) + 1
                dependency_count += len(self._as_list(task.get("dependencies")))
            trace["task_count"] = len(tasks_list)
            trace["dependency_count"] = dependency_count
            trace["profile_counts"] = profile_counts
        return trace

    def _planner_validation_error_list(self, validation_error: str) -> List[str]:
        if not validation_error:
            return []
        parts = [part.strip() for part in validation_error.split(";") if part.strip()]
        return parts[:12] or [validation_error[:500]]

    def _planner_tasks_from_content(self, content: str) -> List[dict[str, Any]]:
        try:
            parsed = self._parse_json_response(content)
        except Exception as e:
            raise ValueError(f"invalid JSON: {e}") from e
        return self._normalize_and_validate_planner_payload(parsed)

    async def _repair_planner_response(
        self,
        original_messages: List[dict[str, str]],
        invalid_content: str,
        validation_error: str,
    ) -> str:
        repair_messages = list(original_messages)
        repair_messages.append({
            "role": "assistant",
            "content": (invalid_content or "")[:8000],
        })
        repair_messages.append({
            "role": "user",
            "content": (
                "The previous response could not be converted into a valid capability-orchestrated TaskDAG. "
                "Return only a corrected JSON object with a top-level 'tasks' array. "
                "Keep the same user goal and capability catalog constraints.\n\n"
                f"Validation errors:\n{validation_error}"
            ),
        })
        response = await self.llm_provider.chat_with_retry(messages=repair_messages, temperature=0.0)
        if response.finish_reason == "error":
            raise RuntimeError(f"DAG planning repair failed due to LLM error: {response.content}")
        return response.content or ""

    def _normalize_and_validate_planner_payload(self, payload: Any) -> List[dict[str, Any]]:
        errors = []
        if not isinstance(payload, dict):
            raise ValueError("planner output must be a JSON object")

        raw_tasks = payload.get("tasks")
        if not isinstance(raw_tasks, list) or not raw_tasks:
            raise ValueError("planner output must include a non-empty 'tasks' array")

        normalized_tasks: List[dict[str, Any]] = []
        seen_task_ids = set()
        known_task_ids = set()

        for index, raw_task in enumerate(raw_tasks):
            label = f"tasks[{index}]"
            if not isinstance(raw_task, dict):
                errors.append(f"{label} must be an object")
                continue

            task_id = str(raw_task.get("task_id") or "").strip()
            goal = str(raw_task.get("goal") or "").strip()
            if not task_id:
                errors.append(f"{label}.task_id is required")
            elif ":" in task_id:
                errors.append(f"{label}.task_id must not contain ':'")
            elif task_id in seen_task_ids:
                errors.append(f"duplicate task_id '{task_id}'")
            else:
                seen_task_ids.add(task_id)
                known_task_ids.add(task_id)

            if not goal:
                errors.append(f"{label}.goal is required")

            for field in ("recommended_skills", "skills", "required_tools", "constraints", "target_paths", "dependencies"):
                value = raw_task.get(field)
                if value is not None and not isinstance(value, (str, list)):
                    errors.append(f"{label}.{field} must be a string or list")

            handoff_contract = raw_task.get("handoff_contract")
            if handoff_contract is not None and not isinstance(handoff_contract, (str, list, dict)):
                errors.append(f"{label}.handoff_contract must be a string, list, or object")

            normalized = dict(raw_task)
            normalized["task_id"] = task_id
            normalized["goal"] = goal
            normalized["recommended_skills"] = self._as_list(raw_task.get("recommended_skills"))
            normalized["required_tools"] = self._as_list(raw_task.get("required_tools"))
            normalized["constraints"] = self._as_list(raw_task.get("constraints"))
            normalized["target_paths"] = self._as_list(raw_task.get("target_paths"))
            normalized["dependencies"] = self._as_list(raw_task.get("dependencies"))
            normalized_tasks.append(normalized)

        for task in normalized_tasks:
            task_id = task.get("task_id") or "<missing task_id>"
            for dep in task.get("dependencies", []):
                if dep == task_id:
                    errors.append(f"task '{task_id}' cannot depend on itself")
                elif dep not in known_task_ids:
                    errors.append(f"task '{task_id}' depends on unknown task '{dep}'")

        cycle = self._find_planner_dependency_cycle(normalized_tasks)
        if cycle:
            errors.append(f"planner dependencies contain a cycle: {' -> '.join(cycle)}")

        if errors:
            raise ValueError("; ".join(errors[:12]))
        return normalized_tasks

    def _find_planner_dependency_cycle(self, tasks: List[dict[str, Any]]) -> List[str]:
        graph = {
            str(task.get("task_id")): self._as_list(task.get("dependencies"))
            for task in tasks
            if task.get("task_id")
        }
        visiting = set()
        visited = set()
        stack: List[str] = []

        def visit(node: str) -> Optional[List[str]]:
            if node in visiting:
                if node in stack:
                    return stack[stack.index(node):] + [node]
                return [node, node]
            if node in visited:
                return None
            visiting.add(node)
            stack.append(node)
            for dep in graph.get(node, []):
                if dep in graph:
                    cycle = visit(dep)
                    if cycle:
                        return cycle
            stack.pop()
            visiting.remove(node)
            visited.add(node)
            return None

        for node in graph:
            cycle = visit(node)
            if cycle:
                return cycle
        return []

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

    @staticmethod
    def _as_list(value: Any) -> List[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [value] if value else []
        if isinstance(value, list):
            return [str(item) for item in value if item]
        return [str(value)]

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

    def _refresh_capability_audit(self, dag: TaskDAG):
        """
        Rebuilds the DAG-level capability orchestration summary from node state.

        The audit intentionally derives from resolved node payloads instead of
        planner text so API/UI consumers see the execution facts after
        CapabilityRegistry validation, scheduler waits, and handoff repair nodes.
        """
        profiles: dict[str, int] = {}
        worker_pools: dict[str, int] = {}
        skills: dict[str, int] = {}
        required_tools: dict[str, int] = {}
        statuses: dict[str, int] = {}
        context_budget_warnings: list[dict[str, Any]] = []
        context_budget_gate_actions: dict[str, int] = {}
        context_budget_gate_nodes: list[dict[str, Any]] = []
        scheduler_waits: list[dict[str, Any]] = []
        rejected_capability_nodes: list[dict[str, Any]] = []
        rejected_skills: dict[str, int] = {}
        rejected_tools: dict[str, int] = {}
        tool_policy_node_count = 0
        preferred_tools: dict[str, int] = {}
        tool_policy_runtime_node_count = 0
        tool_policy_disallowed_tool_count = 0
        tool_policy_exec_policy_warning_count = 0
        tool_policy_exec_priority_warning_count = 0
        tool_policy_warning_nodes: list[dict[str, Any]] = []
        tool_availability_node_count = 0
        tool_availability_missing_tool_count = 0
        tool_availability_warning_nodes: list[dict[str, Any]] = []
        profile_binding_sources: dict[str, int] = {}
        skill_binding_sources: dict[str, int] = {}
        tool_binding_sources: dict[str, int] = {}
        model_policy_node_count = 0
        model_policy_sources: dict[str, int] = {}
        model_policy_provider_overrides: dict[str, int] = {}
        model_policy_model_overrides: dict[str, int] = {}
        model_policy_reasoning_efforts: dict[str, int] = {}
        model_policy_override_nodes: list[dict[str, Any]] = []
        hook_policy_node_count = 0
        hook_policy_modes: dict[str, int] = {}
        hook_policy_sources: dict[str, int] = {}
        hook_policy_required_hooks: dict[str, int] = {}
        hook_policy_optional_hooks: dict[str, int] = {}
        hook_policy_gate_actions: dict[str, int] = {}
        hook_policy_gate_nodes: list[dict[str, Any]] = []
        hook_policy_gate_decision_count = 0
        runtime_hook_policy_node_count = 0
        runtime_hook_policy_missing_count = 0
        runtime_hook_policy_unsupported_count = 0
        runtime_hook_policy_warning_nodes: list[dict[str, Any]] = []
        capability_binding_nodes: list[dict[str, Any]] = []
        capability_contract_types: dict[str, int] = {}
        capability_contract_ready_count = 0
        capability_contract_warning_count = 0
        capability_contract_nodes: list[dict[str, Any]] = []
        handoff_summary_count = 0
        handoff_checked_count = 0
        handoff_unchecked_count = 0
        handoff_blocker_count = 0
        handoff_repaired_blocker_count = 0
        handoff_override_count = 0
        planning_quality_warnings: list[dict[str, Any]] = []
        runtime_telemetry_node_count = 0
        runtime_context_modes: dict[str, int] = {}
        runtime_prompt_tokens = 0
        runtime_completion_tokens = 0
        runtime_total_tokens = 0
        runtime_tool_hint_count = 0
        runtime_tool_names: dict[str, int] = {}
        runtime_model_providers: dict[str, int] = {}
        runtime_models: dict[str, int] = {}
        runtime_model_policy_node_count = 0
        runtime_model_policy_mismatch_count = 0
        runtime_model_policy_mismatch_nodes: list[dict[str, Any]] = []
        runtime_budget_warning_count = 0
        runtime_generated_artifact_count = 0
        runtime_handoff_missing_count = 0

        def increment(counter: dict[str, int], key: Any):
            text = str(key or "").strip()
            if text:
                counter[text] = counter.get(text, 0) + 1

        def add_count(counter: dict[str, int], key: Any, amount: Any):
            text = str(key or "").strip()
            if not text:
                return
            try:
                parsed = int(amount or 0)
            except (TypeError, ValueError):
                parsed = 0
            if parsed > 0:
                counter[text] = counter.get(text, 0) + parsed

        def safe_int(value: Any) -> int:
            try:
                return int(value or 0)
            except (TypeError, ValueError):
                return 0

        for node_id, node in dag.nodes.items():
            status = node.status.value if hasattr(node.status, "value") else str(node.status)
            increment(statuses, status)

            task = node.task
            refs = task.context_refs if isinstance(task.context_refs, dict) else {}
            profile = str(task.agent_profile or refs.get("agent_profile") or "unassigned")
            increment(profiles, profile)

            route = task.execution_route if isinstance(task.execution_route, dict) and task.execution_route else refs.get("execution_route")
            if not isinstance(route, dict):
                route = {}
            worker_pool = str(route.get("worker_pool") or "default")
            increment(worker_pools, worker_pool)

            node_skills = task.skills or self._as_list(refs.get("active_skills"))
            for skill in node_skills:
                increment(skills, skill)

            node_tools = task.required_tools or self._as_list(refs.get("required_tools"))
            for tool in node_tools:
                increment(required_tools, tool)

            tool_policy = refs.get("tool_policy")
            if isinstance(tool_policy, dict) and tool_policy:
                tool_policy_node_count += 1
                for tool in self._as_list(tool_policy.get("preferred_tools")):
                    increment(preferred_tools, tool)

            capability_binding = refs.get("capability_binding")
            if isinstance(capability_binding, dict) and capability_binding:
                compact_binding = self._compact_capability_binding_trace(node_id, capability_binding)
                capability_binding_nodes.append(compact_binding)
                increment(profile_binding_sources, compact_binding.get("profile_source"))
                for source, count in compact_binding.get("skill_sources", {}).items():
                    add_count(skill_binding_sources, source, count)
                for source, count in compact_binding.get("tool_sources", {}).items():
                    add_count(tool_binding_sources, source, count)

            capability_contract = task.capability_contract if isinstance(task.capability_contract, dict) and task.capability_contract else refs.get("capability_contract")
            if isinstance(capability_contract, dict) and capability_contract:
                increment(capability_contract_types, capability_contract.get("contract_type") or "subagent_task")
                if capability_contract.get("ready") is not False:
                    capability_contract_ready_count += 1
                warnings = capability_contract.get("warnings") if isinstance(capability_contract.get("warnings"), list) else []
                capability_contract_warning_count += len(warnings)
                if warnings:
                    capability_contract_nodes.append({
                        "node_id": node_id,
                        "agent_profile": str(capability_contract.get("agent_profile") or profile),
                        "worker_pool": str(capability_contract.get("worker_pool") or worker_pool),
                        "warning_count": len(warnings),
                        "warnings": warnings[:5],
                    })

            model_policy = refs.get("model_policy")
            if not isinstance(model_policy, dict) or not model_policy:
                model_policy = capability_contract.get("model_policy") if isinstance(capability_contract, dict) else {}
            if isinstance(model_policy, dict) and model_policy:
                model_policy_node_count += 1
                increment(model_policy_sources, model_policy.get("source") or "worker_default")
                provider_override = str(model_policy.get("provider") or "").strip()
                model_override = str(model_policy.get("model") or "").strip()
                reasoning_effort = str(model_policy.get("reasoning_effort") or "").strip()
                if provider_override:
                    increment(model_policy_provider_overrides, provider_override)
                if model_override:
                    increment(model_policy_model_overrides, model_override)
                if reasoning_effort:
                    increment(model_policy_reasoning_efforts, reasoning_effort)
                if provider_override or model_override or reasoning_effort:
                    model_policy_override_nodes.append({
                        "node_id": node_id,
                        "agent_profile": profile,
                        "worker_pool": worker_pool,
                        "provider": provider_override,
                        "model": model_override,
                        "reasoning_effort": reasoning_effort,
                        "source": str(model_policy.get("source") or "profile.model_policy"),
                    })

            hook_policy = refs.get("hook_policy")
            if not isinstance(hook_policy, dict) or not hook_policy:
                hook_policy = capability_contract.get("hook_policy") if isinstance(capability_contract, dict) else {}
            if isinstance(hook_policy, dict) and hook_policy:
                hook_policy_node_count += 1
                increment(hook_policy_modes, hook_policy.get("mode") or "audit")
                increment(hook_policy_sources, hook_policy.get("source") or "registry_default")
                for hook_name in self._as_list(hook_policy.get("required_hooks")):
                    increment(hook_policy_required_hooks, hook_name)
                for hook_name in self._as_list(hook_policy.get("optional_hooks")):
                    increment(hook_policy_optional_hooks, hook_name)

            hook_policy_gate = refs.get("hook_policy_gate")
            if isinstance(hook_policy_gate, dict) and hook_policy_gate:
                action = str(hook_policy_gate.get("action") or "warn")
                increment(hook_policy_gate_actions, action)
                hook_policy_gate_nodes.append({
                    "node_id": node_id,
                    "agent_profile": profile,
                    "worker_pool": worker_pool,
                    "action": action,
                    "warning_count": safe_int(hook_policy_gate.get("warning_count")),
                    "reason": str(hook_policy_gate.get("reason") or ""),
                    "missing_required_hooks": self._as_list(hook_policy_gate.get("missing_required_hooks"))[:12],
                    "unsupported_required_hooks": self._as_list(hook_policy_gate.get("unsupported_required_hooks"))[:12],
                    "warnings": hook_policy_gate.get("warnings") if isinstance(hook_policy_gate.get("warnings"), list) else [],
                })
            if isinstance(refs.get("hook_policy_gate_decision"), dict):
                hook_policy_gate_decision_count += 1

            unresolved_skills = self._as_list(refs.get("unresolved_skills"))
            unresolved_tools = self._as_list(refs.get("unresolved_tools"))
            if unresolved_skills or unresolved_tools:
                for skill in unresolved_skills:
                    increment(rejected_skills, skill)
                tool_entries = []
                for tool in unresolved_tools:
                    increment(rejected_tools, tool)
                    tool_entries.append({
                        "name": tool,
                        "reason": "blocked_tool" if tool in self.capabilities.BLOCKED_TOOLS else "unknown_tool",
                    })
                rejected_capability_nodes.append({
                    "node_id": node_id,
                    "agent_profile": profile,
                    "worker_pool": worker_pool,
                    "unresolved_skills": unresolved_skills,
                    "unresolved_tools": tool_entries,
                })

            manifest = refs.get("context_manifest")
            if isinstance(manifest, dict):
                context_budget = manifest.get("context_budget")
            else:
                context_budget = None
            warnings = context_budget.get("warnings") if isinstance(context_budget, dict) else []
            if isinstance(warnings, list) and warnings:
                compact_warnings = []
                for warning in warnings:
                    if isinstance(warning, dict):
                        compact_warnings.append({
                            "field": str(warning.get("field") or ""),
                            "value": warning.get("value"),
                            "limit": warning.get("limit"),
                        })
                    else:
                        compact_warnings.append({"field": str(warning)})
                context_budget_warnings.append({
                    "node_id": node_id,
                    "agent_profile": profile,
                    "worker_pool": worker_pool,
                    "warnings": compact_warnings,
                })

            context_budget_gate = refs.get("context_budget_gate")
            if isinstance(context_budget_gate, dict) and context_budget_gate:
                action = str(context_budget_gate.get("action") or "warn")
                increment(context_budget_gate_actions, action)
                context_budget_gate_nodes.append({
                    "node_id": node_id,
                    "agent_profile": profile,
                    "worker_pool": worker_pool,
                    "action": action,
                    "warning_count": safe_int(context_budget_gate.get("warning_count")),
                    "reason": str(context_budget_gate.get("reason") or ""),
                    "warnings": context_budget_gate.get("warnings") if isinstance(context_budget_gate.get("warnings"), list) else [],
                })

            summaries = refs.get("dependency_handoff_summaries")
            if isinstance(summaries, list):
                handoff_summary_count += len(summaries)

            validation = refs.get("dependency_handoff_validation")
            if isinstance(validation, dict):
                handoff_checked_count += safe_int(validation.get("checked_count"))
                handoff_unchecked_count += safe_int(validation.get("unchecked_count"))
                blockers = validation.get("blockers")
                if isinstance(blockers, list):
                    handoff_blocker_count += len(blockers)
                repaired_blockers = validation.get("repaired_blockers")
                if isinstance(repaired_blockers, list):
                    handoff_repaired_blocker_count += len(repaired_blockers)

            if isinstance(refs.get("dependency_handoff_override"), dict):
                handoff_override_count += 1

            telemetry = node.result.execution_telemetry if node.result and isinstance(node.result.execution_telemetry, dict) else {}
            if telemetry:
                runtime_telemetry_node_count += 1
                telemetry_context = telemetry.get("context") if isinstance(telemetry.get("context"), dict) else {}
                telemetry_usage = telemetry.get("usage") if isinstance(telemetry.get("usage"), dict) else {}
                telemetry_artifacts = telemetry.get("artifacts") if isinstance(telemetry.get("artifacts"), dict) else {}
                telemetry_handoff = telemetry.get("handoff") if isinstance(telemetry.get("handoff"), dict) else {}
                telemetry_tool_availability = telemetry.get("tool_availability") if isinstance(telemetry.get("tool_availability"), dict) else {}
                telemetry_model_policy = telemetry.get("model_policy") if isinstance(telemetry.get("model_policy"), dict) else {}
                telemetry_hooks = telemetry.get("hooks") if isinstance(telemetry.get("hooks"), dict) else {}

                increment(runtime_context_modes, telemetry_context.get("skill_context_mode") or "unknown")
                runtime_budget_warning_count += safe_int(telemetry_context.get("budget_warning_count"))
                prompt_tokens = safe_int(telemetry_usage.get("prompt_tokens"))
                completion_tokens = safe_int(telemetry_usage.get("completion_tokens"))
                total_tokens = safe_int(telemetry_usage.get("total_tokens")) or prompt_tokens + completion_tokens
                runtime_prompt_tokens += prompt_tokens
                runtime_completion_tokens += completion_tokens
                runtime_total_tokens += total_tokens
                runtime_tool_hint_count += safe_int(telemetry.get("tool_hint_count"))
                runtime_generated_artifact_count += safe_int(telemetry_artifacts.get("generated_count"))
                runtime_handoff_missing_count += safe_int(telemetry_handoff.get("missing_count"))
                effective_model_policy = telemetry_model_policy.get("effective") if isinstance(telemetry_model_policy.get("effective"), dict) else {}
                requested_model_policy = telemetry_model_policy.get("requested") if isinstance(telemetry_model_policy.get("requested"), dict) else {}
                if telemetry_model_policy:
                    runtime_model_policy_node_count += 1
                if effective_model_policy:
                    increment(runtime_model_providers, effective_model_policy.get("provider"))
                    increment(runtime_models, effective_model_policy.get("model"))
                if requested_model_policy:
                    mismatches = []
                    for field_name in ("provider", "model", "reasoning_effort"):
                        requested_value = str(requested_model_policy.get(field_name) or "").strip()
                        effective_value = str(effective_model_policy.get(field_name) or "").strip()
                        if requested_value and requested_value != effective_value:
                            mismatches.append({
                                "field": field_name,
                                "requested": requested_value,
                                "effective": effective_value,
                            })
                    if mismatches:
                        runtime_model_policy_mismatch_count += len(mismatches)
                        runtime_model_policy_mismatch_nodes.append({
                            "node_id": node_id,
                            "agent_profile": profile,
                            "worker_pool": worker_pool,
                            "source": str(requested_model_policy.get("source") or "unknown"),
                            "mismatches": mismatches,
                        })
                if telemetry_hooks:
                    runtime_hook_policy_node_count += 1
                    missing_hooks = self._as_list(telemetry_hooks.get("missing_required_hooks"))
                    unsupported_hooks = self._as_list(telemetry_hooks.get("unsupported_required_hooks"))
                    if missing_hooks or unsupported_hooks or telemetry_hooks.get("ok") is False:
                        runtime_hook_policy_missing_count += len(missing_hooks)
                        runtime_hook_policy_unsupported_count += len(unsupported_hooks)
                        runtime_hook_policy_warning_nodes.append({
                            "node_id": node_id,
                            "agent_profile": profile,
                            "worker_pool": worker_pool,
                            "mode": str(telemetry_hooks.get("mode") or "audit"),
                            "missing_required_hooks": missing_hooks[:12],
                            "unsupported_required_hooks": unsupported_hooks[:12],
                            "completed_hooks": self._as_list(telemetry_hooks.get("completed_hooks"))[:16],
                        })
                tool_names = telemetry.get("tool_names")
                telemetry_tool_names: list[str] = []
                if isinstance(tool_names, list):
                    for tool_name in tool_names:
                        tool_name_text = str(tool_name or "").strip()
                        if not tool_name_text:
                            continue
                        telemetry_tool_names.append(tool_name_text)
                        increment(runtime_tool_names, tool_name_text)

                if telemetry_tool_names:
                    tool_policy_runtime_node_count += 1
                    allowed_tools = self._as_list(tool_policy.get("allowed_tools")) if isinstance(tool_policy, dict) else []
                    if not allowed_tools:
                        allowed_tools = self._as_list(node_tools)
                    preferred_for_node = self._as_list(tool_policy.get("preferred_tools")) if isinstance(tool_policy, dict) else []
                    raw_exec_policy = tool_policy.get("exec_policy") if isinstance(tool_policy, dict) else {}
                    exec_policy = raw_exec_policy if isinstance(raw_exec_policy, dict) else {}
                    allowed_set = set(allowed_tools)
                    disallowed_runtime_tools = [
                        tool_name
                        for tool_name in telemetry_tool_names
                        if allowed_set and tool_name not in allowed_set
                    ]
                    node_policy_warnings: list[dict[str, Any]] = []

                    if disallowed_runtime_tools:
                        tool_policy_disallowed_tool_count += len(disallowed_runtime_tools)
                        node_policy_warnings.append({
                            "type": "runtime_tool_outside_allowed_tools",
                            "tools": disallowed_runtime_tools[:8],
                        })

                    exec_used = "exec" in telemetry_tool_names
                    exec_allowed = bool(exec_policy.get("allowed")) if exec_policy else ("exec" in allowed_set)
                    if exec_used and not exec_allowed:
                        tool_policy_exec_policy_warning_count += 1
                        node_policy_warnings.append({
                            "type": "exec_used_when_policy_disallows_exec",
                            "tools": ["exec"],
                        })

                    if exec_used and preferred_for_node:
                        first_exec_index = telemetry_tool_names.index("exec")
                        dedicated_preferred = [
                            tool_name
                            for tool_name in preferred_for_node
                            if tool_name != "exec" and tool_name in allowed_set
                        ]
                        used_dedicated_before_exec = any(
                            tool_name in telemetry_tool_names[:first_exec_index]
                            for tool_name in dedicated_preferred
                        )
                        if dedicated_preferred and not used_dedicated_before_exec:
                            tool_policy_exec_priority_warning_count += 1
                            node_policy_warnings.append({
                                "type": "exec_used_before_dedicated_preferred_tools",
                                "preferred_tools": dedicated_preferred[:8],
                            })

                    if node_policy_warnings:
                        tool_policy_warning_nodes.append({
                            "node_id": node_id,
                            "agent_profile": profile,
                            "worker_pool": worker_pool,
                            "runtime_tools": telemetry_tool_names[:12],
                            "allowed_tools": allowed_tools[:12],
                            "warnings": node_policy_warnings,
                        })

                if telemetry_tool_availability:
                    tool_availability_node_count += 1
                    missing_tools = self._as_list(telemetry_tool_availability.get("missing_required_tools"))
                    if missing_tools or telemetry_tool_availability.get("ok") is False:
                        tool_availability_missing_tool_count += len(missing_tools)
                        tool_availability_warning_nodes.append({
                            "node_id": node_id,
                            "agent_profile": profile,
                            "worker_pool": worker_pool,
                            "missing_required_tools": missing_tools[:12],
                            "available_required_tools": self._as_list(telemetry_tool_availability.get("available_required_tools"))[:12],
                            "registered_tool_count": safe_int(telemetry_tool_availability.get("registered_tool_count")),
                        })

            wait_reason = refs.get("scheduler_wait_reason")
            if wait_reason:
                scheduler_waits.append({
                    "node_id": node_id,
                    "type": str(refs.get("scheduler_wait_type") or "unknown"),
                    "worker_pool": str(refs.get("scheduler_required_worker_pool") or worker_pool),
                    "reason": str(wait_reason),
                })

        planning_trace = dag.planning_trace if isinstance(dag.planning_trace, dict) else {}
        pattern_quality = planning_trace.get("pattern_quality") if isinstance(planning_trace.get("pattern_quality"), dict) else {}
        raw_pattern_warnings = pattern_quality.get("warnings") if isinstance(pattern_quality, dict) else []
        if isinstance(raw_pattern_warnings, list):
            for warning in raw_pattern_warnings:
                if not isinstance(warning, dict):
                    continue
                planning_quality_warnings.append({
                    "type": str(warning.get("type") or "dag_pattern_alignment_gap"),
                    "severity": str(warning.get("severity") or "warning"),
                    "pattern": str(warning.get("pattern") or ""),
                    "missing_profiles": self._as_list(warning.get("missing_profiles")),
                    "missing_dependency_flow": self._as_list(warning.get("missing_dependency_flow")),
                    "coverage": warning.get("coverage"),
                    "reason": str(warning.get("reason") or ""),
                })

        capability_snapshot = planning_trace.get("capability_contract_snapshot")
        capability_snapshot_audit = self.capabilities.compare_capability_snapshot(
            capability_snapshot if isinstance(capability_snapshot, dict) else None
        )
        capability_label_quality = planning_trace.get("capability_label_quality") if isinstance(planning_trace.get("capability_label_quality"), dict) else {}
        raw_capability_label_issues = capability_label_quality.get("issues") if isinstance(capability_label_quality.get("issues"), list) else []

        dag.capability_audit = {
            "version": 1,
            "node_count": len(dag.nodes),
            "edge_count": sum(len(node.dependencies) for node in dag.nodes.values()),
            "statuses": dict(sorted(statuses.items())),
            "profiles": dict(sorted(profiles.items())),
            "worker_pools": dict(sorted(worker_pools.items())),
            "skills": dict(sorted(skills.items())),
            "required_tools": dict(sorted(required_tools.items())),
            "tool_policy": {
                "node_count": tool_policy_node_count,
                "preferred_tools": dict(sorted(preferred_tools.items())),
                "runtime_compliance": {
                    "node_count": tool_policy_runtime_node_count,
                    "warning_node_count": len(tool_policy_warning_nodes),
                    "disallowed_tool_count": tool_policy_disallowed_tool_count,
                    "exec_policy_warning_count": tool_policy_exec_policy_warning_count,
                    "exec_priority_warning_count": tool_policy_exec_priority_warning_count,
                    "nodes": tool_policy_warning_nodes,
                },
                "runtime_availability": {
                    "node_count": tool_availability_node_count,
                    "warning_node_count": len(tool_availability_warning_nodes),
                    "missing_tool_count": tool_availability_missing_tool_count,
                    "nodes": tool_availability_warning_nodes,
                },
            },
            "model_policy": {
                "node_count": model_policy_node_count,
                "sources": dict(sorted(model_policy_sources.items())),
                "provider_overrides": dict(sorted(model_policy_provider_overrides.items())),
                "model_overrides": dict(sorted(model_policy_model_overrides.items())),
                "reasoning_efforts": dict(sorted(model_policy_reasoning_efforts.items())),
                "override_node_count": len(model_policy_override_nodes),
                "override_nodes": model_policy_override_nodes,
                "runtime_consistency": {
                    "node_count": runtime_model_policy_node_count,
                    "mismatch_node_count": len(runtime_model_policy_mismatch_nodes),
                    "mismatch_count": runtime_model_policy_mismatch_count,
                    "nodes": runtime_model_policy_mismatch_nodes,
                },
            },
            "hook_policy": {
                "node_count": hook_policy_node_count,
                "modes": dict(sorted(hook_policy_modes.items())),
                "sources": dict(sorted(hook_policy_sources.items())),
                "required_hooks": dict(sorted(hook_policy_required_hooks.items())),
                "optional_hooks": dict(sorted(hook_policy_optional_hooks.items())),
                "gate_actions": dict(sorted(hook_policy_gate_actions.items())),
                "gate_node_count": len(hook_policy_gate_nodes),
                "gate_decision_count": hook_policy_gate_decision_count,
                "gate_nodes": hook_policy_gate_nodes,
                "runtime": {
                    "node_count": runtime_hook_policy_node_count,
                    "warning_node_count": len(runtime_hook_policy_warning_nodes),
                    "missing_required_hook_count": runtime_hook_policy_missing_count,
                    "unsupported_required_hook_count": runtime_hook_policy_unsupported_count,
                    "nodes": runtime_hook_policy_warning_nodes,
                },
            },
            "capability_bindings": {
                "node_count": len(capability_binding_nodes),
                "profile_sources": dict(sorted(profile_binding_sources.items())),
                "skill_sources": dict(sorted(skill_binding_sources.items())),
                "tool_sources": dict(sorted(tool_binding_sources.items())),
                "nodes": capability_binding_nodes,
            },
            "capability_contracts": {
                "node_count": sum(capability_contract_types.values()),
                "ready_count": capability_contract_ready_count,
                "warning_count": capability_contract_warning_count,
                "contract_types": dict(sorted(capability_contract_types.items())),
                "nodes_with_warnings": capability_contract_nodes,
            },
            "rejected_capabilities": {
                "skill_count": sum(rejected_skills.values()),
                "tool_count": sum(rejected_tools.values()),
                "skills": dict(sorted(rejected_skills.items())),
                "tools": dict(sorted(rejected_tools.items())),
                "nodes": rejected_capability_nodes,
            },
            "context_budget": {
                "warning_count": sum(len(item["warnings"]) for item in context_budget_warnings),
                "gate_mode": str(self.capabilities.context_budget_gate_for().get("mode") or "warn"),
                "gate_actions": dict(sorted(context_budget_gate_actions.items())),
                "gate_node_count": len(context_budget_gate_nodes),
                "gate_nodes": context_budget_gate_nodes,
                "nodes_with_warnings": context_budget_warnings,
            },
            "handoffs": {
                "summary_count": handoff_summary_count,
                "checked_count": handoff_checked_count,
                "unchecked_count": handoff_unchecked_count,
                "blocker_count": handoff_blocker_count,
                "repaired_blocker_count": handoff_repaired_blocker_count,
                "override_count": handoff_override_count,
            },
            "runtime_telemetry": {
                "node_count": runtime_telemetry_node_count,
                "context_modes": dict(sorted(runtime_context_modes.items())),
                "budget_warning_count": runtime_budget_warning_count,
                "usage": {
                    "prompt_tokens": runtime_prompt_tokens,
                    "completion_tokens": runtime_completion_tokens,
                    "total_tokens": runtime_total_tokens,
                },
                "tool_hint_count": runtime_tool_hint_count,
                "tool_names": dict(sorted(runtime_tool_names.items())),
                "model_providers": dict(sorted(runtime_model_providers.items())),
                "models": dict(sorted(runtime_models.items())),
                "generated_artifact_count": runtime_generated_artifact_count,
                "handoff_missing_count": runtime_handoff_missing_count,
            },
            "planning_quality": {
                "pattern_warning_count": len(planning_quality_warnings),
                "gate_mode": str(pattern_quality.get("gate_mode") or "warn") if isinstance(pattern_quality, dict) else "warn",
                "warnings": planning_quality_warnings,
            },
            "capability_label_quality": {
                "ok": bool(capability_label_quality.get("ok", True)),
                "issue_count": safe_int(capability_label_quality.get("issue_count")),
                "tasks_with_issues": safe_int(capability_label_quality.get("tasks_with_issues")),
                "gate_mode": str(capability_label_quality.get("gate_mode") or self.capabilities.capability_label_gate_for().get("mode") or "warn"),
                "action": str(capability_label_quality.get("action") or capability_label_quality.get("gate_mode") or self.capabilities.capability_label_gate_for().get("mode") or "warn"),
                "issues": raw_capability_label_issues[:8],
            },
            "capability_snapshot": capability_snapshot_audit,
            "scheduler_waits": scheduler_waits,
        }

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
            self._refresh_capability_audit(dag)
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
            self._refresh_capability_audit(dag)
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
            self._attach_dependency_context(dag, node_id)
            handoff_wait_reason = self._dependency_handoff_wait_reason(node.task.context_refs)
            if handoff_wait_reason:
                if self._maybe_insert_handoff_repair_task(dag, node_id, handoff_wait_reason):
                    continue

                refs = dict(node.task.context_refs or {})
                refs["scheduler_wait_type"] = "dependency_handoff_contract"
                refs["scheduler_wait_reason"] = handoff_wait_reason
                refs.pop("scheduler_required_worker_pool", None)
                node.task.context_refs = refs
                logger.warning(f"Task {node_id} is waiting for upstream handoff contract completion: {handoff_wait_reason}")
                await self._suspend_task_for_hitl(
                    dag,
                    node_id,
                    handoff_wait_reason,
                    command="HANDOFF_CONTRACT_REVIEW",
                )
                continue

            self._refresh_node_context_manifest(node)
            context_budget_gate = self._context_budget_gate_for_node(node)
            if context_budget_gate:
                refs = dict(node.task.context_refs or {})
                refs["scheduler_wait_type"] = "context_budget_gate"
                refs["scheduler_wait_reason"] = context_budget_gate["reason"]
                refs["context_budget_gate"] = context_budget_gate
                refs.pop("scheduler_required_worker_pool", None)
                node.task.context_refs = refs
                action = str(context_budget_gate.get("action") or "warn")
                logger.warning(f"Task {node_id} hit context budget gate action={action}: {context_budget_gate['reason']}")
                if action == "block":
                    node.status = DAGNodeStatus.FAILED
                    self._propagate_cancellation(dag, node_id)
                    continue
                if action == "hitl":
                    await self._suspend_task_for_hitl(
                        dag,
                        node_id,
                        context_budget_gate["reason"],
                        command="CONTEXT_BUDGET_GATE_REVIEW",
                    )
                    continue

            route = node.task.execution_route or node.task.context_refs.get("execution_route") or {}
            worker_pool = route.get("worker_pool", "default") if isinstance(route, dict) else "default"
            if not self._worker_pool_available(worker_pool):
                refs = dict(node.task.context_refs or {})
                refs["scheduler_wait_type"] = "worker_pool"
                refs["scheduler_required_worker_pool"] = worker_pool
                refs["scheduler_wait_reason"] = (
                    f"Waiting for an online worker_pool='{worker_pool}' or compatibility worker_pool='*'."
                )
                node.task.context_refs = refs
                logger.warning(f"Task {node_id} is waiting for worker_pool={worker_pool}; no matching worker heartbeat is online.")
                continue

            node.status = DAGNodeStatus.RUNNING
            refs = dict(node.task.context_refs or {})
            refs.pop("scheduler_wait_reason", None)
            refs.pop("scheduler_wait_type", None)
            refs.pop("scheduler_required_worker_pool", None)
            refs.pop("context_budget_gate", None)
            node.task.context_refs = refs
            logger.info(f"Scheduling task {node_id} to execution queue for worker_pool={worker_pool}.")
            try:
                self.event_bus.publish_task(self.tasks_stream, node.task)
            except Exception as e:
                logger.error(f"Failed to publish task {node_id}: {e}")
                node.status = DAGNodeStatus.PENDING # Revert so we try again
        self._refresh_capability_audit(dag)

    def _refresh_node_context_manifest(self, node: DAGNode) -> None:
        refs = dict(node.task.context_refs or {})
        refs["workspace_root"] = node.task.workspace_root
        refs["artifacts_out"] = node.task.artifacts_out
        refs["context_manifest"] = ContextBroker().collect_context_manifest(refs)
        node.task.context_refs = refs

    def _context_budget_gate_for_node(self, node: DAGNode) -> Optional[dict[str, Any]]:
        policy = self.capabilities.context_budget_gate_for()
        action = str(policy.get("mode") or "warn").strip().lower()
        if action in ("off", "warn"):
            return None

        refs = node.task.context_refs if isinstance(node.task.context_refs, dict) else {}
        if isinstance(refs.get("context_budget_gate_decision"), dict):
            return None

        manifest = refs.get("context_manifest") if isinstance(refs.get("context_manifest"), dict) else {}
        context_budget = manifest.get("context_budget") if isinstance(manifest.get("context_budget"), dict) else {}
        warnings = context_budget.get("warnings") if isinstance(context_budget, dict) else []
        if not isinstance(warnings, list) or not warnings:
            return None

        compact_warnings = []
        for warning in warnings[:8]:
            if not isinstance(warning, dict):
                compact_warnings.append({"field": str(warning)})
                continue
            compact_warnings.append({
                "field": str(warning.get("field") or ""),
                "limit_field": str(warning.get("limit_field") or ""),
                "actual": warning.get("actual"),
                "limit": warning.get("limit"),
            })

        reason = self._context_budget_gate_reason(node.task.task_id, compact_warnings)
        return {
            "version": 1,
            "action": action,
            "policy": policy,
            "warning_count": len(warnings),
            "warnings": compact_warnings,
            "reason": reason,
        }

    @staticmethod
    def _context_budget_gate_reason(task_id: str, warnings: list[dict[str, Any]]) -> str:
        parts = []
        for warning in warnings[:3]:
            field = str(warning.get("field") or "context")
            actual = warning.get("actual")
            limit = warning.get("limit")
            parts.append(f"{field}={actual}/{limit}")
        suffix = f"; +{len(warnings) - len(parts)} more" if len(warnings) > len(parts) else ""
        detail = "; ".join(parts) if parts else "context budget warnings"
        return f"Context budget gate for {task_id}: {detail}{suffix}."

    def _hook_policy_gate_for_result(self, node: DAGNode, result: WorkerResult) -> Optional[dict[str, Any]]:
        telemetry = result.execution_telemetry if isinstance(result.execution_telemetry, dict) else {}
        hooks = telemetry.get("hooks") if isinstance(telemetry.get("hooks"), dict) else {}
        if not hooks:
            return None

        refs = node.task.context_refs if isinstance(node.task.context_refs, dict) else {}
        policy = refs.get("hook_policy")
        if not isinstance(policy, dict) or not policy:
            contract = node.task.capability_contract if isinstance(node.task.capability_contract, dict) else refs.get("capability_contract")
            policy = contract.get("hook_policy") if isinstance(contract, dict) and isinstance(contract.get("hook_policy"), dict) else {}
        mode = str(policy.get("mode") or hooks.get("mode") or "audit").strip().lower()
        if mode in ("off", "audit", "warn"):
            return None

        missing_hooks = self._as_list(hooks.get("missing_required_hooks"))
        unsupported_hooks = self._as_list(hooks.get("unsupported_required_hooks"))
        if not missing_hooks and not unsupported_hooks and hooks.get("ok") is not False:
            return None

        compact_warnings = []
        if missing_hooks:
            compact_warnings.append({"field": "missing_required_hooks", "hooks": missing_hooks[:12]})
        if unsupported_hooks:
            compact_warnings.append({"field": "unsupported_required_hooks", "hooks": unsupported_hooks[:12]})
        reason = self._hook_policy_gate_reason(node.task.task_id, missing_hooks, unsupported_hooks)
        return {
            "version": 1,
            "action": "hitl" if mode == "hitl" else "block",
            "policy": policy,
            "hook_telemetry": hooks,
            "missing_required_hooks": missing_hooks,
            "unsupported_required_hooks": unsupported_hooks,
            "warning_count": len(missing_hooks) + len(unsupported_hooks),
            "warnings": compact_warnings,
            "reason": reason,
        }

    @staticmethod
    def _hook_policy_gate_reason(task_id: str, missing_hooks: List[str], unsupported_hooks: List[str]) -> str:
        parts = []
        if missing_hooks:
            parts.append(f"missing={', '.join(missing_hooks[:6])}")
        if unsupported_hooks:
            parts.append(f"unsupported={', '.join(unsupported_hooks[:6])}")
        detail = "; ".join(parts) if parts else "hook policy mismatch"
        return f"Hook policy gate for {task_id}: {detail}."

    def _worker_pool_available(self, worker_pool: str) -> bool:
        """
        Returns True when a compatible worker lane is online.

        Empty heartbeat data is treated as legacy/unknown worker state so older
        single-worker deployments and tests keep dispatching normally.
        """
        try:
            heartbeats = self.event_bus.get_heartbeats()
        except Exception as e:
            logger.warning(f"Could not read worker heartbeats; dispatching optimistically: {e}")
            return True

        if not heartbeats:
            return True

        available_pools = {
            str(item.get("worker_pool") or "*")
            for item in heartbeats
            if item.get("status") in ("IDLE", "RUNNING")
        }
        return "*" in available_pools or worker_pool in available_pools

    def _attach_dependency_context(self, dag: TaskDAG, node_id: str):
        """
        Adds completed dependency artifact paths to the task payload before dispatch.
        Dependencies already gate execution; this makes their outputs discoverable too.
        """
        node = dag.nodes[node_id]
        refs = dict(node.task.context_refs or {})
        dependency_artifacts = []
        dependency_handoffs = []
        dependency_handoff_summaries = []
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
                handoff = self._read_handoff_manifest_artifact(path)
                if handoff:
                    handoff["source_artifact_id"] = artifact.id
                    handoff["source_task_id"] = dep_id
                    dependency_handoffs.append(handoff)
                    dependency_handoff_summaries.append(self._summarize_handoff_for_context(handoff))
                elif path not in seen_files:
                    files.append(path)
                    seen_files.add(path)

            if dep_entries:
                logger.info(f"Attached {len(dep_entries)} dependency artifacts from {dep_id} to {node_id}.")

        refs["dependency_artifacts"] = dependency_artifacts
        refs["dependency_handoffs"] = dependency_handoffs
        refs["dependency_handoff_summaries"] = dependency_handoff_summaries
        if dependency_handoffs:
            repair_coverage = self._collect_handoff_repair_coverage(dag, node_id)
            refs["dependency_handoff_validation"] = self._summarize_dependency_handoff_validation(
                dependency_handoffs,
                repair_coverage,
            )
        else:
            refs.pop("dependency_handoff_validation", None)
        if files:
            refs["files"] = files
        refs["workspace_root"] = node.task.workspace_root
        refs["artifacts_out"] = node.task.artifacts_out
        node.task.context_refs = refs
        self._refresh_capability_audit(dag)

    def _summarize_handoff_for_context(self, handoff: dict[str, Any]) -> dict[str, Any]:
        existing_summary = handoff.get("handoff_summary")
        if isinstance(existing_summary, dict):
            try:
                generated_artifact_count = int(existing_summary.get("generated_artifact_count") or 0)
            except (TypeError, ValueError):
                generated_artifact_count = 0
            summary = {
                "task_id": str(existing_summary.get("task_id") or handoff.get("task_id") or ""),
                "source_task_id": str(handoff.get("source_task_id") or handoff.get("task_id") or ""),
                "source_artifact_id": str(handoff.get("source_artifact_id") or ""),
                "agent_profile": str(existing_summary.get("agent_profile") or handoff.get("agent_profile") or "unknown_profile"),
                "status": str(existing_summary.get("status") or handoff.get("status") or "UNKNOWN"),
                "handoff_ok": existing_summary.get("handoff_ok"),
                "expected_artifacts": self._as_list(existing_summary.get("expected_artifacts")),
                "satisfied_artifacts": self._as_list(existing_summary.get("satisfied_artifacts")),
                "missing_artifacts": self._as_list(existing_summary.get("missing_artifacts")),
                "generated_artifact_count": generated_artifact_count,
                "response_excerpt": str(existing_summary.get("response_excerpt") or ""),
            }
            artifact_evidence = existing_summary.get("artifact_evidence")
            if isinstance(artifact_evidence, dict):
                summary["artifact_evidence"] = self._compact_artifact_evidence(artifact_evidence)
            if len(summary["response_excerpt"]) > 360:
                summary["response_excerpt"] = summary["response_excerpt"][:360].rstrip() + "..."
            return summary

        validation = handoff.get("handoff_validation")
        if not isinstance(validation, dict):
            validation = {}
        generated_artifacts = handoff.get("generated_artifacts")
        if not isinstance(generated_artifacts, list):
            generated_artifacts = []
        excerpt = str(handoff.get("response_excerpt") or "").strip()
        excerpt = " ".join(excerpt.split())
        if len(excerpt) > 360:
            excerpt = excerpt[:360].rstrip() + "..."
        artifact_evidence = self._compact_artifact_evidence(self._artifact_evidence_from_validation(validation))
        return {
            "task_id": str(handoff.get("task_id") or ""),
            "source_task_id": str(handoff.get("source_task_id") or handoff.get("task_id") or ""),
            "source_artifact_id": str(handoff.get("source_artifact_id") or ""),
            "agent_profile": str(handoff.get("agent_profile") or "unknown_profile"),
            "status": str(handoff.get("status") or "UNKNOWN"),
            "handoff_ok": validation.get("ok"),
            "expected_artifacts": self._as_list(validation.get("expected_artifacts")),
            "satisfied_artifacts": list(artifact_evidence.keys()),
            "missing_artifacts": self._as_list(validation.get("missing_artifacts")),
            "artifact_evidence": artifact_evidence,
            "generated_artifact_count": len(generated_artifacts),
            "response_excerpt": excerpt,
        }

    def _artifact_evidence_from_validation(self, validation: dict[str, Any]) -> dict[str, Any]:
        checks = validation.get("checks")
        if not isinstance(checks, list):
            return {}
        evidence: dict[str, Any] = {}
        for check in checks:
            if not isinstance(check, dict) or not check.get("satisfied"):
                continue
            name = str(check.get("name") or "").strip()
            items = check.get("evidence")
            if name and isinstance(items, list):
                evidence[name] = items
        return evidence

    def _compact_artifact_evidence(self, artifact_evidence: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
        compact: dict[str, list[dict[str, str]]] = {}
        for artifact_name, evidence_items in artifact_evidence.items():
            name = str(artifact_name or "").strip()
            if not name or not isinstance(evidence_items, list):
                continue
            compact_items: list[dict[str, str]] = []
            for item in evidence_items[:4]:
                if not isinstance(item, dict):
                    continue
                evidence_type = str(item.get("type") or "").strip()
                path = str(item.get("path") or "").strip()
                if evidence_type:
                    compact_items.append({"type": evidence_type, "path": path})
            if compact_items:
                compact[name] = compact_items
        return compact

    def _collect_handoff_repair_coverage(self, dag: TaskDAG, node_id: str) -> List[dict[str, Any]]:
        coverage = []
        node = dag.nodes[node_id]
        for dep_id in node.dependencies:
            dep_node = dag.nodes.get(dep_id)
            if not dep_node or dep_node.status != DAGNodeStatus.SUCCESS:
                continue
            repair_validation = self._handoff_validation_for_node(dep_node)
            if not repair_validation:
                continue
            repair_for = (dep_node.task.context_refs or {}).get("handoff_repair_for")
            if not isinstance(repair_for, dict):
                continue
            if repair_for.get("target_task_id") != node_id:
                continue
            for blocker in repair_for.get("blockers") or []:
                if not isinstance(blocker, dict):
                    continue
                missing_artifacts = self._as_list(blocker.get("missing_artifacts"))
                if not self._handoff_validation_covers_artifacts(repair_validation, missing_artifacts):
                    continue
                coverage.append({
                    "repair_task_id": dep_id,
                    "source_task_id": blocker.get("source_task_id"),
                    "missing_artifacts": missing_artifacts,
                })
        return coverage

    def _handoff_validation_for_node(self, node: DAGNode) -> Optional[dict[str, Any]]:
        if not node.result:
            return None
        for artifact in node.result.artifacts:
            handoff = self._read_handoff_manifest_artifact(artifact.path)
            if not handoff:
                continue
            validation = handoff.get("handoff_validation")
            if isinstance(validation, dict):
                return validation
        return None

    def _handoff_validation_covers_artifacts(
        self,
        validation: dict[str, Any],
        artifact_names: List[str],
    ) -> bool:
        required = set(artifact_names)
        if not required or validation.get("ok") is not True:
            return False

        reported_missing = set(self._as_list(validation.get("missing_artifacts")))
        if required & reported_missing:
            return False

        checks = validation.get("checks")
        if isinstance(checks, list) and checks:
            satisfied = {
                str(check.get("name"))
                for check in checks
                if isinstance(check, dict) and check.get("satisfied") and check.get("name")
            }
            return required.issubset(satisfied)

        expected = set(self._as_list(validation.get("expected_artifacts")))
        return required.issubset(expected)

    def _summarize_dependency_handoff_validation(
        self,
        dependency_handoffs: List[dict],
        repair_coverage: List[dict[str, Any]] | None = None,
    ) -> Dict[str, Any]:
        checked = 0
        unchecked = []
        blockers = []
        repaired_blockers = []
        repair_coverage = repair_coverage or []
        for handoff in dependency_handoffs:
            source_task_id = str(handoff.get("source_task_id") or handoff.get("task_id") or "")
            source_artifact_id = str(handoff.get("source_artifact_id") or "")
            profile = str(handoff.get("agent_profile") or "unknown_profile")
            validation = handoff.get("handoff_validation")

            if not isinstance(validation, dict):
                unchecked.append({
                    "source_task_id": source_task_id,
                    "source_artifact_id": source_artifact_id,
                    "agent_profile": profile,
                    "reason": "missing_handoff_validation",
                })
                continue

            checked += 1
            if validation.get("ok") is False:
                missing_artifacts = self._as_list(validation.get("missing_artifacts"))
                repair_task_id = self._matching_handoff_repair_task(source_task_id, missing_artifacts, repair_coverage)
                if repair_task_id:
                    repaired_blockers.append({
                        "source_task_id": source_task_id,
                        "source_artifact_id": source_artifact_id,
                        "agent_profile": profile,
                        "missing_artifacts": missing_artifacts,
                        "repair_task_id": repair_task_id,
                    })
                    continue
                blockers.append({
                    "source_task_id": source_task_id,
                    "source_artifact_id": source_artifact_id,
                    "agent_profile": profile,
                    "missing_artifacts": missing_artifacts,
                    "expected_artifacts": self._as_list(validation.get("expected_artifacts")),
                    "evidence_requirements": self._evidence_requirements_for_artifacts(validation, missing_artifacts),
                })

        return {
            "ok": len(blockers) == 0,
            "checked_count": checked,
            "unchecked_count": len(unchecked),
            "blockers": blockers,
            "repaired_blockers": repaired_blockers,
            "unchecked_handoffs": unchecked,
        }

    def _matching_handoff_repair_task(
        self,
        source_task_id: str,
        missing_artifacts: List[str],
        repair_coverage: List[dict[str, Any]],
    ) -> Optional[str]:
        missing_set = set(missing_artifacts)
        for item in repair_coverage:
            if item.get("source_task_id") != source_task_id:
                continue
            covered = set(self._as_list(item.get("missing_artifacts")))
            if missing_set.issubset(covered):
                return str(item.get("repair_task_id") or "")
        return None

    def _dependency_handoff_wait_reason(self, context_refs: Dict[str, Any]) -> Optional[str]:
        if context_refs.get("skip_dependency_handoff_gate"):
            return None
        if context_refs.get("dependency_handoff_override"):
            return None

        summary = context_refs.get("dependency_handoff_validation") if isinstance(context_refs, dict) else None
        if not isinstance(summary, dict):
            return None

        blockers = summary.get("blockers")
        if not isinstance(blockers, list) or not blockers:
            return None

        parts = []
        for blocker in blockers[:3]:
            if not isinstance(blocker, dict):
                continue
            source = blocker.get("source_task_id") or "upstream task"
            missing = self._as_list(blocker.get("missing_artifacts"))
            missing_text = ", ".join(missing) if missing else "unspecified artifacts"
            parts.append(f"{source} missing {missing_text}")

        if not parts:
            return None

        extra = len(blockers) - len(parts)
        suffix = f"; +{extra} more" if extra > 0 else ""
        return f"Waiting for upstream handoff contract completion: {'; '.join(parts)}{suffix}."

    def _maybe_insert_handoff_repair_task(self, dag: TaskDAG, node_id: str, wait_reason: str) -> bool:
        node = dag.nodes[node_id]
        refs = dict(node.task.context_refs or {})
        summary = refs.get("dependency_handoff_validation")
        if not isinstance(summary, dict):
            return False

        blockers = [item for item in summary.get("blockers") or [] if isinstance(item, dict)]
        if not blockers:
            return False

        existing_repairs = self._as_list(refs.get("handoff_repair_task_ids"))
        if existing_repairs:
            return False

        repair_id = self._next_handoff_repair_task_id(dag, node_id)
        repair_node = self._build_handoff_repair_node(dag, node_id, repair_id, blockers, wait_reason)
        if not repair_node:
            return False

        dag.nodes[repair_id] = repair_node
        node.dependencies.append(repair_id)
        refs["handoff_repair_task_ids"] = [repair_id]
        refs["scheduler_wait_type"] = "dependency_handoff_repair"
        refs["scheduler_wait_reason"] = f"Inserted handoff repair task {repair_id} before dispatch."
        node.task.context_refs = refs
        logger.info(f"Inserted handoff repair task {repair_id} before dispatching {node_id}.")
        self._refresh_capability_audit(dag)
        return True

    def _next_handoff_repair_task_id(self, dag: TaskDAG, node_id: str) -> str:
        index = 1
        while f"{node_id}:handoff-repair-{index}" in dag.nodes:
            index += 1
        return f"{node_id}:handoff-repair-{index}"

    def _build_handoff_repair_node(
        self,
        dag: TaskDAG,
        target_node_id: str,
        repair_id: str,
        blockers: List[dict[str, Any]],
        wait_reason: str,
    ) -> Optional[DAGNode]:
        target_node = dag.nodes[target_node_id]
        source_dependencies = []
        missing_artifacts = []
        evidence_requirements: dict[str, List[str]] = {}
        for blocker in blockers:
            source_task_id = str(blocker.get("source_task_id") or "")
            if source_task_id and source_task_id in dag.nodes and source_task_id not in source_dependencies:
                source_dependencies.append(source_task_id)
            blocker_missing = self._as_list(blocker.get("missing_artifacts"))
            missing_artifacts.extend(blocker_missing)
            blocker_evidence = blocker.get("evidence_requirements")
            if isinstance(blocker_evidence, dict):
                for artifact_name in blocker_missing:
                    required_types = self._as_list(blocker_evidence.get(artifact_name))
                    if required_types:
                        evidence_requirements[artifact_name] = self._dedupe(
                            evidence_requirements.get(artifact_name, []) + required_types
                        )

        missing_artifacts = self._dedupe(missing_artifacts)
        if not source_dependencies or not missing_artifacts:
            return None

        repair_handoff_contract: dict[str, Any] = {"artifacts": missing_artifacts}
        repair_evidence = {
            artifact_name: evidence_requirements[artifact_name]
            for artifact_name in missing_artifacts
            if artifact_name in evidence_requirements
        }
        if repair_evidence:
            repair_handoff_contract["evidence"] = repair_evidence

        target_artifacts_dir = Path(target_node.task.artifacts_out)
        artifacts_out = str(target_artifacts_dir.parent / repair_id.split(":")[-1])
        repair_task_dict = {
            "task_id": repair_id,
            "agent_profile": "handoff_completer",
            "goal": self._build_handoff_repair_goal(target_node_id, blockers, wait_reason),
            "recommended_skills": ["code", "playwright", "webapp-testing", "markdown-converter"],
            "required_tools": ["read_file", "write_file", "edit_file", "glob_files", "grep_search", "exec", "run_playwright_test", "verify_web_project"],
            "handoff_contract": repair_handoff_contract,
            "target_paths": self._as_list((target_node.task.context_refs or {}).get("target_paths")),
            "constraints": [
                "Complete only the missing handoff artifacts required by downstream tasks.",
                "Write durable deliverables to the task artifact output directory.",
                "Do not modify unrelated project files.",
            ],
        }
        capabilities = self.capabilities.resolve_task_capabilities(repair_task_dict)
        context_refs = {
            "workspace_root": target_node.task.workspace_root,
            "artifacts_out": artifacts_out,
            "agent_profile": capabilities["agent_profile"],
            "active_skills": capabilities["skills"],
            "active_skill_context_chars": capabilities["active_skill_context_chars"],
            "required_tools": capabilities["required_tools"],
            "execution_route": capabilities["execution_route"],
            "model_policy": capabilities["model_policy"],
            "hook_policy": capabilities["hook_policy"],
            "tool_policy": capabilities["tool_policy"],
            "context_budget_policy": capabilities["context_budget_policy"],
            "handoff_contract": capabilities["handoff_contract"],
            "profile_briefing": capabilities["profile_briefing"],
            "profile_context_files": capabilities["profile_context_files"],
            "capability_binding": capabilities["capability_binding"],
            "capability_snapshot_ref": (target_node.task.context_refs or {}).get("capability_snapshot_ref") or self._capability_snapshot_ref_for_dag(dag),
            "target_paths": repair_task_dict["target_paths"],
            "unresolved_skills": capabilities["unresolved_skills"],
            "unresolved_tools": capabilities["unresolved_tools"],
            "skip_dependency_handoff_gate": True,
            "handoff_repair_for": {
                "target_task_id": target_node_id,
                "blockers": blockers,
                "wait_reason": wait_reason,
            },
        }
        context_refs["capability_contract"] = self._build_node_capability_contract(
            repair_id,
            capabilities,
            context_refs,
            contract_type="handoff_repair_task",
        )
        context_refs["context_manifest"] = ContextBroker().collect_context_manifest(context_refs)

        repair_task = WorkerTask(
            task_id=repair_id,
            goal=repair_task_dict["goal"],
            context_refs=context_refs,
            agent_profile=capabilities["agent_profile"],
            skills=capabilities["skills"],
            required_tools=capabilities["required_tools"],
            execution_route=capabilities["execution_route"],
            capability_contract=context_refs["capability_contract"],
            constraints=repair_task_dict["constraints"],
            handoff_contract=capabilities["handoff_contract"],
            workspace_root=target_node.task.workspace_root,
            artifacts_out=artifacts_out,
        )
        return DAGNode(task=repair_task, dependencies=source_dependencies, status=DAGNodeStatus.PENDING)

    def _evidence_requirements_for_artifacts(
        self,
        validation: dict[str, Any],
        artifact_names: List[str],
    ) -> dict[str, List[str]]:
        required = set(artifact_names)
        requirements: dict[str, List[str]] = {}

        raw_requirements = validation.get("evidence_requirements")
        if isinstance(raw_requirements, dict):
            for artifact_name in required:
                evidence_types = self._as_list(raw_requirements.get(artifact_name))
                if evidence_types:
                    requirements[artifact_name] = self._dedupe(evidence_types)

        checks = validation.get("checks")
        if isinstance(checks, list):
            for check in checks:
                if not isinstance(check, dict):
                    continue
                name = str(check.get("name") or "")
                if name not in required or name in requirements:
                    continue
                evidence_types = self._as_list(check.get("required_evidence_types"))
                if evidence_types:
                    requirements[name] = self._dedupe(evidence_types)

        return requirements

    def _build_handoff_repair_goal(
        self,
        target_node_id: str,
        blockers: List[dict[str, Any]],
        wait_reason: str,
    ) -> str:
        lines = [
            f"Complete missing handoff artifacts before downstream task {target_node_id} can run.",
            f"Original scheduler reason: {wait_reason}",
            "",
            "Missing handoff artifacts:",
        ]
        for blocker in blockers:
            source = blocker.get("source_task_id") or "upstream task"
            missing = ", ".join(self._as_list(blocker.get("missing_artifacts"))) or "unspecified artifacts"
            expected = ", ".join(self._as_list(blocker.get("expected_artifacts"))) or "unspecified expected artifacts"
            lines.append(f"- Source {source}: missing {missing}; expected {expected}.")
        lines.extend([
            "",
            "Use the upstream dependency artifacts and handoff manifests already attached in context.",
            "Produce explicit files or notes whose filenames/content make the missing artifact names easy to validate.",
            "Return concise handoff notes explaining what was completed and where each artifact is located.",
        ])
        return "\n".join(lines)

    @staticmethod
    def _dedupe(values: List[str]) -> List[str]:
        seen = set()
        result = []
        for value in values:
            if value and value not in seen:
                seen.add(value)
                result.append(value)
        return result

    def _read_handoff_manifest_artifact(self, artifact_path: str) -> dict[str, Any] | None:
        path = Path(artifact_path)
        if path.name != "handoff_manifest.json":
            return None
        try:
            if not path.is_file() or path.stat().st_size > 1_000_000:
                return None
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        return data

    async def _poll_results(self, dag: TaskDAG):
        """
        Polls results from Redis stream and updates DAG nodes.
        """
        updated = False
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
                        updated = True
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
                            hook_gate = self._hook_policy_gate_for_result(node, result)
                            if hook_gate:
                                refs = dict(node.task.context_refs or {})
                                refs["scheduler_wait_type"] = "hook_policy_gate"
                                refs["scheduler_wait_reason"] = hook_gate["reason"]
                                refs["hook_policy_gate"] = hook_gate
                                refs.pop("scheduler_required_worker_pool", None)
                                node.task.context_refs = refs
                                action = str(hook_gate.get("action") or "warn")
                                logger.warning(f"Task {node_id} hit hook policy gate action={action}: {hook_gate['reason']}")
                                if action == "block":
                                    node.status = DAGNodeStatus.FAILED
                                    result.error = hook_gate["reason"]
                                    self._propagate_cancellation(dag, node_id)
                                elif action == "hitl":
                                    await self._suspend_task_for_hitl(
                                        dag,
                                        node_id,
                                        hook_gate["reason"],
                                        command="HOOK_POLICY_GATE_REVIEW",
                                    )
                            if node.status == DAGNodeStatus.SUCCESS:
                                logger.info(f"Task {node_id} completed successfully in {result.duration_ms:.1f}ms.")
                        elif result.status == TaskStatus.CANCELLED:
                            node.status = DAGNodeStatus.CANCELLED
                            node.result = result
                            logger.warning(f"Task {node_id} was cancelled.")
                        else:  # FAILED
                            logger.warning(f"Task {node_id} failed. Error: {result.error}")
                            await self._handle_task_failure(dag, node_id, result)
                        
                        # ACK the result message in the stream to clean up
                        self.event_bus.ack_message(self.results_stream, self.orchestrator_group, msg_id)
                        self.event_bus.delete_message(self.results_stream, msg_id)
        except Exception as e:
            logger.error(f"Error polling task results: {e}")
        if updated:
            self._refresh_capability_audit(dag)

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
                    capabilities = self.capabilities.resolve_task_capabilities(compensate_task_dict)
                    target_paths = self._as_list(compensate_task_dict.get("target_paths"))
                    comp_id = f"{node_id}:compensate-{node.retry_count}"
                    context_refs = {
                        "workspace_root": node.task.workspace_root,
                        "artifacts_out": str(Path(node.task.artifacts_out).parent / f"compensate-{node.retry_count}"),
                        "agent_profile": capabilities["agent_profile"],
                        "active_skills": capabilities["skills"],
                        "active_skill_context_chars": capabilities["active_skill_context_chars"],
                        "required_tools": capabilities["required_tools"],
                        "execution_route": capabilities["execution_route"],
                        "model_policy": capabilities["model_policy"],
                        "hook_policy": capabilities["hook_policy"],
                        "tool_policy": capabilities["tool_policy"],
                        "context_budget_policy": capabilities["context_budget_policy"],
                        "handoff_contract": capabilities["handoff_contract"],
                        "profile_briefing": capabilities["profile_briefing"],
                        "profile_context_files": capabilities["profile_context_files"],
                        "capability_binding": capabilities["capability_binding"],
                        "capability_snapshot_ref": (node.task.context_refs or {}).get("capability_snapshot_ref") or self._capability_snapshot_ref_for_dag(dag),
                        "target_paths": target_paths,
                        "unresolved_skills": capabilities["unresolved_skills"],
                        "unresolved_tools": capabilities["unresolved_tools"],
                    }
                    context_refs["capability_contract"] = self._build_node_capability_contract(
                        comp_id,
                        capabilities,
                        context_refs,
                        contract_type="compensation_task",
                    )
                    context_refs["context_manifest"] = ContextBroker().collect_context_manifest(context_refs)

                    comp_task = WorkerTask(
                        task_id=comp_id,
                        goal=compensate_task_dict.get("goal", "Run repair operations"),
                        context_refs=context_refs,
                        agent_profile=capabilities["agent_profile"],
                        skills=capabilities["skills"],
                        required_tools=capabilities["required_tools"],
                        execution_route=capabilities["execution_route"],
                        capability_contract=context_refs["capability_contract"],
                        constraints=compensate_task_dict.get("constraints", []),
                        handoff_contract=capabilities["handoff_contract"],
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
                logger.warning(f"OTAR planned abort/invalid action for task {node_id}. Suspending task for human intervention.")
                await self._suspend_task_for_hitl(dag, node_id, f"OTAR planned abort. Reason: {result.error}")
        else:
            logger.error(f"Task {node_id} exceeded maximum retries. Suspending task for human intervention.")
            await self._suspend_task_for_hitl(dag, node_id, f"Exceeded maximum retries ({self.max_retries}). Error: {result.error}")

    async def _suspend_task_for_hitl(
        self,
        dag: TaskDAG,
        node_id: str,
        reason: str,
        command: str = "OTAR_RETRY_WITH_FEEDBACK",
    ):
        node = dag.nodes[node_id]
        node.status = DAGNodeStatus.SUSPENDED
        self._refresh_capability_audit(dag)
        
        # Publish request to SQLite cancellations/message queue
        try:
            self.event_bus.publish_hitl_request(
                task_id=node_id,
                worker_id="orchestrator",
                reason=reason,
                command=command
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
        updated = False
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
                    updated = True
                    
                    logger.info(f"Orchestrator received HITL response for suspended task {node_id}: decision='{decision}'")
                    node = dag.nodes[node_id]
                    refs = dict(node.task.context_refs or {})
                    
                    if decision in ("reject", "abort"):
                        node.status = DAGNodeStatus.FAILED
                        logger.error(f"User rejected/aborted recovery for task {node_id}.")
                        self._propagate_cancellation(dag, node_id)
                    elif refs.get("scheduler_wait_type") == "planning_quality_gate":
                        refs["planning_quality_gate_decision"] = {
                            "approved_at": time.time(),
                            "decision": decision or "approve",
                            "warnings": refs.get("planning_quality_gate", {}).get("warnings", []),
                        }
                        refs.pop("scheduler_wait_reason", None)
                        refs.pop("scheduler_wait_type", None)
                        node.task.context_refs = refs
                        node.status = DAGNodeStatus.SUCCESS
                        logger.info(f"User approved planning quality gate for {node_id}.")
                    elif refs.get("scheduler_wait_type") == "capability_label_gate":
                        refs["capability_label_gate_decision"] = {
                            "approved_at": time.time(),
                            "decision": decision or "approve",
                            "issues": refs.get("capability_label_gate", {}).get("issues", []),
                        }
                        refs.pop("scheduler_wait_reason", None)
                        refs.pop("scheduler_wait_type", None)
                        node.task.context_refs = refs
                        node.status = DAGNodeStatus.SUCCESS
                        logger.info(f"User approved capability label gate for {node_id}.")
                    elif refs.get("scheduler_wait_type") == "context_budget_gate":
                        refs["context_budget_gate_decision"] = {
                            "approved_at": time.time(),
                            "decision": decision or "approve",
                            "warnings": refs.get("context_budget_gate", {}).get("warnings", []),
                            "reason": refs.get("scheduler_wait_reason", ""),
                        }
                        refs.pop("scheduler_wait_reason", None)
                        refs.pop("scheduler_wait_type", None)
                        refs.pop("scheduler_required_worker_pool", None)
                        refs.pop("context_budget_gate", None)
                        node.task.context_refs = refs

                        original_goal = node.task.goal
                        feedback = decision if decision not in ("approve", "retry") else "Continue despite context budget warnings; prefer progressive loading and targeted file reads."
                        node.task.goal = f"{original_goal}\n\n[HUMAN CONTEXT BUDGET OVERRIDE]:\n{feedback}"
                        node.status = DAGNodeStatus.PENDING
                        logger.info(f"User approved context budget gate for task {node_id}. Rescheduling.")
                    elif refs.get("scheduler_wait_type") == "hook_policy_gate":
                        refs["hook_policy_gate_decision"] = {
                            "approved_at": time.time(),
                            "decision": decision or "approve",
                            "reason": refs.get("scheduler_wait_reason", ""),
                            "gate": refs.get("hook_policy_gate", {}),
                        }
                        refs.pop("scheduler_wait_reason", None)
                        refs.pop("scheduler_wait_type", None)
                        refs.pop("scheduler_required_worker_pool", None)
                        refs.pop("hook_policy_gate", None)
                        node.task.context_refs = refs
                        node.status = DAGNodeStatus.SUCCESS
                        logger.info(f"User approved hook policy gate for task {node_id}.")
                    elif refs.get("scheduler_wait_type") == "dependency_handoff_contract":
                        refs["dependency_handoff_override"] = {
                            "approved_at": time.time(),
                            "decision": decision or "approve",
                            "reason": refs.get("scheduler_wait_reason", ""),
                            "validation": refs.get("dependency_handoff_validation", {}),
                        }
                        refs.pop("scheduler_wait_reason", None)
                        refs.pop("scheduler_wait_type", None)
                        refs.pop("scheduler_required_worker_pool", None)
                        node.task.context_refs = refs

                        original_goal = node.task.goal
                        feedback = decision if decision not in ("approve", "retry") else "Continue despite upstream handoff contract gaps."
                        node.task.goal = f"{original_goal}\n\n[HUMAN HANDOFF CONTRACT OVERRIDE]:\n{feedback}"
                        node.status = DAGNodeStatus.PENDING
                        logger.info(f"User approved handoff contract override for task {node_id}. Rescheduling.")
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
                        self.event_bus.delete_hitl_requests_for_task(node_id)
                    except Exception as e:
                        logger.error(f"Failed to clean up HITL messages: {e}")
        except Exception as e:
            logger.error(f"Error polling HITL responses in orchestrator: {e}")
        if updated:
            self._refresh_capability_audit(dag)

    def _propagate_cancellation(self, dag: TaskDAG, failed_node_id: str):
        """
        Recursively marks all downstream tasks dependent on the failed task as CANCELLED.
        """
        for node_id, node in dag.nodes.items():
            if failed_node_id in node.dependencies and node.status not in (DAGNodeStatus.SUCCESS, DAGNodeStatus.FAILED, DAGNodeStatus.CANCELLED):
                logger.warning(f"Cancelling downstream task {node_id} due to dependency failure: {failed_node_id}")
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
