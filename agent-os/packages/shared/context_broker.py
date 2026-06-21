import os
import sys
import hashlib
import re
from pathlib import Path
from typing import List, Dict, Any, Optional

# Add NanoMate search paths
base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../NanoMate"))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)
    sys.path.insert(0, os.path.join(base_dir, "nanobot_core"))

try:
    from nanobot.agent.vector_db import SimpleVectorDB
except ImportError:
    # Minimal fallback version of SimpleVectorDB if not available during imports/testing
    import json
    import math
    class SimpleVectorDB:
        def __init__(self, storage_file: Path):
            self.storage_file = storage_file
            self.data = []
            self._load()
        def _load(self):
            if self.storage_file.exists():
                try:
                    self.data = json.loads(self.storage_file.read_text(encoding="utf-8"))
                except Exception:
                    self.data = []
        def _save(self):
            self.storage_file.parent.mkdir(parents=True, exist_ok=True)
            self.storage_file.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        def _cosine_similarity(self, v1, v2) -> float:
            dot_product = sum(a * b for a, b in zip(v1, v2))
            norm_v1 = math.sqrt(sum(a * a for a in v1))
            norm_v2 = math.sqrt(sum(b * b for b in v2))
            if norm_v1 == 0 or norm_v2 == 0:
                return 0.0
            return dot_product / (norm_v1 * norm_v2)
        def add(self, text: str, embedding: List[float], metadata: Dict[str, Any] = None):
            self.data.append({"text": text, "embedding": embedding, "metadata": metadata or {}})
            self._save()
        def search(self, query_embedding: List[float], top_k: int = 3, threshold: float = 0.7) -> List[Dict[str, Any]]:
            results = []
            for item in self.data:
                sim = self._cosine_similarity(query_embedding, item["embedding"])
                if sim >= threshold:
                    results.append((sim, item))
            results.sort(key=lambda x: x[0], reverse=True)
            return [{"score": sim, "text": item["text"], "metadata": item["metadata"]} for sim, item in results[:top_k]]


def get_text_embedding(text: str) -> List[float]:
    """
    Generates a deterministic 128-dimensional normalized vector representation of a text
    using word hashing. This provides a lightweight keyword-similarity vector
    without external dependencies, fully compatible with SimpleVectorDB.
    """
    vector = [0.0] * 128
    words = text.lower().split()
    if not words:
        return [1.0 / (128 ** 0.5)] * 128
        
    for word in words:
        # Use hashlib to ensure consistency across python processes/platforms
        h = hashlib.md5(word.encode("utf-8")).hexdigest()
        idx = int(h, 16) % 128
        vector[idx] += 1.0
        
    # Normalize vector to unit length
    norm = sum(val ** 2 for val in vector) ** 0.5
    if norm == 0:
        return [1.0 / (128 ** 0.5)] * 128
    return [val / norm for val in vector]


