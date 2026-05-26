import json
from pathlib import Path
from typing import List, Dict, Any
import math

class SimpleVectorDB:
    """A lightweight, numpy-free vector database using pure Python for MVP."""
    def __init__(self, storage_file: Path):
        self.storage_file = storage_file
        self.data: List[Dict[str, Any]] = []
        self._load()

    def _load(self):
        if self.storage_file.exists():
            try:
                self.data = json.loads(self.storage_file.read_text(encoding="utf-8"))
            except Exception:
                self.data = []

    def _save(self):
        self.storage_file.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")

    def _cosine_similarity(self, v1: List[float], v2: List[float]) -> float:
        dot_product = sum(a * b for a, b in zip(v1, v2))
        norm_v1 = math.sqrt(sum(a * a for a in v1))
        norm_v2 = math.sqrt(sum(b * b for b in v2))
        if norm_v1 == 0 or norm_v2 == 0:
            return 0.0
        return dot_product / (norm_v1 * norm_v2)

    def add(self, text: str, embedding: List[float], metadata: Dict[str, Any] = None):
        """Add a new document with its embedding."""
        self.data.append({
            "text": text,
            "embedding": embedding,
            "metadata": metadata or {}
        })
        self._save()

    def search(self, query_embedding: List[float], top_k: int = 3, threshold: float = 0.7) -> List[Dict[str, Any]]:
        """Search for similar documents."""
        results = []
        for item in self.data:
            sim = self._cosine_similarity(query_embedding, item["embedding"])
            if sim >= threshold:
                results.append((sim, item))
        
        # Sort by similarity descending
        results.sort(key=lambda x: x[0], reverse=True)
        
        # Return top_k items without embeddings to save memory
        return [
            {
                "score": sim,
                "text": item["text"],
                "metadata": item["metadata"]
            }
            for sim, item in results[:top_k]
        ]
