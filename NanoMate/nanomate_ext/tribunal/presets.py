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

import yaml
from pydantic import BaseModel, Field

from nanomate_ext import ensure_nanobot_on_path
from nanomate_ext.tribunal.schemas import (
    CriticSeatSpec,
    FramedBrief,
    HydratedRoutingConfig,
    PresetGroupSpec,
    TribunalConfig,
    VerdictReport,
    WaiverRuleSpec,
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
    """Named Tribunal preset template with scenario focus and hydrated config."""

    name: str
    title: str
    display_label: str = ""
    title_en: str = ""
    group_id: str = "engineering_ops"
    group_label: str = ""
    description: str = ""
    ui_hint: str = ""
    focus_areas: list[str] = Field(default_factory=list)
    blocker_redlines: list[str] = Field(default_factory=list)
    chair_framing_prompt: str = ""
    hydrated_routing: Optional[HydratedRoutingConfig] = None
    waiver_rules: list[WaiverRuleSpec] = Field(default_factory=list)
    critic_seats: list[CriticSeatSpec] = Field(default_factory=list)
    config: TribunalConfig


_SCENARIO_CATALOG_PATH = Path(__file__).resolve().with_name("scenario_templates.yaml")


def _build_preset_from_entry(
    name: str,
    raw: dict[str, Any],
    groups: dict[str, PresetGroupSpec],
) -> TribunalPreset:
    group_id = str(raw.get("group_id") or "engineering_ops")
    group_spec = groups.get(group_id)
    group_label = group_spec.group_label if group_spec else group_id
    display_label = str(raw.get("display_label") or raw.get("title") or name)
    title_en = str(raw.get("title_en") or raw.get("title") or display_label)
    title = str(raw.get("title") or title_en or display_label)
    ui_hint = str(raw.get("ui_hint") or "")
    chair_framing_prompt = str(raw.get("chair_framing_prompt") or "")
    focus_areas = [str(x) for x in (raw.get("focus_areas") or [])]
    blocker_redlines = [str(x) for x in (raw.get("blocker_redlines") or [])]

    raw_routing = raw.get("hydrated_routing")
    hydrated_routing = (
        HydratedRoutingConfig.model_validate(raw_routing)
        if isinstance(raw_routing, dict)
        else None
    )
    waiver_rules = [
        WaiverRuleSpec.model_validate(item)
        for item in (raw.get("waiver_rules") or [])
        if isinstance(item, dict)
    ]

    roster = raw.get("roster") or {}
    critic_specs = [
        CriticSeatSpec.model_validate(c)
        for c in (roster.get("critics") or [])
        if isinstance(c, dict)
    ]
    num_proposers = int(roster.get("proposers", roster.get("num_proposers", 2)))
    num_critics = int(roster.get("num_critics") or len(critic_specs) or 2)

    term = raw.get("termination") or {}
    enable_fast_path = bool(
        term.get("fast_path_short_circuit", term.get("enable_fast_path", True))
    )
    hitl_escalation = bool(
        term["hitl_escalation"]
        if "hitl_escalation" in term
        else term.get("escalation", False)
    )
    escalate_major = bool(term.get("escalate_to_hitl_on_any_open_major", False))

    cfg = TribunalConfig(
        preset=name,
        group_id=group_id,
        ui_hint=ui_hint,
        chair_framing_prompt=chair_framing_prompt,
        blocker_redlines=blocker_redlines,
        critic_seat_specs=critic_specs,
        hydrated_routing=hydrated_routing,
        waiver_rules=waiver_rules,
        num_proposers=num_proposers,
        num_critics=num_critics,
        max_rounds=int(term.get("max_rounds", 3)),
        max_cost_usd=float(term.get("max_cost_usd", 0.50)),
        max_tokens=int(term.get("max_tokens", 600000)),
        max_duration_sec=float(term.get("max_duration_sec", 360.0)),
        language=str(term.get("language", raw.get("language", "zh-CN")) or "zh-CN"),
        min_approval_ratio=float(term.get("min_approval_ratio", 0.75)),
        max_open_blockers=int(term.get("max_open_blockers", 0)),
        patience_rounds=int(term.get("patience_rounds", 2)),
        enable_fast_path=enable_fast_path,
        enable_steelman=bool(term.get("enable_steelman", True)),
        hitl_escalation=hitl_escalation,
        escalate_to_hitl_on_any_open_major=escalate_major,
    )
    return TribunalPreset(
        name=name,
        title=title,
        display_label=display_label,
        title_en=title_en,
        group_id=group_id,
        group_label=group_label,
        description=str(raw.get("description") or ""),
        ui_hint=ui_hint,
        focus_areas=focus_areas,
        blocker_redlines=blocker_redlines,
        chair_framing_prompt=chair_framing_prompt,
        hydrated_routing=hydrated_routing,
        waiver_rules=waiver_rules,
        critic_seats=critic_specs,
        config=cfg,
    )


def _load_scenario_catalog(
    yaml_path: Path = _SCENARIO_CATALOG_PATH,
) -> tuple[dict[str, PresetGroupSpec], dict[str, TribunalPreset]]:
    """Load preset groups and scenario templates from scenario_templates.yaml."""
    if not yaml_path.exists():
        raise FileNotFoundError(f"Missing scenario catalog YAML: {yaml_path}")
    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    groups: dict[str, PresetGroupSpec] = {}
    for gid, gval in (data.get("groups") or {}).items():
        if isinstance(gval, dict):
            payload = {"group_id": str(gval.get("group_id") or gid), **gval}
            spec = PresetGroupSpec.model_validate(payload)
            groups[spec.group_id] = spec

    presets: dict[str, TribunalPreset] = {}
    for name, tval in (data.get("templates") or {}).items():
        if isinstance(tval, dict):
            key = str(name).strip().lower()
            presets[key] = _build_preset_from_entry(key, tval, groups)
    return groups, presets


PRESET_GROUPS, PRESETS = _load_scenario_catalog()


def get_preset_spec(name: str = "default") -> TribunalPreset:
    """Return full TribunalPreset metadata and config; raises KeyError if unknown."""
    key = (name or "default").strip().lower()
    if key not in PRESETS:
        raise KeyError(f"Unknown Tribunal preset: {name!r}. Available: {list(PRESETS)}")
    return PRESETS[key]


def get_preset(name: str = "default") -> TribunalConfig:
    """Return a fresh copy of TribunalConfig for the named preset."""
    return get_preset_spec(name).config.model_copy(deep=True)


def list_preset_groups() -> list[dict[str, Any]]:
    """Return ordered list of Tribunal preset groups for API/UI consumption."""
    return [group.model_dump() for group in PRESET_GROUPS.values()]


def list_presets() -> list[dict[str, Any]]:
    """Return serializable list of all Tribunal presets for API/UI consumption."""
    return [
        {
            "name": preset.name,
            "title": preset.title,
            "display_label": preset.display_label,
            "title_en": preset.title_en,
            "group_id": preset.group_id,
            "group_label": preset.group_label,
            "description": preset.description,
            "ui_hint": preset.ui_hint,
            "focus_areas": list(preset.focus_areas),
            "blocker_redlines": list(preset.blocker_redlines),
            "chair_framing_prompt": preset.chair_framing_prompt,
            "hydrated_routing": (
                preset.hydrated_routing.model_dump() if preset.hydrated_routing else None
            ),
            "waiver_rules": [w.model_dump() for w in preset.waiver_rules],
            "critic_seats": [c.model_dump() for c in preset.critic_seats],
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
        topic = (report.topic or (brief.raw_topic if brief else "") or report.case_id).strip()
        topic_short = (topic[:240] + "…") if len(topic) > 240 else topic
        summary_parts = [
            f"Topic: {topic_short}",
            f"Outcome: {report.outcome.value}",
        ]
        if report.recommended_plan:
            summary_parts.append(f"Plan: {report.recommended_plan[:360]}")
        elif report.winning_proposal_summary:
            summary_parts.append(f"Plan: {report.winning_proposal_summary[:360]}")
        if report.residual_risks:
            risks_short = [str(r)[:140] for r in report.residual_risks[:4]]
            summary_parts.append(f"Risks: {'; '.join(risks_short)}")
        if report.dissenting_opinions:
            dissents_short = [str(d)[:120] for d in report.dissenting_opinions[:3]]
            summary_parts.append(f"Dissents: {'; '.join(dissents_short)}")

        archive_text = "\n".join(summary_parts)
        embedding, _ = self._embed(archive_text)
        metadata: dict[str, Any] = {
            "case_id": report.case_id,
            "topic": topic_short,
            "outcome": report.outcome.value,
            "stop_reason": report.stop_reason,
            "total_rounds": report.total_rounds,
            "total_cost_usd": report.total_cost_usd,
            "created_at": report.created_at,
            "residual_risks": [str(r)[:140] for r in report.residual_risks[:4]],
            "recommended_plan": report.recommended_plan[:360],
        }
        self.vector_db.add(archive_text, embedding, metadata=metadata)
        return {"text": archive_text, "metadata": metadata}

    def recall_precedents(
        self,
        topic: str,
        top_k: int = 3,
        min_score: float = 0.12,
    ) -> list[dict[str, Any]]:
        """Recall top-k relevant past VerdictReports in compact form for Stage 0 framing."""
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
            raw_topic = str(meta.get("topic") or "").strip()
            compact_topic = (raw_topic[:200] + "…") if len(raw_topic) > 200 else raw_topic
            raw_summary = str(hit.get("text") or "").strip()
            compact_summary = (raw_summary[:320] + "…") if len(raw_summary) > 320 else raw_summary
            raw_plan = str(meta.get("recommended_plan") or "").strip()
            compact_plan = (raw_plan[:260] + "…") if len(raw_plan) > 260 else raw_plan
            raw_risks = meta.get("residual_risks") if isinstance(meta.get("residual_risks"), list) else []
            compact_meta = {
                "case_id": str(meta.get("case_id") or ""),
                "outcome": str(meta.get("outcome") or ""),
                "stop_reason": str(meta.get("stop_reason") or "")[:120],
                "total_rounds": meta.get("total_rounds"),
                "total_cost_usd": meta.get("total_cost_usd"),
                "created_at": meta.get("created_at"),
                "recommended_plan": compact_plan,
                "residual_risks": [str(r)[:120] for r in raw_risks[:3]],
            }
            results.append(
                {
                    "case_id": compact_meta["case_id"],
                    "topic": compact_topic,
                    "outcome": compact_meta["outcome"],
                    "score": round(float(hit.get("score", 0.0)), 4),
                    "summary": compact_summary,
                    "metadata": compact_meta,
                }
            )
        return results
