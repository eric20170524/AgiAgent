"""Phase 3 Tribunal presets and SimpleVectorDB-backed PrecedentStore."""

from __future__ import annotations

import hashlib
import importlib.util
import math
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field

from nanomate_ext import ensure_nanobot_on_path
from nanomate_ext.tribunal.schemas import (
    FramedBrief,
    TribunalConfig,
    VerdictReport,
)


def _import_simple_vector_db() -> type:
    """Import SimpleVectorDB from nanobot_core without failing in minimal test envs."""
    ensure_nanobot_on_path()
    try:
        from nanobot.agent.vector_db import SimpleVectorDB

        return SimpleVectorDB
    except ImportError:
        vdb_path = (
            Path(__file__).resolve().parents[2]
            / "nanobot_core"
            / "nanobot"
            / "agent"
            / "vector_db.py"
        )
        if vdb_path.exists():
            spec = importlib.util.spec_from_file_location("_nanobot_vector_db", str(vdb_path))
            if spec is not None and spec.loader is not None:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod.SimpleVectorDB
        raise


SimpleVectorDB = _import_simple_vector_db()


class TribunalPreset(BaseModel):
    """Named Tribunal preset template with scenario focus and tuned config."""

    name: str
    title: str
    description: str
    focus_areas: list[str] = Field(default_factory=list)
    config: TribunalConfig


PRESETS: dict[str, TribunalPreset] = {
    "default": TribunalPreset(
        name="default",
        title="Standard Engineering Design Review",
        description="Balanced 1 Moderator + 2 Design Proposers + 2 Red-Team Critics for technical design tradeoffs.",
        focus_areas=[
            "Architecture & interface soundness",
            "Failure modes, security & operational risks",
            "Implementation complexity vs engineering ROI",
        ],
        config=TribunalConfig(
            preset="default",
            num_proposers=2,
            num_critics=2,
            max_rounds=3,
            max_cost_usd=0.50,
            max_tokens=80000,
            max_duration_sec=180.0,
            min_approval_ratio=0.75,
            max_open_blockers=0,
            patience_rounds=2,
            enable_fast_path=True,
            enable_steelman=True,
        ),
    ),
    "architecture_review": TribunalPreset(
        name="architecture_review",
        title="Architecture & Refactoring Review",
        description="Deep architectural review prioritizing module boundaries, migration safety, and failure isolation.",
        focus_areas=[
            "Module coupling and API contracts",
            "Backward compatibility and rollback path",
            "Concurrency, failure isolation, and observability",
        ],
        config=TribunalConfig(
            preset="architecture_review",
            num_proposers=2,
            num_critics=2,
            max_rounds=4,
            max_cost_usd=0.80,
            max_tokens=120000,
            max_duration_sec=240.0,
            min_approval_ratio=0.75,
            max_open_blockers=0,
            patience_rounds=2,
            enable_fast_path=True,
            enable_steelman=True,
        ),
    ),
    "high_risk_ops": TribunalPreset(
        name="high_risk_ops",
        title="High-Risk Change & Ops Gate",
        description="Strict red-team gate (1 Proposer vs 3 Critics) requiring unanimous sign-off before execution.",
        focus_areas=[
            "Blast radius and destructive side effects",
            "Credential/privacy boundaries and permissions",
            "Deterministic rollback and recovery plan",
        ],
        config=TribunalConfig(
            preset="high_risk_ops",
            num_proposers=1,
            num_critics=3,
            max_rounds=2,
            max_cost_usd=0.40,
            max_tokens=60000,
            max_duration_sec=120.0,
            min_approval_ratio=1.0,
            max_open_blockers=0,
            patience_rounds=2,
            enable_fast_path=False,
            enable_steelman=True,
            hitl_escalation=True,
        ),
    ),
    "tech_selection": TribunalPreset(
        name="tech_selection",
        title="Technology Selection & Tradeoff Review",
        description="Multi-option comparison (3 Proposers vs 2 Critics) evaluating long-term engineering tradeoffs.",
        focus_areas=[
            "Ecosystem maturity and maintenance burden",
            "Performance, scalability, and TCO",
            "Vendor lock-in and migration cost",
        ],
        config=TribunalConfig(
            preset="tech_selection",
            num_proposers=3,
            num_critics=2,
            max_rounds=3,
            max_cost_usd=0.70,
            max_tokens=100000,
            max_duration_sec=200.0,
            min_approval_ratio=0.75,
            max_open_blockers=0,
            patience_rounds=2,
            enable_fast_path=True,
            enable_steelman=True,
        ),
    ),
}


def get_preset_spec(name: str = "default") -> TribunalPreset:
    """Return full TribunalPreset metadata and config; raises KeyError if unknown."""
    key = (name or "default").strip().lower()
    if key not in PRESETS:
        raise KeyError(f"Unknown Tribunal preset: {name!r}. Available: {list(PRESETS)}")
    return PRESETS[key]


def get_preset(name: str = "default") -> TribunalConfig:
    """Return a fresh copy of TribunalConfig for the named preset."""
    return get_preset_spec(name).config.model_copy(deep=True)