class ContextBroker:
    """
    Manages Layered Context (Global Context + Partial Project Context via SimpleVectorDB + Task Context)
    to feed localized workers the minimal relevant information needed for execution.
    """
    def __init__(self, memory_dir: Optional[Path] = None, global_rules_path: Optional[Path] = None):
        self.memory_dir = memory_dir or (Path.home() / ".nanobot" / "memory")
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        
        self.vector_db_file = self.memory_dir / "vectors.json"
        self.vector_db = SimpleVectorDB(self.vector_db_file)
        
        # Load Global Rules
        self.global_rules = ""
        if global_rules_path and Path(global_rules_path).exists():
            try:
                self.global_rules = Path(global_rules_path).read_text(encoding="utf-8")
            except Exception as e:
                self.global_rules = f"Error loading global rules: {e}"
        else:
            # Check default agent-os config rules first
            shared_dir = Path(__file__).resolve().parent
            agent_os_root = shared_dir.parent.parent
            agent_os_config_rules = agent_os_root / "config" / "5_AGENT_RULES.md"
            if agent_os_config_rules.exists():
                try:
                    self.global_rules = agent_os_config_rules.read_text(encoding="utf-8")
                except Exception:
                    pass

            if not self.global_rules:
                # Check default NanoMate docs rules as fallback
                default_docs_rules = Path(base_dir) / "docs" / "5_AGENT_RULES.md"
                if default_docs_rules.exists():
                    try:
                        self.global_rules = default_docs_rules.read_text(encoding="utf-8")
                    except Exception:
                        pass
            
            if not self.global_rules:
                # Fallback default rules
                self.global_rules = (
                    "### General Rules:\n"
                    "1. Always restrict execution and modifications to the authorized workspace.\n"
                    "2. Avoid destructive shell operations unless approved.\n"
                    "3. Adhere to Python virtual environment constraints.\n"
                    "4. Clean up temporary files upon task completion."
                )

    def index_text(self, text: str, metadata: Optional[Dict[str, Any]] = None):
        """Indexes a single block of text into SimpleVectorDB."""
        embedding = get_text_embedding(text)
        self.vector_db.add(text, embedding, metadata)

    def index_file(self, file_path: Path, chunk_size: int = 1000):
        """Reads a file, chunks it, and indexes each chunk."""
        if not file_path.exists() or not file_path.is_file():
            return
        
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return # Skip unreadable files
            
        filename = file_path.name
        # Simple chunking by character count (can be line-based too)
        chunks = [content[i:i+chunk_size] for i in range(0, len(content), chunk_size)]
        
        for idx, chunk in enumerate(chunks):
            metadata = {
                "source": str(file_path.resolve()),
                "filename": filename,
                "chunk_index": idx,
                "total_chunks": len(chunks)
            }
            # Prefix chunk with filename context to improve retrieval relevance
            indexed_text = f"File: {filename} (Chunk {idx+1}/{len(chunks)})\n\n{chunk}"
            self.index_text(indexed_text, metadata)

    def index_directory(self, dir_path: Path, exclude_patterns: Optional[List[str]] = None):
        """
        Scans and indexes files in the directory recursively.
        Skips common large or binary directories.
        """
        if not dir_path.exists() or not dir_path.is_dir():
            return
            
        exclude_dirs = {
            ".venv", "venv", ".git", "__pycache__", "build", "dist", "node_modules",
            ".pytest_cache", ".idea", ".vscode"
        }
        
        for root, dirs, files in os.walk(dir_path):
            # Prune excluded directories in-place
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            
            for file in files:
                file_path = Path(root) / file
                # Skip common binary/media extensions
                if file_path.suffix.lower() in {
                    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip", ".tar", ".gz",
                    ".exe", ".dll", ".so", ".pyc", ".db", ".sqlite", ".log"
                }:
                    continue
                
                # Check custom exclude patterns
                if exclude_patterns:
                    skip = False
                    for pat in exclude_patterns:
                        if pat in str(file_path):
                            skip = True
                            break
                    if skip:
                        continue
                
                self.index_file(file_path)

    def build_layered_context(self, task_goal: str, context_refs: Optional[Dict[str, Any]] = None) -> str:
        """
        Formats and returns the layered context: Global Rules + Partial Project context + Task info.
        """
        context_parts = []
        
        # 1. Global Context
        context_parts.append("# === SYSTEM GLOBAL RULES ===")
        context_parts.append(self.global_rules)
        context_parts.append("")

        # 2. Target-local rules, loaded only for planner-declared task paths.
        context_manifest = self.collect_context_manifest(context_refs)
        local_rules = self._load_target_local_rules(context_manifest)
        if local_rules:
            context_parts.append("# === TARGET LOCAL RULES (DELAYED CONTEXT) ===")
            context_parts.append(local_rules)
            context_parts.append("")
        
        # 3. Partial Project Context (Retrieve from VectorDB)
        query = task_goal
        if context_refs and "query" in context_refs:
            query = context_refs["query"]
            
        query_emb = get_text_embedding(query)
        # Search VectorDB with low threshold to grab anything relevant
        matches = self.vector_db.search(query_emb, top_k=3, threshold=0.1)
        
        if matches:
            context_parts.append("# === RELEVANT PROJECT CONTEXT (MEMORIES / CODE) ===")
            for i, match in enumerate(matches, 1):
                meta = match.get("metadata", {})
                source = meta.get("source", "Unknown")
                score = match.get("score", 0.0)
                context_parts.append(f"--- MATCH {i} [Similarity: {score:.3f}] [Source: {source}] ---")
                context_parts.append(match["text"])
                context_parts.append("")
        
        # 4. Task Goal
        context_parts.append("# === TASK GOAL ===")
        context_parts.append(task_goal)
        context_parts.append("")

        # 5. Task Context details
        if context_refs and "files" in context_refs:
            context_parts.append("# === SPECIFIC TASK FILES ===")
            for f in context_refs["files"]:
                context_parts.append(f"- {f}")

            context_parts.append("")
            context_parts.append("# === SPECIFIC TASK FILE SNIPPETS ===")
            for f in context_refs["files"][:8]:
                try:
                    file_path = Path(f).expanduser()
                    if not file_path.exists() or not file_path.is_file():
                        continue
                    if file_path.stat().st_size > 64_000:
                        continue
                    raw = file_path.read_bytes()
                    if b"\x00" in raw:
                        continue
                    text = raw.decode("utf-8", errors="replace")
                    context_parts.append(f"--- FILE: {file_path} ---")
                    context_parts.append(text[:8000])
                    if len(text) > 8000:
                        context_parts.append("[truncated]")
                    context_parts.append("")
                except Exception:
                    continue
            context_parts.append("")
            
        return "\n".join(context_parts)

    def collect_context_manifest(self, context_refs: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        manifest = {
            "workspace_root": None,
            "target_paths": [],
            "local_rule_files": [],
            "ignored_target_paths": [],
            "context_injections": {
                "agent_profile": None,
                "active_skills": [],
                "required_tools": [],
                "execution_route": {},
                "model_policy": {},
                "hook_policy": {},
                "tool_policy": {},
                "capability_binding": {},
                "capability_snapshot_ref": {},
                "profile_context_files": [],
                "handoff_artifacts": [],
                "profile_briefing_chars": 0,
                "active_skill_context_chars": 0,
                "context_budget_policy": {},
            },
            "context_budget": {
                "active_skill_count": 0,
                "required_tool_count": 0,
                "profile_context_file_count": 0,
                "local_rule_file_count": 0,
                "target_path_count": 0,
                "profile_briefing_chars": 0,
                "active_skill_context_chars": 0,
                "local_rule_chars": 0,
                "estimated_static_chars": 0,
                "policy": {},
                "warnings": [],
                "ok": True,
            },
        }
        if not context_refs:
            return manifest

        self._attach_context_injection_audit(manifest, context_refs)

        workspace_raw = context_refs.get("workspace_root")
        if not workspace_raw:
            return manifest

        raw_targets = self._as_list(context_refs.get("target_paths")) + self._as_list(context_refs.get("files"))
        manifest["target_paths"] = raw_targets
        self._refresh_context_budget(manifest)

        try:
            workspace_root = Path(str(workspace_raw)).expanduser().resolve()
        except Exception:
            return manifest
        manifest["workspace_root"] = str(workspace_root)
        if not workspace_root.exists() or not workspace_root.is_dir():
            return manifest

        if not raw_targets:
            return manifest

        rule_files: list[Path] = []
        seen: set[Path] = set()
        ignored_targets: list[str] = []
        for raw_target in raw_targets:
            target_dir = self._resolve_target_dir(workspace_root, raw_target)
            if not target_dir:
                ignored_targets.append(raw_target)
                continue
            for directory in self._directory_chain(workspace_root, target_dir):
                for rule_file in self._rule_files_for_directory(directory):
                    if rule_file not in seen:
                        seen.add(rule_file)
                        rule_files.append(rule_file)

        manifest["local_rule_files"] = [
            str(rule_file.relative_to(workspace_root))
            for rule_file in rule_files
        ]
        manifest["ignored_target_paths"] = ignored_targets
        context_budget = manifest.get("context_budget") if isinstance(manifest.get("context_budget"), dict) else {}
        context_budget["local_rule_chars"] = self._estimate_local_rule_chars(workspace_root, manifest["local_rule_files"])
        manifest["context_budget"] = context_budget
        self._refresh_context_budget(manifest)
        return manifest

    def _attach_context_injection_audit(self, manifest: Dict[str, Any], context_refs: Dict[str, Any]) -> None:
        route = context_refs.get("execution_route")
        if not isinstance(route, dict):
            route = {}

        handoff_contract = context_refs.get("handoff_contract")
        handoff_artifacts = []
        if isinstance(handoff_contract, dict):
            handoff_artifacts = self._as_list(handoff_contract.get("artifacts"))

        profile_briefing = str(context_refs.get("profile_briefing") or "")
        budget_policy = context_refs.get("context_budget_policy")
        if not isinstance(budget_policy, dict):
            budget_policy = {}
        manifest["context_injections"] = {
            "agent_profile": context_refs.get("agent_profile"),
            "active_skills": self._as_list(context_refs.get("active_skills")),
            "required_tools": self._as_list(context_refs.get("required_tools")),
            "execution_route": route,
            "model_policy": context_refs.get("model_policy") if isinstance(context_refs.get("model_policy"), dict) else {},
            "hook_policy": context_refs.get("hook_policy") if isinstance(context_refs.get("hook_policy"), dict) else {},
            "tool_policy": context_refs.get("tool_policy") if isinstance(context_refs.get("tool_policy"), dict) else {},
            "capability_contract": context_refs.get("capability_contract") if isinstance(context_refs.get("capability_contract"), dict) else {},
            "capability_binding": context_refs.get("capability_binding") if isinstance(context_refs.get("capability_binding"), dict) else {},
            "capability_snapshot_ref": context_refs.get("capability_snapshot_ref") if isinstance(context_refs.get("capability_snapshot_ref"), dict) else {},
            "profile_context_files": self._as_list(context_refs.get("profile_context_files")),
            "handoff_artifacts": handoff_artifacts,
            "profile_briefing_chars": len(profile_briefing),
            "active_skill_context_chars": self._as_int(context_refs.get("active_skill_context_chars")),
            "context_budget_policy": budget_policy,
        }
        self._refresh_context_budget(manifest)

    def _refresh_context_budget(self, manifest: Dict[str, Any]) -> None:
        injections = manifest.get("context_injections")
        if not isinstance(injections, dict):
            injections = {}
        current_budget = manifest.get("context_budget") if isinstance(manifest.get("context_budget"), dict) else {}
        active_skills = self._as_list(injections.get("active_skills"))
        required_tools = self._as_list(injections.get("required_tools"))
        profile_context_files = self._as_list(injections.get("profile_context_files"))
        local_rule_files = self._as_list(manifest.get("local_rule_files"))
        target_paths = self._as_list(manifest.get("target_paths"))
        profile_briefing_chars = self._as_int(injections.get("profile_briefing_chars"))
        active_skill_context_chars = self._as_int(injections.get("active_skill_context_chars"))
        local_rule_chars = self._as_int(current_budget.get("local_rule_chars"))
        estimated_static_chars = profile_briefing_chars + active_skill_context_chars + local_rule_chars
        policy = self._normalize_context_budget_policy(injections.get("context_budget_policy"))
        budget = {
            "active_skill_count": len(active_skills),
            "required_tool_count": len(required_tools),
            "profile_context_file_count": len(profile_context_files),
            "local_rule_file_count": len(local_rule_files),
            "target_path_count": len(target_paths),
            "profile_briefing_chars": profile_briefing_chars,
            "active_skill_context_chars": active_skill_context_chars,
            "local_rule_chars": local_rule_chars,
            "estimated_static_chars": estimated_static_chars,
            "policy": policy,
        }
        warnings = self._context_budget_warnings(budget, policy)
        budget["warnings"] = warnings
        budget["ok"] = len(warnings) == 0
        manifest["context_budget"] = budget

    def _estimate_local_rule_chars(
        self,
        workspace_root: Path,
        rel_paths: list[str],
        max_chars_per_file: int = 6000,
        max_total_chars: int = 24000,
    ) -> int:
        total_chars = 0
        for rel_path in self._as_list(rel_paths):
            rule_file = (workspace_root / rel_path).resolve()
            try:
                rule_file.relative_to(workspace_root)
            except ValueError:
                continue
            try:
                content = rule_file.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                continue
            if not content:
                continue
            content = self._strip_frontmatter(content)
            if len(content) > max_chars_per_file:
                content = content[:max_chars_per_file].rstrip() + "\n\n[truncated]"
            block = f"### Local Rule ({rel_path})\n\n{content}"
            if total_chars + len(block) > max_total_chars:
                total_chars += len("[additional local rules truncated]")
                break
            total_chars += len(block)
        return total_chars

    @staticmethod
    def _normalize_context_budget_policy(value: Any) -> dict[str, int]:
        if not isinstance(value, dict):
            return {}
        policy: dict[str, int] = {}
        for key, raw in value.items():
            try:
                parsed = int(raw)
            except (TypeError, ValueError):
                continue
            if parsed > 0:
                policy[str(key)] = parsed
        return policy

    @staticmethod
    def _context_budget_warnings(budget: Dict[str, Any], policy: dict[str, int]) -> list[dict[str, int | str]]:
        field_map = {
            "active_skill_count": "max_active_skills",
            "active_skill_context_chars": "max_active_skill_chars",
            "required_tool_count": "max_required_tools",
            "profile_context_file_count": "max_profile_context_files",
            "local_rule_file_count": "max_local_rule_files",
            "target_path_count": "max_target_paths",
            "estimated_static_chars": "max_static_chars",
        }
        warnings: list[dict[str, int | str]] = []
        for field, limit_field in field_map.items():
            limit = policy.get(limit_field)
            if not limit:
                continue
            actual = int(budget.get(field) or 0)
            if actual > limit:
                warnings.append({
                    "field": field,
                    "limit_field": limit_field,
                    "actual": actual,
                    "limit": limit,
                })
        return warnings

    def _load_target_local_rules(
        self,
        context_manifest: Dict[str, Any],
        max_chars_per_file: int = 6000,
        max_total_chars: int = 24000,
    ) -> str:
        try:
            workspace_root = Path(str(context_manifest.get("workspace_root") or "")).expanduser().resolve()
        except Exception:
            return ""
        if not workspace_root.exists() or not workspace_root.is_dir():
            return ""

        rule_files = [
            (workspace_root / rel_path).resolve()
            for rel_path in self._as_list(context_manifest.get("local_rule_files"))
        ]

        parts: list[str] = []
        total_chars = 0
        for rule_file in rule_files:
            try:
                rule_file.relative_to(workspace_root)
            except ValueError:
                continue
            try:
                content = rule_file.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                continue
            if not content:
                continue
            content = self._strip_frontmatter(content)
            if len(content) > max_chars_per_file:
                content = content[:max_chars_per_file].rstrip() + "\n\n[truncated]"
            rel_path = rule_file.relative_to(workspace_root)
            block = f"### Local Rule ({rel_path})\n\n{content}"
            if total_chars + len(block) > max_total_chars:
                parts.append("[additional local rules truncated]")
                break
            parts.append(block)
            total_chars += len(block)

        return "\n\n---\n\n".join(parts)

    def _resolve_target_dir(self, workspace_root: Path, value: str) -> Optional[Path]:
        if not value:
            return None
        try:
            path = Path(str(value)).expanduser()
            candidate = path.resolve() if path.is_absolute() else (workspace_root / path).resolve()
            candidate.relative_to(workspace_root)
        except Exception:
            return None

        if candidate.is_file():
            return candidate.parent
        if candidate.is_dir():
            return candidate

        target_dir = candidate.parent if candidate.suffix else candidate
        while not target_dir.exists() and target_dir != workspace_root:
            try:
                target_dir.relative_to(workspace_root)
            except ValueError:
                return None
            target_dir = target_dir.parent
        return target_dir if target_dir.exists() and target_dir.is_dir() else workspace_root

    def _directory_chain(self, workspace_root: Path, target_dir: Path) -> list[Path]:
        try:
            rel = target_dir.resolve().relative_to(workspace_root)
        except ValueError:
            return []
        chain = [workspace_root]
        current = workspace_root
        for part in rel.parts:
            current = current / part
            chain.append(current)
        return chain

    def _rule_files_for_directory(self, directory: Path) -> list[Path]:
        candidates = [
            directory / "CLAUDE.md",
            directory / "CLAUDE.local.md",
            directory / "AGENTS.md",
        ]
        rules_dir = directory / ".nanobot" / "rules"
        if rules_dir.is_dir():
            candidates.extend(sorted(rules_dir.glob("*.md")))
        return [path.resolve() for path in candidates if path.is_file()]

    @staticmethod
    def _strip_frontmatter(content: str) -> str:
        if content.startswith("---"):
            match = re.match(r"^---\n.*?\n---\n", content, re.DOTALL)
            if match:
                return content[match.end():].strip()
        return content

    @staticmethod
    def _as_list(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [value] if value else []
        if isinstance(value, list):
            return [str(item) for item in value if item]
        return [str(value)]

    @staticmethod
    def _as_int(value: Any) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0
