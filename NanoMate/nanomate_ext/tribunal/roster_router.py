"""Heterogeneous cross-family seat allocator and identity anonymizer for Tribunal."""

from __future__ import annotations

import json
import random
import re
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional

from pydantic import BaseModel, Field

from nanomate_ext import ensure_nanobot_on_path
from nanomate_ext.tribunal.cli_providers import discover_local_cli_providers
from nanomate_ext.tribunal.sandbox_guard import READONLY_TOOL_WHITELIST
from nanomate_ext.tribunal.schemas import (
    ProposalSubmission,
    SeatAssignment,
    SeatModelSpec,
    SeatRole,
    TribunalConfig,
)

_LOGICAL_TOOL_ALIASES: dict[str, list[str]] = {
    "DOC_READER": ["read_file", "list_dir", "glob_files"],
    "CODE_SEARCH": ["grep_search", "read_file", "glob_files"],
    "FORMULA_CHECKER": ["read_file", "grep_search"],
    "WEB_SEARCH": ["web_search", "web_fetch"],
}


def _map_tool_aliases(tools: Sequence[str]) -> list[str]:
    """Expand logical tool aliases to deduplicated read-only whitelisted tool names."""
    resolved: list[str] = []
    seen: set[str] = set()
    for raw in tools or ():
        token = str(raw or "").strip()
        if not token:
            continue
        upper = token.upper()
        if upper in _LOGICAL_TOOL_ALIASES:
            candidates = _LOGICAL_TOOL_ALIASES[upper]
        elif token in READONLY_TOOL_WHITELIST:
            candidates = [token]
        elif token.lower() in READONLY_TOOL_WHITELIST:
            candidates = [token.lower()]
        else:
            continue
        for name in candidates:
            if name in READONLY_TOOL_WHITELIST and name not in seen:
                seen.add(name)
                resolved.append(name)
    return resolved

ensure_nanobot_on_path()

from nanobot.providers.registry import PROVIDERS, find_by_model, find_by_name  # noqa: E402

MODEL_FAMILIES: tuple[str, ...] = (
    "anthropic",
    "google",
    "openai",
    "deepseek",
    "xai",
    "qwen",
    "zhipu",
    "moonshot",
    "mistral",
    "other",
)

DEFAULT_PROVIDER_MODELS: dict[str, str] = {
    "anthropic": "claude-sonnet-4-5",
    "openai": "gpt-4.1",
    "gemini": "gemini/gemini-2.5-pro",
    "deepseek": "deepseek/deepseek-chat",
    "dashscope": "dashscope/qwen-max",
    "zhipu": "zai/glm-4-plus",
    "moonshot": "moonshot/kimi-k2.5",
    "mistral": "mistral/mistral-large-latest",
    "openrouter": "openrouter/anthropic/claude-sonnet-4-5",
    "aihubmix": "openai/claude-sonnet-4-5",
    "siliconflow": "deepseek-ai/DeepSeek-V3",
    "volcengine": "deepseek-v3-250324",
    "volcengine_coding_plan": "deepseek-v3",
    "byteplus": "deepseek-v3",
    "byteplus_coding_plan": "deepseek-v3",
    "minimax": "minimax/MiniMax-M2.1",
    "groq": "groq/llama-3.3-70b-versatile",
    "vertexai": "vertex_ai/gemini-2.5-pro",
    "azure_openai": "gpt-4.1",
    "openai_codex": "openai-codex/gpt-5",
    "github_copilot": "github_copilot/gpt-4.1",
    "vllm": "hosted_vllm/default",
    "ollama": "ollama_chat/llama3.2",
    "ovms": "ovms-default",
    "custom": "custom-default",
    "agy": "gemini-4-neon-high",
    "cursor": "auto",
}

_PROVIDER_TO_FAMILY: dict[str, str] = {
    "anthropic": "anthropic",
    "gemini": "google",
    "vertexai": "google",
    "openai": "openai",
    "azure_openai": "openai",
    "openai_codex": "openai",
    "deepseek": "deepseek",
    "dashscope": "qwen",
    "zhipu": "zhipu",
    "moonshot": "moonshot",
    "mistral": "mistral",
}