def list_presets() -> list[dict[str, Any]]:
    """Return serializable list of all Tribunal presets for API/UI consumption."""
    return [
        {
            "name": preset.name,
            "title": preset.title,
            "description": preset.description,
            "focus_areas": list(preset.focus_areas),
            "config": preset.config.model_dump(),
        }
        for preset in PRESETS.values()
    ]


_WORD_OR_CJK_RE = re.compile(r"[\u4e00-\u9fff]|[a-z0-9_]{2,}")


def local_hash_embedding(text: str, dims: int = 256) -> list[float]:
    """Compute a deterministic L2-normalized local feature vector (offline fallback)."""
    vec = [0.0] * dims
    lowered = (text or "").lower().strip()
    if not lowered:
        return vec

    tokens = _WORD_OR_CJK_RE.findall(lowered)
    features: list[tuple[str, float]] = []
    for tok in tokens:
        features.append((f"w:{tok}", 2.0))
        if len(tok) >= 3 and tok.isascii():
            for i in range(len(tok) - 2):
                features.append((f"tri:{tok[i:i+3]}", 1.0))

    cjk_chars = re.findall(r"[\u4e00-\u9fff]", lowered)
    for i in range(len(cjk_chars) - 1):
        features.append((f"cjk2:{cjk_chars[i]}{cjk_chars[i+1]}", 1.5))

    if not features:
        features.append((f"raw:{lowered}", 1.0))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "little")
        idx = val % dims
        sign = 1.0 if ((val >> 8) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


class PrecedentStore:
    """Persistent Tribunal precedent archive reusing nanobot's SimpleVectorDB."""

    def __init__(
        self,
        base_dir: Optional[Path | str] = None,
        storage_file: Optional[Path | str] = None,
        embed_fn: Optional[Callable[[str], list[float]]] = None,
    ) -> None:
        if storage_file is not None:
            self.storage_file = Path(storage_file).expanduser().resolve()
        else:
            if base_dir is not None:
                root = Path(base_dir).expanduser().resolve()
            else:
                env_dir = os.environ.get("NANOMATE_TRIBUNAL_DIR", "").strip()
                root = (
                    Path(env_dir).expanduser().resolve()
                    if env_dir
                    else Path("~/.nanobot/workspace/tribunals").expanduser()
                )
            self.storage_file = root / "precedents.json"
        self.storage_file.parent.mkdir(parents=True, exist_ok=True)
        self._embed_fn = embed_fn
        self.vector_db = SimpleVectorDB(self.storage_file)

    def _embed(self, text: str) -> tuple[list[float], bool]:
        if self._embed_fn is not None:
            try:
                emb = self._embed_fn(text)
                if isinstance(emb, list) and emb and all(isinstance(x, (int, float)) for x in emb):
                    return [float(x) for x in emb], False
            except Exception:
                pass
        return local_hash_embedding(text), True

    def archive_verdict(
        self,
        report: VerdictReport,
        brief: Optional[FramedBrief] = None,
    ) -> dict[str, Any]:
        """Vectorize and persist a finalized VerdictReport for future Stage 0 recall."""
        topic = report.topic or (brief.raw_topic if brief else "") or report.case_id
        summary_parts = [
            f"Topic: {topic}",
            f"Outcome: {report.outcome.value}",
        ]
        if report.recommended_plan:
            summary_parts.append(f"Plan: {report.recommended_plan[:500]}")
        elif report.winning_proposal_summary:
            summary_parts.append(f"Plan: {report.winning_proposal_summary[:500]}")
        if report.residual_risks:
            summary_parts.append(f"Risks: {'; '.join(report.residual_risks[:5])}")
        if report.dissenting_opinions:
            summary_parts.append(f"Dissents: {'; '.join(report.dissenting_opinions[:3])}")

        archive_text = "\n".join(summary_parts)
        embedding, _ = self._embed(archive_text)
        metadata: dict[str, Any] = {
            "case_id": report.case_id,
            "topic": topic,
            "outcome": report.outcome.value,
            "stop_reason": report.stop_reason,
            "total_rounds": report.total_rounds,
            "total_cost_usd": report.total_cost_usd,
            "created_at": report.created_at,
            "residual_risks": list(report.residual_risks),
            "recommended_plan": report.recommended_plan[:500],
        }
        self.vector_db.add(archive_text, embedding, metadata=metadata)
        return {"text": archive_text, "metadata": metadata}

    def recall_precedents(
        self,
        topic: str,
        top_k: int = 3,
        min_score: float = 0.12,
    ) -> list[dict[str, Any]]:
        """Recall top-k relevant past VerdictReports for Stage 0 framing."""
        if not topic or not self.vector_db.data:
            return []
        query_emb, used_local = self._embed(topic)
        effective_threshold = min_score if used_local else max(min_score, 0.35)
        raw_hits = self.vector_db.search(
            query_emb,
            top_k=max(1, top_k),
            threshold=effective_threshold,
        )
        results: list[dict[str, Any]] = []
        for hit in raw_hits:
            meta = hit.get("metadata") or {}
            results.append(
                {
                    "case_id": meta.get("case_id", ""),
                    "topic": meta.get("topic", ""),
                    "outcome": meta.get("outcome", ""),
                    "score": round(float(hit.get("score", 0.0)), 4),
                    "summary": hit.get("text", ""),
                    "metadata": meta,
                }
            )
        return results
