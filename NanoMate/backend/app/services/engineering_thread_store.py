import json
import os
import re
import time
from hashlib import sha256
from pathlib import Path
from typing import Any, Dict, Optional


class EngineeringThreadStore:
    """Persist lightweight NanoMate engineering task context per conversation."""

    def __init__(self, base_dir: Optional[str] = None):
        root = base_dir or os.environ.get("NANOMATE_AGENTOS_THREAD_DIR")
        self.base_dir = Path(root).expanduser() if root else Path.home() / ".nanobot" / "agentos" / "threads"
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def load(self, thread_id: str) -> Dict[str, Any]:
        path = self._path_for(thread_id)
        if not path.exists():
            return self._empty_thread(thread_id)

        try:
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = self._empty_thread(thread_id)

        data.setdefault("thread_id", thread_id)
        data.setdefault("history", [])
        return data

    def save(self, thread_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        now = time.time()
        current = dict(data)
        current["thread_id"] = thread_id
        current.setdefault("created_at", now)
        current["updated_at"] = now
        current.setdefault("history", [])

        path = self._path_for(thread_id)
        tmp_path = path.with_suffix(".tmp")
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump(current, f, ensure_ascii=False, indent=2)
        tmp_path.replace(path)
        return current

    def update(self, thread_id: str, **updates: Any) -> Dict[str, Any]:
        data = self.load(thread_id)
        data.update(updates)
        return self.save(thread_id, data)

    def append_event(self, thread_id: str, event: Dict[str, Any]) -> Dict[str, Any]:
        data = self.load(thread_id)
        history = data.setdefault("history", [])
        history.append({"timestamp": time.time(), **event})
        data["history"] = history[-50:]
        return self.save(thread_id, data)

    def _path_for(self, thread_id: str) -> Path:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", thread_id).strip("._")
        if not safe:
            safe = "thread"
        digest = sha256(thread_id.encode("utf-8")).hexdigest()[:10]
        return self.base_dir / f"{safe[:80]}_{digest}.json"

    @staticmethod
    def _empty_thread(thread_id: str) -> Dict[str, Any]:
        now = time.time()
        return {
            "thread_id": thread_id,
            "created_at": now,
            "updated_at": now,
            "history": [],
        }