_FAMILY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("anthropic", ("anthropic", "claude")),
    ("google", ("gemini", "google", "vertex", "palm")),
    ("deepseek", ("deepseek",)),
    ("xai", ("xai", "x-ai", "grok")),
    ("qwen", ("qwen", "dashscope", "qwq")),
    ("zhipu", ("zhipu", "glm", "zai")),
    ("moonshot", ("moonshot", "kimi")),
    ("mistral", ("mistral", "mixtral", "codestral", "pixtral")),
    ("openai", ("openai", "chatgpt", "azure_openai", "openai_codex")),
)

_OPENAI_MODEL_RE = re.compile(r"(?:^|/)(?:gpt[-_]|o[134](?:$|[-_]))")

_CHAIR_FAMILY_PREFERENCE: tuple[str, ...] = (
    "anthropic",
    "google",
    "openai",
    "deepseek",
    "qwen",
    "xai",
    "zhipu",
    "moonshot",
    "mistral",
    "other",
)


class RosterAllocation(BaseModel):
    """Output of heterogeneous seat allocation with audit metadata."""

    seats: list[SeatAssignment] = Field(default_factory=list)
    audit_notes: list[str] = Field(default_factory=list)
    distinct_families: list[str] = Field(default_factory=list)
    degraded: bool = False


def detect_model_family(
    provider_name: Optional[str] = None,
    model: Optional[str] = None,
) -> str:
    """Map provider name and model identifier to a canonical Tribunal model family."""
    model_str = (model or "").strip().lower()
    prov_str = (provider_name or "").strip().lower().replace("-", "_")

    # Inspect explicit model name first so gateways (OpenRouter, SiliconFlow, etc.)
    # inherit the underlying model's true family.
    if model_str:
        for family, keywords in _FAMILY_RULES:
            if any(kw in model_str for kw in keywords):
                return family
        if _OPENAI_MODEL_RE.search(model_str):
            return "openai"

    if prov_str:
        if prov_str in _PROVIDER_TO_FAMILY:
            return _PROVIDER_TO_FAMILY[prov_str]
        spec = find_by_name(prov_str)
        if spec and spec.name in _PROVIDER_TO_FAMILY:
            return _PROVIDER_TO_FAMILY[spec.name]
        for family, keywords in _FAMILY_RULES:
            if any(kw in prov_str for kw in keywords):
                return family

    if model_str:
        matched = find_by_model(model_str)
        if matched and matched.name in _PROVIDER_TO_FAMILY:
            return _PROVIDER_TO_FAMILY[matched.name]

    return "other"


def _load_config_safe(config_path: Optional[Path] = None) -> Any:
    """Load nanobot Config via nanobot.config.loader, with JSON fallback if minimal env."""
    try:
        from nanobot.config.loader import load_config

        return load_config(config_path)
    except ImportError:
        target = config_path or (Path.home() / ".nanobot" / "config.json")
        raw: dict[str, Any] = {}
        if target.exists():
            try:
                raw = json.loads(target.read_text(encoding="utf-8"))
            except Exception:
                raw = {}

        providers_raw = raw.get("providers", {}) if isinstance(raw, dict) else {}
        providers_ns = SimpleNamespace()
        for spec in PROVIDERS:
            entry = providers_raw.get(spec.name) or providers_raw.get(
                spec.name.replace("_", "-")
            )
            if not isinstance(entry, dict):
                entry = {}
            setattr(
                providers_ns,
                spec.name,
                SimpleNamespace(
                    api_key=entry.get("apiKey") or entry.get("api_key") or "",
                    api_base=entry.get("apiBase") or entry.get("api_base"),
                    model=entry.get("model"),
                    extra_headers=entry.get("extraHeaders") or entry.get("extra_headers"),
                ),
            )
        defaults_raw = (raw.get("agents") or {}).get("defaults", {}) if isinstance(raw, dict) else {}
        defaults_ns = SimpleNamespace(
            model=defaults_raw.get("model") or "anthropic/claude-opus-4-5",
            provider=defaults_raw.get("provider") or "auto",
            workspace=defaults_raw.get("workspace") or "~/.nanobot/workspace",
        )
        return SimpleNamespace(
            providers=providers_ns,
            agents=SimpleNamespace(defaults=defaults_ns),
        )


