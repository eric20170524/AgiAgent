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
        worker_pool: Optional[str] = None,
        workspaces_dir: Optional[str] = None,
        registry_file: Optional[str] = None
    ):
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self.worker_pool = worker_pool or os.environ.get("AGENT_OS_WORKER_POOL") or "*"
        self.event_bus = EventBusManager(redis_url)
        self.tasks_stream = tasks_stream
        self.results_stream = results_stream
        self.group_name = group_name
        self.running = False
        self._current_task_id: Optional[str] = None
        
        self.sandbox_manager = SandboxManager(workspaces_dir)
        self.artifact_registry = ArtifactRegistry(registry_file)
        
        logger.info(f"Initialized WorkerDaemon with ID: {self.worker_id}, worker_pool={self.worker_pool}")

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

    def _write_handoff_manifest(
        self,
        task: WorkerTask,
        artifacts_dir: Path,
        status: TaskStatus,
        error_msg: Optional[str],
        logs: List[str],
        artifacts: List[Artifact],
        duration_ms: float,
        response_excerpt: str,
        execution_telemetry: Optional[Dict[str, Any]] = None,
    ) -> Path:
        manifest_path = artifacts_dir / "handoff_manifest.json"
        handoff_validation = self._validate_handoff_contract(task, artifacts, response_excerpt)
        generated_artifacts = [
            artifact.model_dump(mode="json")
            for artifact in artifacts
            if Path(artifact.path).name != "handoff_manifest.json"
        ]
        manifest = {
            "version": 1,
            "task_id": task.task_id,
            "worker_id": self.worker_id,
            "status": status.value if hasattr(status, "value") else str(status),
            "duration_ms": duration_ms,
            "agent_profile": task.agent_profile,
            "skills": task.skills,
            "required_tools": task.required_tools,
            "tool_policy": (task.context_refs or {}).get("tool_policy", {}),
            "model_policy": (task.context_refs or {}).get("runtime_model_policy") or (task.context_refs or {}).get("model_policy", {}),
            "hook_policy": (task.context_refs or {}).get("runtime_hooks") or (task.context_refs or {}).get("hook_policy", {}),
            "execution_route": task.execution_route,
            "handoff_contract": task.handoff_contract,
            "handoff_validation": handoff_validation,
            "execution_telemetry": execution_telemetry or {},
            "handoff_summary": self._build_handoff_summary(
                task,
                status,
                handoff_validation,
                generated_artifacts,
                response_excerpt,
            ),
            "constraints": task.constraints,
            "workspace_root": task.workspace_root,
            "artifacts_out": task.artifacts_out,
            "response_excerpt": response_excerpt[:4000],
            "error": error_msg,
            "upstream_dependency_artifacts": (task.context_refs or {}).get("dependency_artifacts", []),
            "upstream_dependency_handoff_summaries": (task.context_refs or {}).get("dependency_handoff_summaries", []),
            "generated_artifacts": generated_artifacts,
            "log_excerpt": "\n".join(logs[-25:])[-4000:],
            "created_at": time.time(),
        }
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return manifest_path

    def _build_execution_telemetry(
        self,
        task: WorkerTask,
        status: TaskStatus,
        duration_ms: float,
        context_manifest: Dict[str, Any] | None,
        skill_context_mode: str,
        usage: Dict[str, int],
        tool_hints: List[str],
        artifacts: List[Artifact],
        handoff_validation: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        context_budget = context_manifest.get("context_budget") if isinstance(context_manifest, dict) else {}
        budget_warnings = context_budget.get("warnings") if isinstance(context_budget, dict) else []
        if not isinstance(budget_warnings, list):
            budget_warnings = []
        execution_route = task.execution_route or (task.context_refs or {}).get("execution_route") or {}
        if not isinstance(execution_route, dict):
            execution_route = {}
        usage_totals = {
            "prompt_tokens": self._as_int(usage.get("prompt_tokens")),
            "completion_tokens": self._as_int(usage.get("completion_tokens")),
        }
        usage_totals["total_tokens"] = usage_totals["prompt_tokens"] + usage_totals["completion_tokens"]
        compact_hints = []
        for hint in tool_hints:
            text = " ".join(str(hint or "").split())
            if text and text not in compact_hints:
                compact_hints.append(text[:240])
        generated_artifacts = [
            artifact
            for artifact in artifacts
            if Path(artifact.path).name not in {"execution.log", "handoff_manifest.json"}
        ]
        telemetry = {
            "version": 1,
            "status": status.value if hasattr(status, "value") else str(status),
            "duration_ms": duration_ms,
            "agent_profile": task.agent_profile,
            "worker_pool": execution_route.get("worker_pool") or "default",
            "context": {
                "skill_context_mode": skill_context_mode or "full",
                "budget_ok": bool(context_budget.get("ok", True)) if isinstance(context_budget, dict) else True,
                "budget_warning_count": len(budget_warnings),
                "budget_warnings": budget_warnings[:8],
                "active_skill_count": self._as_int(context_budget.get("active_skill_count")) if isinstance(context_budget, dict) else len(task.skills),
                "required_tool_count": self._as_int(context_budget.get("required_tool_count")) if isinstance(context_budget, dict) else len(task.required_tools),
                "estimated_static_chars": self._as_int(context_budget.get("estimated_static_chars")) if isinstance(context_budget, dict) else 0,
            },
            "usage": usage_totals,
            "tool_hints": compact_hints[:20],
            "tool_hint_count": len(compact_hints),
            "tool_names": self._tool_names_from_hints(compact_hints),
            "artifacts": {
                "registered_count": len(artifacts),
                "generated_count": len(generated_artifacts),
            },
            "hooks": self._build_hook_telemetry(task),
        }
        if task.context_refs is not None:
            task.context_refs["runtime_hooks"] = telemetry["hooks"]
        runtime_model_policy = (task.context_refs or {}).get("runtime_model_policy")
        if isinstance(runtime_model_policy, dict) and runtime_model_policy:
            telemetry["model_policy"] = runtime_model_policy
        else:
            model_policy = self._model_policy_for_task(task)
            if model_policy:
                telemetry["model_policy"] = {
                    "version": 1,
                    "requested": {
                        "provider": str(model_policy.get("provider") or ""),
                        "model": str(model_policy.get("model") or ""),
                        "reasoning_effort": str(model_policy.get("reasoning_effort") or ""),
                        "source": str(model_policy.get("source") or "worker_default"),
                        "reason": str(model_policy.get("reason") or ""),
                    },
                    "effective": {},
                    "overrides_applied": {
                        "provider": bool(model_policy.get("provider")),
                        "model": bool(model_policy.get("model")),
                        "reasoning_effort": bool(model_policy.get("reasoning_effort")),
                    },
                }
        tool_availability = (task.context_refs or {}).get("tool_availability")
        if isinstance(tool_availability, dict) and tool_availability:
            missing_tools = self._as_list(tool_availability.get("missing_required_tools"))
            telemetry["tool_availability"] = {
                "ok": bool(tool_availability.get("ok")),
                "missing_count": len(missing_tools),
                "missing_required_tools": missing_tools[:12],
                "available_required_tools": self._as_list(tool_availability.get("available_required_tools"))[:12],
                "registered_tool_count": self._as_int(tool_availability.get("registered_tool_count")),
            }
        if isinstance(handoff_validation, dict):
            telemetry["handoff"] = {
                "ok": bool(handoff_validation.get("ok")),
                "expected_count": len(self._as_list(handoff_validation.get("expected_artifacts"))),
                "missing_count": len(self._as_list(handoff_validation.get("missing_artifacts"))),
                "missing_artifacts": self._as_list(handoff_validation.get("missing_artifacts"))[:8],
            }
        return telemetry

    @staticmethod
    def _tool_names_from_hints(tool_hints: List[str]) -> List[str]:
        names: List[str] = []
        for hint in tool_hints:
            for part in str(hint or "").split(","):
                name = part.strip().split("(", 1)[0].strip()
                if name and name not in names:
                    names.append(name)
        return names[:20]

    @staticmethod
    def _merge_usage(target: Dict[str, int], addition: Dict[str, Any]) -> None:
        for key in ("prompt_tokens", "completion_tokens"):
            try:
                value = int(addition.get(key, 0) or 0)
            except (TypeError, ValueError):
                value = 0
            target[key] = int(target.get(key, 0) or 0) + value

    @staticmethod
    def _as_int(value: Any) -> int:
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    def _build_handoff_summary(
        self,
        task: WorkerTask,
        status: TaskStatus,
        handoff_validation: Dict[str, Any],
        generated_artifacts: List[Dict[str, Any]],
        response_excerpt: str,
    ) -> Dict[str, Any]:
        excerpt = " ".join((response_excerpt or "").strip().split())
        if len(excerpt) > 360:
            excerpt = excerpt[:360].rstrip() + "..."
        artifact_evidence = self._compact_handoff_evidence(handoff_validation)
        return {
            "task_id": task.task_id,
            "agent_profile": task.agent_profile,
            "status": status.value if hasattr(status, "value") else str(status),
            "handoff_ok": handoff_validation.get("ok") if isinstance(handoff_validation, dict) else None,
            "expected_artifacts": self._as_list(handoff_validation.get("expected_artifacts")) if isinstance(handoff_validation, dict) else [],
            "satisfied_artifacts": list(artifact_evidence.keys()),
            "missing_artifacts": self._as_list(handoff_validation.get("missing_artifacts")) if isinstance(handoff_validation, dict) else [],
            "artifact_evidence": artifact_evidence,
            "generated_artifact_count": len(generated_artifacts),
            "response_excerpt": excerpt,
        }

    def _compact_handoff_evidence(self, handoff_validation: Dict[str, Any]) -> Dict[str, List[Dict[str, str]]]:
        if not isinstance(handoff_validation, dict):
            return {}
        checks = handoff_validation.get("checks")
        if not isinstance(checks, list):
            return {}

        artifact_evidence: Dict[str, List[Dict[str, str]]] = {}
        for check in checks:
            if not isinstance(check, dict) or not check.get("satisfied"):
                continue
            name = str(check.get("name") or "").strip()
            evidence_items = check.get("evidence")
            if not name or not isinstance(evidence_items, list):
                continue

            compact_items = []
            for item in evidence_items[:4]:
                if not isinstance(item, dict):
                    continue
                evidence_type = str(item.get("type") or "").strip()
                path = str(item.get("path") or "").strip()
                if evidence_type:
                    compact_items.append({"type": evidence_type, "path": path})
            if compact_items:
                artifact_evidence[name] = compact_items
        return artifact_evidence

    def _validate_handoff_contract(
        self,
        task: WorkerTask,
        artifacts: List[Artifact],
        response_excerpt: str,
    ) -> Dict[str, Any]:
        contract = task.handoff_contract or {}
        expected = self._as_list(contract.get("artifacts"))
        evidence_requirements = self._contract_evidence_requirements(contract)
        generated = [
            artifact
            for artifact in artifacts
            if Path(artifact.path).name not in {"execution.log", "handoff_manifest.json"}
        ]
        checks = []
        for name in expected:
            required_evidence_types = evidence_requirements.get(name, [])
            evidence = self._handoff_evidence_for(name, generated, response_excerpt, required_evidence_types)
            checks.append({
                "name": name,
                "required_evidence_types": required_evidence_types,
                "satisfied": bool(evidence),
                "evidence": evidence,
            })
        missing = [item["name"] for item in checks if not item["satisfied"]]
        return {
            "ok": len(missing) == 0,
            "expected_artifacts": expected,
            "missing_artifacts": missing,
            "evidence_requirements": evidence_requirements,
            "artifact_count": len(generated),
            "checks": checks,
        }

    def _handoff_evidence_for(
        self,
        expected_name: str,
        artifacts: List[Artifact],
        response_excerpt: str,
        required_evidence_types: List[str] | None = None,
    ) -> List[Dict[str, str]]:
        expected = expected_name.lower().replace("-", "_")
        evidence: List[Dict[str, str]] = []
        for artifact in artifacts:
            path = Path(artifact.path)
            filename = path.name.lower()
            suffix = path.suffix.lower()
            artifact_type = artifact.type.value if hasattr(artifact.type, "value") else str(artifact.type)

            if expected in filename.replace("-", "_"):
                evidence.append({"type": "artifact_name", "path": artifact.path})
            if "screenshot" in expected and (suffix in {".png", ".jpg", ".jpeg", ".webp"} or "screenshot" in filename):
                evidence.append({"type": "screenshot_artifact", "path": artifact.path})
            if expected in {"changed_files", "documentation_changes", "schema_changes"} and artifact_type == ArtifactType.FILE.value:
                evidence.append({"type": "file_artifact", "path": artifact.path})
            if any(term in expected for term in ("log", "report")) and artifact_type == ArtifactType.RUN_LOG.value:
                evidence.append({"type": "run_log", "path": artifact.path})
            if any(term in expected for term in ("log", "report")) and artifact_type in {ArtifactType.RUN_LOG.value, ArtifactType.FILE.value}:
                evidence.append({"type": "report_artifact", "path": artifact.path})

        text_backed = {
            "repo_summary",
            "relevant_files",
            "implementation_notes",
            "api_contract_notes",
            "migration_notes",
            "review_findings",
            "security_findings",
            "risk_notes",
            "documentation_changes",
            "test_report",
            "failure_reproduction",
        }
        if expected in text_backed and response_excerpt.strip():
            evidence.append({"type": "response_excerpt", "path": ""})
        allowed_types = set(required_evidence_types or [])
        if allowed_types:
            evidence = [item for item in evidence if item.get("type") in allowed_types]
        return evidence

    def _contract_evidence_requirements(self, contract: Dict[str, Any]) -> Dict[str, List[str]]:
        raw_evidence = contract.get("evidence")
        if not isinstance(raw_evidence, dict):
            return {}
        requirements = {}
        for artifact_name, evidence_types in raw_evidence.items():
            name = str(artifact_name or "").strip()
            if not name:
                continue
            requirements[name] = self._as_list(evidence_types)
        return requirements

    @staticmethod
    def _as_list(value: Any) -> List[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [value] if value else []
        if isinstance(value, list):
            return [str(item) for item in value if item]
        return [str(value)]

    @staticmethod
    def _skill_context_mode_for_manifest(context_manifest: Dict[str, Any]) -> str:
        context_budget = context_manifest.get("context_budget") if isinstance(context_manifest, dict) else {}
        warnings = context_budget.get("warnings") if isinstance(context_budget, dict) else []
        if not isinstance(warnings, list):
            return "full"
        progressive_fields = {"active_skill_count", "active_skill_context_chars", "estimated_static_chars"}
        for warning in warnings:
            if isinstance(warning, dict) and warning.get("field") in progressive_fields:
                return "summary_only"
        return "full"

    def _build_tool_availability(
        self,
        required_tools: List[str],
        registered_tools: List[str],
    ) -> Dict[str, Any]:
        """Compare capability-required tools with this worker's registered AgentLoop tools."""
        registered_set = {str(tool) for tool in registered_tools if tool}
        required = self._as_list(required_tools)
        available = [tool for tool in required if tool in registered_set]
        missing = [tool for tool in required if tool not in registered_set]
        return {
            "version": 1,
            "ok": not missing,
            "required_tools": required,
            "available_required_tools": available,
            "missing_required_tools": missing,
            "registered_tool_count": len(registered_set),
            "registered_tools_sample": sorted(registered_set)[:40],
        }

    def _model_policy_for_task(self, task: WorkerTask) -> Dict[str, Any]:
        refs = task.context_refs if isinstance(task.context_refs, dict) else {}
        policy = refs.get("model_policy")
        if isinstance(policy, dict) and policy:
            return policy

        contract = task.capability_contract if isinstance(task.capability_contract, dict) else refs.get("capability_contract")
        if isinstance(contract, dict):
            contract_policy = contract.get("model_policy")
            if isinstance(contract_policy, dict) and contract_policy:
                return contract_policy
        return {}

    def _apply_model_policy_to_config(self, config: Any, model_policy: Dict[str, Any] | None) -> Dict[str, Any]:
        defaults = config.agents.defaults
        before = {
            "provider": str(getattr(defaults, "provider", "") or ""),
            "model": str(getattr(defaults, "model", "") or ""),
            "reasoning_effort": str(getattr(defaults, "reasoning_effort", "") or ""),
        }
        policy = model_policy if isinstance(model_policy, dict) else {}
        requested = {
            "provider": str(policy.get("provider") or "").strip(),
            "model": str(policy.get("model") or "").strip(),
            "reasoning_effort": str(policy.get("reasoning_effort") or "").strip(),
            "source": str(policy.get("source") or "worker_default").strip(),
            "reason": str(policy.get("reason") or "").strip(),
        }

        if requested["provider"]:
            defaults.provider = requested["provider"]
        if requested["model"]:
            defaults.model = requested["model"]
        if requested["reasoning_effort"]:
            defaults.reasoning_effort = requested["reasoning_effort"]

        effective = {
            "provider": str(getattr(defaults, "provider", "") or ""),
            "model": str(getattr(defaults, "model", "") or ""),
            "reasoning_effort": str(getattr(defaults, "reasoning_effort", "") or ""),
        }
        return {
            "version": 1,
            "requested": requested,
            "effective": effective,
            "defaults_before": before,
            "overrides_applied": {
                "provider": bool(requested["provider"]),
                "model": bool(requested["model"]),
                "reasoning_effort": bool(requested["reasoning_effort"]),
            },
        }

    def _hook_policy_for_task(self, task: WorkerTask) -> Dict[str, Any]:
        refs = task.context_refs if isinstance(task.context_refs, dict) else {}
        policy = refs.get("hook_policy")
        if isinstance(policy, dict) and policy:
            return policy

        contract = task.capability_contract if isinstance(task.capability_contract, dict) else refs.get("capability_contract")
        if isinstance(contract, dict):
            contract_policy = contract.get("hook_policy")
            if isinstance(contract_policy, dict) and contract_policy:
                return contract_policy
        return {}

    def _record_lifecycle_hook(self, task: WorkerTask, hook_name: str) -> None:
        if task.context_refs is None:
            task.context_refs = {}
        completed = self._as_list(task.context_refs.get("runtime_hooks_completed"))
        hook_name = str(hook_name or "").strip()
        if hook_name and hook_name not in completed:
            completed.append(hook_name)
        task.context_refs["runtime_hooks_completed"] = completed

    def _build_hook_telemetry(self, task: WorkerTask) -> Dict[str, Any]:
        policy = self._hook_policy_for_task(task)
        completed = self._as_list((task.context_refs or {}).get("runtime_hooks_completed"))
        required_hooks = self._as_list(policy.get("required_hooks"))
        optional_hooks = self._as_list(policy.get("optional_hooks"))
        supported_hooks = {
            "model_policy_apply",
            "tool_availability_check",
            "context_manifest_refresh",
            "artifact_registration",
            "dream_consolidation",
            "handoff_manifest_write",
        }
        unsupported_required = [hook for hook in required_hooks if hook not in supported_hooks]
        missing_required = [
            hook
            for hook in required_hooks
            if hook in supported_hooks and hook not in completed
        ]
        return {
            "version": 1,
            "mode": str(policy.get("mode") or "audit"),
            "source": str(policy.get("source") or "registry_default"),
            "required_hooks": required_hooks,
            "optional_hooks": optional_hooks,
            "completed_hooks": completed,
            "missing_required_hooks": missing_required,
            "unsupported_required_hooks": unsupported_required,
            "ok": not missing_required and not unsupported_required,
        }

    def _build_execution_context(self, task: WorkerTask, workspace_dir: Path, artifacts_dir: Path, sandbox_dir: Path) -> str:
        refs = task.context_refs or {}
        dependency_artifacts = refs.get("dependency_artifacts") or []
        dependency_handoff_summaries = refs.get("dependency_handoff_summaries") or []
        dependency_handoffs = refs.get("dependency_handoffs") or []
        execution_route = task.execution_route or refs.get("execution_route") or {}
        if not isinstance(execution_route, dict):
            execution_route = {}
        lines = [
            "# === AGENT-OS EXECUTION WORKSPACE ===",
            f"- Shared project workspace: {workspace_dir}",
            f"- Task artifact output directory: {artifacts_dir}",
            f"- Runtime sandbox directory: {sandbox_dir}",
            f"- Subagent profile: {task.agent_profile or refs.get('agent_profile') or 'general_implementer'}",
            f"- Execution route: runtime={execution_route.get('runtime', 'nanomate')}, worker_pool={execution_route.get('worker_pool', 'default')}, isolation={execution_route.get('isolation', 'task_session')}, handoff_mode={execution_route.get('handoff_mode', 'artifact_contract')}",
            "- Execute commands from the shared project workspace unless the task explicitly says otherwise.",
            "- Put durable project code and documents in the shared project workspace.",
            "- Put task-specific reports, screenshots, exports, and handoff notes in the task artifact output directory.",
        ]

        runtime_model_policy = refs.get("runtime_model_policy") if isinstance(refs.get("runtime_model_policy"), dict) else {}
        model_policy = refs.get("model_policy") if isinstance(refs.get("model_policy"), dict) else {}
        if runtime_model_policy:
            effective = runtime_model_policy.get("effective") if isinstance(runtime_model_policy.get("effective"), dict) else {}
            requested = runtime_model_policy.get("requested") if isinstance(runtime_model_policy.get("requested"), dict) else {}
            model_text = str(effective.get("model") or "default")
            provider_text = str(effective.get("provider") or "default")
            source_text = str(requested.get("source") or "worker_default")
            lines.append(f"- Runtime model policy: provider={provider_text}, model={model_text}, source={source_text}")
        elif model_policy:
            policy_parts = []
            if model_policy.get("provider"):
                policy_parts.append(f"provider={model_policy.get('provider')}")
            if model_policy.get("model"):
                policy_parts.append(f"model={model_policy.get('model')}")
            if model_policy.get("reasoning_effort"):
                policy_parts.append(f"reasoning_effort={model_policy.get('reasoning_effort')}")
            if not policy_parts:
                policy_parts.append("worker defaults")
            lines.append(f"- Model policy: {', '.join(policy_parts)}, source={model_policy.get('source') or 'worker_default'}")

        hook_policy = refs.get("hook_policy") if isinstance(refs.get("hook_policy"), dict) else {}
        if hook_policy:
            required_hooks = self._as_list(hook_policy.get("required_hooks"))
            optional_hooks = self._as_list(hook_policy.get("optional_hooks"))
            required_text = ", ".join(required_hooks) if required_hooks else "(none)"
            optional_text = ", ".join(optional_hooks) if optional_hooks else "(none)"
            lines.append(
                "- Lifecycle hook policy: "
                f"mode={hook_policy.get('mode', 'audit')}, "
                f"required={required_text}, optional={optional_text}"
            )

        capability_snapshot_ref = refs.get("capability_snapshot_ref") if isinstance(refs.get("capability_snapshot_ref"), dict) else {}
        if capability_snapshot_ref:
            lines.append(
                "- Capability snapshot: "
                f"snapshot={capability_snapshot_ref.get('snapshot_sha256', '')}, "
                f"catalog={capability_snapshot_ref.get('planner_catalog_sha256', '')}, "
                f"config={capability_snapshot_ref.get('config_sha256', '')}"
            )

        capability_contract = task.capability_contract or refs.get("capability_contract") or {}
        if isinstance(capability_contract, dict) and capability_contract:
            lines.append(
                "- Capability contract: "
                f"type={capability_contract.get('contract_type', 'subagent_task')}, "
                f"profile={capability_contract.get('agent_profile') or task.agent_profile or refs.get('agent_profile') or 'unassigned'}, "
                f"worker_pool={capability_contract.get('worker_pool') or execution_route.get('worker_pool', 'default')}, "
                f"ready={capability_contract.get('ready', True)}"
            )

        active_skills = task.skills or refs.get("active_skills") or []
        if active_skills:
            lines.append(f"- Active NanoMate skills: {', '.join(active_skills)}")

        required_tools = task.required_tools or refs.get("required_tools") or []
        if required_tools:
            lines.append(f"- Expected tools: {', '.join(required_tools)}")

        tool_availability = refs.get("tool_availability") if isinstance(refs.get("tool_availability"), dict) else {}
        if tool_availability:
            available_tools = self._as_list(tool_availability.get("available_required_tools"))
            missing_tools = self._as_list(tool_availability.get("missing_required_tools"))
            available_text = f"available={', '.join(available_tools)}" if available_tools else "available=(none)"
            missing_text = f"; missing={', '.join(missing_tools)}" if missing_tools else ""
            lines.append(f"- Runtime tool availability: {available_text}{missing_text}")

        capability_binding = refs.get("capability_binding") if isinstance(refs.get("capability_binding"), dict) else {}
        binding_profile = capability_binding.get("profile") if isinstance(capability_binding.get("profile"), dict) else {}
        if binding_profile:
            binding_reason = str(binding_profile.get("reason") or "").strip()
            source = str(binding_profile.get("source") or "unknown")
            if binding_reason:
                lines.append(f"- Capability binding: profile_source={source}; {binding_reason}")
            else:
                lines.append(f"- Capability binding: profile_source={source}")
        skill_bindings = capability_binding.get("skill_bindings") if isinstance(capability_binding, dict) else []
        if isinstance(skill_bindings, list) and skill_bindings:
            parts = [
                f"{item.get('name')}({item.get('source')})"
                for item in skill_bindings[:8]
                if isinstance(item, dict) and item.get("name")
            ]
            if parts:
                lines.append(f"- Skill binding sources: {', '.join(parts)}")
        tool_bindings = capability_binding.get("tool_bindings") if isinstance(capability_binding, dict) else []
        if isinstance(tool_bindings, list) and tool_bindings:
            parts = [
                f"{item.get('name')}({item.get('source')})"
                for item in tool_bindings[:8]
                if isinstance(item, dict) and item.get("name")
            ]
            if parts:
                lines.append(f"- Tool binding sources: {', '.join(parts)}")

        tool_policy = refs.get("tool_policy") if isinstance(refs.get("tool_policy"), dict) else {}
        preferred_tools = self._as_list(tool_policy.get("preferred_tools")) if tool_policy else []
        if preferred_tools:
            lines.append(f"- Preferred tool order: {', '.join(preferred_tools)}")
        for guidance in self._as_list(tool_policy.get("guidance"))[:6] if tool_policy else []:
            lines.append(f"- Tool policy: {guidance}")

        target_paths = refs.get("target_paths") or []
        if target_paths:
            lines.append(f"- Target paths for delayed local rules: {', '.join(target_paths)}")

        context_manifest = refs.get("context_manifest") or {}
        local_rule_files = context_manifest.get("local_rule_files") if isinstance(context_manifest, dict) else []
        if local_rule_files:
            lines.append(f"- Loaded target-local rules: {', '.join(local_rule_files)}")
        context_budget = context_manifest.get("context_budget") if isinstance(context_manifest, dict) else {}
        skill_context_mode = self._skill_context_mode_for_manifest(context_manifest)
        if skill_context_mode == "summary_only":
            lines.append("- Active skill instructions are in progressive-loading mode; read specific SKILL.md files only when needed.")
        if isinstance(context_budget, dict) and context_budget.get("warnings"):
            warning_parts = [
                f"{item.get('field')}={item.get('actual')}/{item.get('limit')}"
                for item in context_budget.get("warnings", [])
                if isinstance(item, dict)
            ]
            if warning_parts:
                lines.append(f"- Context budget warnings: {', '.join(warning_parts)}")

        handoff_contract = task.handoff_contract or refs.get("handoff_contract") or {}
        if handoff_contract:
            lines.append(f"- Handoff contract: {json.dumps(handoff_contract, ensure_ascii=False)}")

        unresolved_skills = refs.get("unresolved_skills") or []
        if unresolved_skills:
            lines.append(f"- Ignored unresolved skill labels: {', '.join(unresolved_skills)}")

        unresolved_tools = refs.get("unresolved_tools") or []
        if unresolved_tools:
            lines.append(f"- Ignored disallowed tool labels: {', '.join(unresolved_tools)}")

        if dependency_artifacts:
            lines.append("")
            lines.append("# === UPSTREAM DEPENDENCY ARTIFACTS ===")
            for item in dependency_artifacts:
                lines.append(f"- {item.get('task_id')}: {item.get('path')} ({item.get('type')})")

        if dependency_handoff_summaries:
            lines.append("")
            lines.append("# === UPSTREAM HANDOFF SUMMARIES ===")
            for item in dependency_handoff_summaries:
                profile = item.get("agent_profile") or "unknown_profile"
                status = item.get("status") or "UNKNOWN"
                missing = [str(value) for value in (item.get("missing_artifacts") or []) if value]
                satisfied = [str(value) for value in (item.get("satisfied_artifacts") or []) if value]
                excerpt = (item.get("response_excerpt") or "").strip().replace("\n", " ")
                if len(excerpt) > 240:
                    excerpt = excerpt[:240].rstrip() + "..."
                missing_text = f"; missing={', '.join(missing)}" if missing else ""
                satisfied_text = f"; satisfied={', '.join(satisfied)}" if satisfied else ""
                lines.append(f"- {item.get('source_task_id') or item.get('task_id')}: {profile} -> {status}{satisfied_text}{missing_text}; {excerpt}")
                artifact_evidence = item.get("artifact_evidence")
                if isinstance(artifact_evidence, dict) and artifact_evidence:
                    evidence_parts = []
                    for artifact_name, evidence_items in list(artifact_evidence.items())[:4]:
                        if not isinstance(evidence_items, list):
                            continue
                        evidence_types = [
                            str(evidence.get("type"))
                            for evidence in evidence_items
                            if isinstance(evidence, dict) and evidence.get("type")
                        ]
                        if evidence_types:
                            evidence_parts.append(f"{artifact_name}: {', '.join(evidence_types[:4])}")
                    if evidence_parts:
                        lines.append(f"  evidence: {'; '.join(evidence_parts)}")
        elif dependency_handoffs:
            lines.append("")
            lines.append("# === UPSTREAM HANDOFF SUMMARIES ===")
            for item in dependency_handoffs:
                profile = item.get("agent_profile") or "unknown_profile"
                status = item.get("status") or "UNKNOWN"
                excerpt = (item.get("response_excerpt") or "").strip().replace("\n", " ")
                if len(excerpt) > 240:
                    excerpt = excerpt[:240].rstrip() + "..."
                lines.append(f"- {item.get('task_id')}: {profile} -> {status}; {excerpt}")

        return "\n".join(lines)

    def setup(self):
        """
        Sets up the consumer group on the tasks stream.
        """
        logger.info(f"Setting up consumer group {self.group_name} on stream {self.tasks_stream} for worker_pool={self.worker_pool}")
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
                self.update_heartbeat("", status="IDLE")
                # Consume 1 task, block for up to 1000ms
                tasks = await asyncio.to_thread(
                    self.event_bus.consume_tasks,
                    self.tasks_stream,
                    self.group_name,
                    self.worker_id,
                    count=1,
                    block_ms=1000,
                    worker_pool=self.worker_pool,
                )
                
                if not tasks:
                    await asyncio.sleep(0.1)
                    continue

                message_id, task = tasks[0]
                route = task.execution_route or task.context_refs.get("execution_route") or {}
                task_pool = route.get("worker_pool", "default") if isinstance(route, dict) else "default"
                logger.info(f"Received task {task.task_id} for worker_pool={task_pool} (Message ID: {message_id})")
                self.update_heartbeat(task.task_id, status="RUNNING")
                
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
        response_excerpt = ""
        execution_telemetry: Dict[str, Any] = {}
        runtime_context_manifest: Dict[str, Any] = {}
        runtime_skill_context_mode = "full"
        usage_totals: Dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0}
        tool_hints: List[str] = []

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
                
                # Create a git stash checkpoint if inside a git repository
                git_dir = Path(task.workspace_root) / ".git"
                if git_dir.exists() and git_dir.is_dir():
                    try:
                        import subprocess
                        subprocess.check_call(
                            ["git", "stash", "push", "--include-untracked", "-m", f"checkpoint: pre-task {task.task_id}"],
                            cwd=task.workspace_root
                        )
                        execution_telemetry["checkpoint_created"] = True
                        log_event(f"Created git stash checkpoint for workspace_root {task.workspace_root}")
                    except Exception as stash_e:
                        log_event(f"Warning: Failed to create git stash checkpoint: {stash_e}")
                        execution_telemetry["checkpoint_created"] = False
                        
            execution_route = task.execution_route or task.context_refs.get("execution_route") or {}
            worker_pool = execution_route.get("worker_pool", "default") if isinstance(execution_route, dict) else "default"
            log_event(f"Execution workspace resolved to {workspace_dir}")
            log_event(f"Execution route worker_pool resolved to {worker_pool}")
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
                if task.context_refs is None:
                    task.context_refs = {}
                model_policy = self._model_policy_for_task(task)
                runtime_model_policy = self._apply_model_policy_to_config(config, model_policy)
                if not isinstance(task.context_refs.get("model_policy"), dict) or not task.context_refs.get("model_policy"):
                    task.context_refs["model_policy"] = runtime_model_policy["requested"]
                task.context_refs["runtime_model_policy"] = runtime_model_policy
                self._record_lifecycle_hook(task, "model_policy_apply")
                log_event(
                    "Model policy resolved to "
                    f"provider={runtime_model_policy['effective']['provider'] or 'default'}, "
                    f"model={runtime_model_policy['effective']['model'] or 'default'}, "
                    f"source={runtime_model_policy['requested']['source'] or 'worker_default'}"
                )
                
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
                tool_availability = self._build_tool_availability(
                    task.required_tools,
                    agent.tools.tool_names,
                )
                task.context_refs["tool_availability"] = tool_availability
                self._record_lifecycle_hook(task, "tool_availability_check")
                if not tool_availability["ok"]:
                    missing_tools = ", ".join(tool_availability["missing_required_tools"])
                    status = TaskStatus.FAILED
                    error_msg = f"Missing required AgentLoop tools for capability profile: {missing_tools}"
                    log_event(error_msg)
                
                async def on_progress(text: str, *, tool_hint: bool = False):
                    log_event(f"[Progress] {text}")
                    if tool_hint:
                        compact_hint = " ".join(str(text or "").split())
                        if compact_hint:
                            tool_hints.append(compact_hint)
                    
                async def on_stream(delta: str):
                    pass
                    
                # 3. Check cancellation before starting
                if status == TaskStatus.FAILED:
                    pass
                elif self.event_bus.is_cancelled(task.task_id):
                    status = TaskStatus.CANCELLED
                    log_event("Task cancelled before AgentLoop execution started.")
                else:
                    # Context Layering: build layered context from global rules, vector db and task refs
                    broker = ContextBroker()
                    task.context_refs["context_manifest"] = broker.collect_context_manifest(task.context_refs)
                    self._record_lifecycle_hook(task, "context_manifest_refresh")
                    runtime_context_manifest = task.context_refs["context_manifest"]
                    enriched_goal = broker.build_layered_context(task.goal, task.context_refs)
                    execution_context = self._build_execution_context(task, workspace_dir, artifacts_dir, sandbox_dir)
                    enriched_goal = f"{execution_context}\n\n{enriched_goal}"
                    profile_briefing = task.context_refs.get("profile_briefing") if task.context_refs else None
                    skill_context_mode = self._skill_context_mode_for_manifest(task.context_refs["context_manifest"])
                    runtime_skill_context_mode = skill_context_mode
                    if skill_context_mode == "summary_only":
                        log_event("Active skill context switched to progressive-loading summary mode due to context budget warnings.")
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
                                skill_names=task.skills,
                                profile_briefing=profile_briefing,
                                skill_context_mode=skill_context_mode,
                                allowed_tools=task.required_tools,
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
                        self._merge_usage(usage_totals, getattr(agent, "_last_usage", {}) or {})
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
                            response_excerpt = outbound_msg.content or ""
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
                            execution_telemetry=self._build_execution_telemetry(
                                task=task,
                                status=status,
                                duration_ms=(time.time() - start_time) * 1000,
                                context_manifest=runtime_context_manifest,
                                skill_context_mode=runtime_skill_context_mode,
                                usage=usage_totals,
                                tool_hints=tool_hints,
                                artifacts=[],
                            ),
                            duration_ms=(time.time() - start_time) * 1000
                        )
                        await dream_engine.consolidate_task_run(
                            task=task,
                            result=temp_res,
                            provider=provider,
                            model=config.agents.defaults.model
                        )
                        self._record_lifecycle_hook(task, "dream_consolidation")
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

            self._record_lifecycle_hook(task, "artifact_registration")
            try:
                duration_so_far_ms = (time.time() - start_time) * 1000
                handoff_validation = self._validate_handoff_contract(task, artifacts, response_excerpt)
                execution_telemetry = self._build_execution_telemetry(
                    task=task,
                    status=status,
                    duration_ms=duration_so_far_ms,
                    context_manifest=runtime_context_manifest or (task.context_refs or {}).get("context_manifest", {}),
                    skill_context_mode=runtime_skill_context_mode,
                    usage=usage_totals,
                    tool_hints=tool_hints,
                    artifacts=artifacts,
                    handoff_validation=handoff_validation,
                )
                manifest_path = self._write_handoff_manifest(
                    task=task,
                    artifacts_dir=artifacts_dir,
                    status=status,
                    error_msg=error_msg,
                    logs=logs,
                    artifacts=artifacts,
                    duration_ms=duration_so_far_ms,
                    response_excerpt=response_excerpt,
                    execution_telemetry=execution_telemetry,
                )
                manifest_artifact = self.artifact_registry.register_file(
                    task_id=task.task_id,
                    worker_id=self.worker_id,
                    file_path=manifest_path,
                    artifact_type=ArtifactType.FILE,
                )
                if manifest_artifact.path not in registered_paths:
                    artifacts.append(manifest_artifact)
                    registered_paths.add(manifest_artifact.path)
                self._record_lifecycle_hook(task, "handoff_manifest_write")
                if isinstance(execution_telemetry, dict) and "hooks" in execution_telemetry:
                    execution_telemetry["hooks"] = self._build_hook_telemetry(task)
                    task.context_refs["runtime_hooks"] = execution_telemetry["hooks"]
            except Exception as e:
                logger.error(f"Failed to write/register handoff manifest: {e}")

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
            execution_telemetry=execution_telemetry,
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

    def update_heartbeat(self, task_id: str = "", status: str = "RUNNING"):
        """
        Updates worker heartbeat in SQLite.
        """
        try:
            self.event_bus.set_heartbeat(self.worker_id, task_id, status, worker_pool=self.worker_pool)
            logger.debug(f"Heartbeat updated for worker {self.worker_id} status={status} task={task_id or '<idle>'}")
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
