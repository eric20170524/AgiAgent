import os
import sys
import hashlib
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
        
        # 2. Partial Project Context (Retrieve from VectorDB)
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
        
        # 3. Task Goal
        context_parts.append("# === TASK GOAL ===")
        context_parts.append(task_goal)
        context_parts.append("")

        # 4. Task Context details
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