def _get_provider_entry(providers_obj: Any, name: str) -> Any:
    if isinstance(providers_obj, dict):
        return providers_obj.get(name)
    return getattr(providers_obj, name, None)


def _entry_field(entry: Any, key: str, default: Any = None) -> Any:
    if entry is None:
        return default
    if isinstance(entry, dict):
        return entry.get(key, default)
    return getattr(entry, key, default)


def discover_configured_providers(
    config: Any = None,
    config_path: Optional[Path] = None,
    *,
    include_local_cli: bool = True,
) -> list[dict[str, Any]]:
    """Discover configured LLM provider candidates plus local CLI providers (`agy`, `cursor`)."""
    cfg = config if config is not None else _load_config_safe(config_path)
    providers_obj = getattr(cfg, "providers", None)
    defaults = getattr(getattr(cfg, "agents", None), "defaults", None)
    default_model = getattr(defaults, "model", None) if defaults else None

    candidates: list[dict[str, Any]] = []
    if providers_obj is not None:
        for spec in PROVIDERS:
            entry = _get_provider_entry(providers_obj, spec.name)
            if entry is None:
                continue
            api_key = (_entry_field(entry, "api_key", "") or "").strip()
            api_base = (_entry_field(entry, "api_base", "") or "").strip()
            explicit_model = (_entry_field(entry, "model", "") or "").strip()

            is_configured = bool(api_key) or (spec.is_local and bool(api_base))
            if not is_configured and spec.is_oauth and explicit_model:
                is_configured = True
            if not is_configured:
                continue

            model = explicit_model or DEFAULT_PROVIDER_MODELS.get(spec.name) or default_model or spec.name
            if spec.is_gateway and not explicit_model and default_model:
                model = default_model
            suggested = DEFAULT_PROVIDER_MODELS.get(spec.name)
            avail_models = list(dict.fromkeys(m for m in (model, suggested) if m))
            candidates.append(
                {
                    "provider_name": spec.name,
                    "display_name": spec.label,
                    "model": model,
                    "available_models": avail_models,
                    "family": detect_model_family(spec.name, model),
                    "is_gateway": spec.is_gateway,
                    "is_local": spec.is_local,
                    "is_cli": False,
                    "available": True,
                    "headless_ready": True,
                    "cli_path": None,
                    "api_base": api_base or spec.default_api_base or None,
                    "status_detail": "API 已配置",
                    "install_hint": None,
                }
            )

    if include_local_cli:
        seen_names = {c["provider_name"] for c in candidates}
        for cli_item in discover_local_cli_providers():
            if cli_item["provider_name"] not in seen_names:
                candidates.append(cli_item)

    return candidates


def _build_fallback_chain(
    primary: dict[str, Any],
    pool: Sequence[dict[str, Any]],
) -> list[dict[str, str]]:
    """Order fallback candidates: distinct providers/families first, then remaining."""
    others = [
        c
        for c in pool
        if (c["provider_name"], c["model"]) != (primary["provider_name"], primary["model"])
    ]
    diff_family = [c for c in others if c["family"] != primary["family"]]
    same_family = [c for c in others if c["family"] == primary["family"]]
    ordered = diff_family + same_family
    return [
        {
            "provider_name": str(c["provider_name"]),
            "model": str(c["model"]),
            "family": str(c["family"]),
        }
        for c in ordered
    ]


