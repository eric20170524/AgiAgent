import os
import sys
import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional

# Add NanoMate search paths
base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../NanoMate"))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)
    sys.path.insert(0, os.path.join(base_dir, "nanobot_core"))

from packages.shared.models import WorkerTask, WorkerResult, TaskStatus
from packages.shared.context_broker import get_text_embedding, SimpleVectorDB

logger = logging.getLogger("DreamEngine")

class DreamEngine:
    """
    Background consolidation engine (Dream Engine).
    Reviews execution logs and artifacts after task completion,
    extracts long-term facts/rules into VectorDB & user profile,
    and compresses/archives the history log (preventing context window expansion).
    """
    def __init__(self, memory_dir: Optional[Path] = None):
        self.memory_dir = memory_dir or (Path.home() / ".nanobot" / "memory")
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        
        self.vector_db_file = self.memory_dir / "vectors.json"
        self.vector_db = SimpleVectorDB(self.vector_db_file)
        
        self.profile_file = self.memory_dir / "profile.json"
        self.history_file = self.memory_dir / "HISTORY.md"

    def read_profile(self) -> Dict[str, Any]:
        if self.profile_file.exists():
            try:
                return json.loads(self.profile_file.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def write_profile(self, profile: Dict[str, Any]):
        try:
            self.profile_file.write_text(json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            logger.error(f"Failed to write user profile: {e}")

    def append_history(self, entry: str):
        try:
            with open(self.history_file, "a", encoding="utf-8") as f:
                f.write(entry.rstrip() + "\n\n")
        except Exception as e:
            logger.error(f"Failed to append HISTORY.md: {e}")

    async def consolidate_task_run(
        self,
        task: WorkerTask,
        result: WorkerResult,
        provider: Any,
        model: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Queries LLM to summarize task execution logs, extracts learnings/facts/rules,
        persists them to vectors.json, appends a summary to HISTORY.md,
        and returns the consolidated data dictionary.
        """
        if not provider:
            logger.warning("LLM provider not provided; skipping dream consolidation.")
            return {"facts": [], "rules": [], "summary": "Skipped LLM consolidation."}

        system_prompt = (
            "You are the Antigravity Dream Engine (Memory Consolidation Agent).\n"
            "An execution task has completed (either SUCCESS or FAILED).\n"
            "Your job is to analyze the task, its goal, and the tail-end execution logs "
            "to extract permanent long-term lessons, facts, or habits/rules learned.\n\n"
            "Output must be a valid JSON object matching this schema:\n"
            "{\n"
            "  \"facts\": [\n"
            "    \"standalone permanent fact or lesson about the system, directories, commands, or environment\"\n"
            "  ],\n"
            "  \"rules\": [\n"
            "    \"strict future execution directive or habit learned from failures or guidelines\"\n"
            "  ],\n"
            "  \"summary\": \"a clean 2-3 sentence overview of what was accomplished or failed\"\n"
            "}\n"
            "Be highly selective. Return only the JSON object."
        )

        # Truncate logs if they are too long to prevent context overflow in the dream engine
        logs_preview = result.logs[-8000:] if len(result.logs) > 8000 else result.logs
        
        user_content = (
            f"Task ID: {task.task_id}\n"
            f"Status: {result.status.value}\n"
            f"Task Goal: {task.goal}\n"
            f"Task Constraints: {task.constraints}\n"
            f"Artifacts Created: {[art.id for art in result.artifacts]}\n"
            f"Error (if failed): {result.error or 'None'}\n\n"
            f"Tail-end Execution Logs:\n{logs_preview}\n"
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content}
        ]

        logger.info(f"Dream Engine reflecting on task {task.task_id}...")
        
        # Determine model
        target_model = model or getattr(provider, "default_model", None)
        
        try:
            # Query the LLM
            response = await provider.chat_with_retry(
                messages=messages,
                temperature=0.2,
                model=target_model
            )
            content = response.content or ""
            parsed = self._parse_json(content)
        except Exception as e:
            logger.error(f"Dream reflection LLM query failed: {e}")
            parsed = {
                "facts": [],
                "rules": [],
                "summary": f"Task finished with status {result.status.value}. Summary generation failed: {e}"
            }

        # Save facts & rules to VectorDB
        facts = parsed.get("facts", [])
        rules = parsed.get("rules", [])
        summary = parsed.get("summary", "No summary generated.")

        # Save facts/rules into SimpleVectorDB
        for fact in facts:
            logger.info(f"Indexing new fact: {fact}")
            emb = get_text_embedding(fact)
            self.vector_db.add(fact, emb, {"type": "fact", "task_id": task.task_id})

        for rule in rules:
            logger.info(f"Indexing new rule: {rule}")
            emb = get_text_embedding(rule)
            self.vector_db.add(rule, emb, {"type": "rule", "task_id": task.task_id})

        # Update profile with rules if applicable
        if rules:
            profile = self.read_profile()
            custom_rules = profile.setdefault("rules", {}).setdefault("custom_rules", [])
            for r in rules:
                if r not in custom_rules:
                    custom_rules.append(r)
            self.write_profile(profile)

        # Write HISTORY.md log entry
        import time
        ts = time.strftime("%Y-%m-%d %H:%M")
        history_entry = (
            f"[{ts}] TASK: {task.task_id} | STATUS: {result.status.value} | DURATION: {result.duration_ms:.1f}ms\n"
            f"Summary: {summary}\n"
        )
        if facts:
            history_entry += "Facts Extracted:\n" + "\n".join(f"- {f}" for f in facts) + "\n"
        if rules:
            history_entry += "Rules Extracted:\n" + "\n".join(f"- {r}" for r in rules) + "\n"
            
        self.append_history(history_entry)

        # Write knowledge_reflection.md log entry to workspace root docs directory
        try:
            workspace_root = os.path.abspath(os.path.join(base_dir, ".."))
            reflection_dir = Path(workspace_root) / "docs"
            reflection_dir.mkdir(parents=True, exist_ok=True)
            reflection_file = reflection_dir / "knowledge_reflection.md"
            
            entry_parts = [
                f"## Task Recovery & Execution Reflection: {task.task_id}",
                f"- **Date**: {ts}",
                f"- **Status**: {result.status.value}",
                f"- **Goal**: {task.goal.strip()}",
                f"- **Summary**: {summary}"
            ]
            if facts:
                entry_parts.append("- **Facts Learned**:")
                entry_parts.extend(f"  - {f}" for f in facts)
            if rules:
                entry_parts.append("- **Rules and Guidelines Enforced**:")
                entry_parts.extend(f"  - {r}" for r in rules)
            
            entry_parts.append("\n---\n")
            reflection_entry = "\n".join(entry_parts)
            
            existing_content = ""
            if reflection_file.exists():
                existing_content = reflection_file.read_text(encoding="utf-8")
                
            if not existing_content.strip():
                existing_content = "# Agent OS - Knowledge Reflection Log\n\nThis document accumulates facts, lessons learned, and guidelines enforced during task executions across runs.\n\n"
                
            new_content = existing_content + reflection_entry + "\n"
            reflection_file.write_text(new_content, encoding="utf-8")
            logger.info(f"Successfully updated knowledge_reflection.md at {reflection_file}")
        except Exception as e:
            logger.error(f"Failed to write knowledge_reflection.md: {e}")
        
        return parsed

    def _parse_json(self, content: str) -> Dict[str, Any]:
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
            # Fallback regex parsing or cleanup if malformed
            start = content.find("{")
            end = content.rfind("}")
            if start != -1 and end != -1:
                try:
                    return json.loads(content[start:end+1])
                except json.JSONDecodeError:
                    pass
            raise