class RosterRouter:
    """Allocates Tribunal seats across distinct model families with fallback chains."""

    def __init__(
        self,
        config: Any = None,
        config_path: Optional[Path] = None,
    ) -> None:
        self._config = config
        self._config_path = config_path

    def discover_providers(self) -> list[dict[str, Any]]:
        """Return configured provider candidates from NanoMate configuration."""
        return discover_configured_providers(self._config, self._config_path)

    def allocate(
        self,
        tribunal_config: Optional[TribunalConfig] = None,
        candidates: Optional[Sequence[dict[str, Any]]] = None,
    ) -> RosterAllocation:
        """Allocate Chair + Proposers + Critics enforcing overrides & One Seat Per Family."""
        tcfg = tribunal_config or TribunalConfig()
        raw_pool: list[dict[str, Any]] = [
            {
                **dict(item),
                "family": item.get("family")
                or detect_model_family(item.get("provider_name"), item.get("model")),
            }
            for item in (candidates if candidates is not None else self.discover_providers())
        ]
        pool: list[dict[str, Any]] = [
            item
            for item in raw_pool
            if item.get("available", True) and item.get("headless_ready", True)
        ]

        audit_notes: list[str] = []
        if not pool:
            cfg = self._config if self._config is not None else _load_config_safe(self._config_path)
            defaults = getattr(getattr(cfg, "agents", None), "defaults", None)
            fallback_model = (getattr(defaults, "model", None) if defaults else None) or "anthropic/claude-sonnet-4-5"
            spec = find_by_model(fallback_model)
            fallback_prov = spec.name if spec else "default"
            pool = [
                {
                    "provider_name": fallback_prov,
                    "display_name": fallback_prov,
                    "model": fallback_model,
                    "family": detect_model_family(fallback_prov, fallback_model),
                    "is_gateway": False,
                    "is_local": False,
                }
            ]
            audit_notes.append(
                f"NO_CONFIGURED_PROVIDERS: Falling back to default model '{fallback_model}'."
            )

        distinct_pool_families = list(dict.fromkeys(c["family"] for c in pool))
        total_seats = 1 + tcfg.num_proposers + tcfg.num_critics
        degraded = len(distinct_pool_families) < total_seats
        if degraded and not tcfg.role_overrides and not tcfg.seat_overrides:
            audit_notes.append(
                f"DEGRADED_HETEROGENEITY: Configured {len(distinct_pool_families)} distinct "
                f"family(s) ({', '.join(distinct_pool_families)}) for {total_seats} seats; "
                "cross-side separation prioritized."
            )

        used_families: set[str] = set()
        used_providers: set[tuple[str, str]] = set()

        def _resolve_override(seat_id: str, role: SeatRole) -> Optional[SeatModelSpec]:
            if seat_id in tcfg.seat_overrides:
                return tcfg.seat_overrides[seat_id]
            role_key = role.value.lower()
            if role_key in tcfg.role_overrides:
                return tcfg.role_overrides[role_key]
            return None

        def _make_overridden_candidate(seat_id: str, spec_ov: SeatModelSpec) -> dict[str, Any]:
            prov = (spec_ov.provider_name or "").strip()
            mod = (spec_ov.model or "").strip() or DEFAULT_PROVIDER_MODELS.get(prov, "default")
            fam = spec_ov.family or detect_model_family(prov, mod)
            audit_notes.append(f"EXPLICIT_SEAT_OVERRIDE: {seat_id} -> {prov}/{mod} ({fam})")
            return {"provider_name": prov, "model": mod, "family": fam}

        def _pick_candidate(
            avoid_families: set[str],
            prefer_families: Sequence[str] = (),
        ) -> dict[str, Any]:
            for fam in prefer_families:
                for c in pool:
                    key = (c["provider_name"], c["model"])
                    if c["family"] == fam and fam not in avoid_families and key not in used_providers:
                        return c
            for c in pool:
                key = (c["provider_name"], c["model"])
                if c["family"] not in avoid_families and key not in used_providers:
                    return c
            for c in pool:
                if c["family"] not in avoid_families:
                    return c
            for c in pool:
                key = (c["provider_name"], c["model"])
                if key not in used_providers:
                    return c
            return pool[0]

        seats: list[SeatAssignment] = []
        overridden_seat_ids: set[str] = set()

        # 1. Chair
        chair_ov = _resolve_override("chair", SeatRole.CHAIR)
        if chair_ov is not None:
            overridden_seat_ids.add("chair")
        chair_cand = (
            _make_overridden_candidate("chair", chair_ov)
            if chair_ov is not None
            else _pick_candidate(set(), prefer_families=_CHAIR_FAMILY_PREFERENCE)
        )
        used_families.add(chair_cand["family"])
        used_providers.add((chair_cand["provider_name"], chair_cand["model"]))
        seats.append(
            SeatAssignment(
                seat_id="chair",
                role=SeatRole.CHAIR,
                provider_name=str(chair_cand["provider_name"]),
                model=str(chair_cand["model"]),
                family=str(chair_cand["family"]),
                fallback_chain=_build_fallback_chain(chair_cand, pool),
                weight=float(tcfg.seat_weights.get("chair", 1.0)),
            )
        )

        proposer_families: set[str] = set()
        critic_families: set[str] = set()

        for idx in range(1, tcfg.num_proposers + 1):
            seat_id = f"proposer_{idx}"
            prop_ov = _resolve_override(seat_id, SeatRole.PROPOSER)
            if prop_ov is not None:
                overridden_seat_ids.add(seat_id)
                cand = _make_overridden_candidate(seat_id, prop_ov)
            else:
                cand = _pick_candidate(used_families)
                if cand["family"] in used_families:
                    cand = _pick_candidate(proposer_families)
            used_families.add(cand["family"])
            proposer_families.add(cand["family"])
            used_providers.add((cand["provider_name"], cand["model"]))
            seats.append(
                SeatAssignment(
                    seat_id=seat_id,
                    role=SeatRole.PROPOSER,
                    provider_name=str(cand["provider_name"]),
                    model=str(cand["model"]),
                    family=str(cand["family"]),
                    fallback_chain=_build_fallback_chain(cand, pool),
                    weight=float(tcfg.seat_weights.get(seat_id, 1.0)),
                )
            )

        for idx in range(1, tcfg.num_critics + 1):
            seat_id = f"critic_{idx}"
            crit_ov = _resolve_override(seat_id, SeatRole.CRITIC)
            if crit_ov is not None:
                overridden_seat_ids.add(seat_id)
                cand = _make_overridden_candidate(seat_id, crit_ov)
            else:
                cand = _pick_candidate(used_families)
                if cand["family"] in used_families:
                    cand = _pick_candidate(proposer_families | critic_families)
                if cand["family"] in proposer_families:
                    cand = _pick_candidate(proposer_families)
            used_families.add(cand["family"])
            critic_families.add(cand["family"])
            used_providers.add((cand["provider_name"], cand["model"]))
            seat_spec = (
                tcfg.critic_seat_specs[idx - 1]
                if idx - 1 < len(tcfg.critic_seat_specs)
                else None
            )
            seats.append(
                SeatAssignment(
                    seat_id=seat_id,
                    role=SeatRole.CRITIC,
                    provider_name=str(cand["provider_name"]),
                    model=str(cand["model"]),
                    family=str(cand["family"]),
                    fallback_chain=_build_fallback_chain(cand, pool),
                    weight=float(tcfg.seat_weights.get(seat_id, 1.0)),
                    persona=(seat_spec.persona or seat_spec.label or None) if seat_spec else None,
                    assigned_tier=seat_spec.assigned_tier if seat_spec else None,
                    allowed_tools=_map_tool_aliases(seat_spec.tools) if seat_spec else [],
                )
            )

        # When explicit seat/role overrides are provided, restrict overridden seats'
        # fallback chains strictly to providers present in the allocated roster so
        # excluded/unselected providers (e.g. DeepSeek) are never silently pulled in.
        if overridden_seat_ids:
            allowed_providers = {s.provider_name.strip().lower() for s in seats}
            scoped_pool: list[dict[str, Any]] = []
            seen_pairs: set[tuple[str, str]] = set()
            for s in seats:
                pair = (s.provider_name, s.model)
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    scoped_pool.append(
                        {
                            "provider_name": s.provider_name,
                            "model": s.model,
                            "family": s.family,
                        }
                    )
            if len(overridden_seat_ids) < len(seats):
                for item in pool:
                    prov = str(item.get("provider_name") or "").strip()
                    mod = str(item.get("model") or "").strip()
                    if prov.lower() in allowed_providers and (prov, mod) not in seen_pairs:
                        seen_pairs.add((prov, mod))
                        scoped_pool.append(
                            {
                                "provider_name": prov,
                                "model": mod,
                                "family": str(item.get("family") or detect_model_family(prov, mod)),
                            }
                        )
            for seat in seats:
                if seat.seat_id in overridden_seat_ids:
                    primary = {
                        "provider_name": seat.provider_name,
                        "model": seat.model,
                        "family": seat.family,
                    }
                    seat.fallback_chain = _build_fallback_chain(primary, scoped_pool)

        return RosterAllocation(
            seats=seats,
            audit_notes=audit_notes,
            distinct_families=list(dict.fromkeys(s.family for s in seats)),
            degraded=degraded,
        )


def allocate_roster(
    config: Any = None,
    tribunal_config: Optional[TribunalConfig] = None,
    candidates: Optional[Sequence[dict[str, Any]]] = None,
    config_path: Optional[Path] = None,
) -> RosterAllocation:
    """Convenience wrapper around RosterRouter.allocate."""
    return RosterRouter(config=config, config_path=config_path).allocate(
        tribunal_config=tribunal_config,
        candidates=candidates,
    )


def _anon_label(index: int) -> str:
    """Convert 0-based index into 'Proposal #A', 'Proposal #B', ..., 'Proposal #AA'."""
    letters = []
    n = index
    while True:
        letters.append(chr(ord("A") + (n % 26)))
        n = n // 26 - 1
        if n < 0:
            break
    return f"Proposal #{''.join(reversed(letters))}"


def anonymize_proposals(
    proposals: Sequence[ProposalSubmission],
    rng: Optional[random.Random] = None,
) -> tuple[list[ProposalSubmission], dict[str, str]]:
    """Shuffle proposals and assign blind labels Proposal #A, #B, ..."""
    indexed = list(proposals)
    shuffler = rng or random.Random()
    shuffler.shuffle(indexed)

    anonymized: list[ProposalSubmission] = []
    anon_map: dict[str, str] = {}
    for idx, prop in enumerate(indexed):
        label = _anon_label(idx)
        anon_map[label] = prop.seat_id
        anonymized.append(prop.model_copy(update={"anon_id": label}))
    return anonymized, anon_map


def to_blind_proposals_view(proposals: Sequence[ProposalSubmission]) -> list[dict[str, Any]]:
    """Return critic-facing proposal dicts with real seat/provider identifiers stripped."""
    return [
        {
            "anon_id": p.anon_id or p.proposal_id or "Proposal #?",
            "round_num": p.round_num,
            "title": p.title,
            "content": p.content,
            "patch_notes": p.patch_notes,
            "word_count": p.word_count,
        }
        for p in proposals
    ]


def reveal_identities(
    anon_map: dict[str, str],
    roster: Sequence[SeatAssignment],
) -> dict[str, dict[str, Any]]:
    """Reveal real seat, provider, model, and family for each anonymized proposal."""
    by_seat = {seat.seat_id: seat for seat in roster}
    revealed: dict[str, dict[str, Any]] = {}
    for anon_id, seat_id in anon_map.items():
        seat = by_seat.get(seat_id)
        if seat is not None:
            revealed[anon_id] = {
                "seat_id": seat.seat_id,
                "role": seat.role.value,
                "provider_name": seat.provider_name,
                "model": seat.model,
                "family": seat.family,
                "state": seat.state.value,
            }
        else:
            revealed[anon_id] = {
                "seat_id": seat_id,
                "role": SeatRole.PROPOSER.value,
                "provider_name": "unknown",
                "model": "unknown",
                "family": "other",
            }
    return revealed
