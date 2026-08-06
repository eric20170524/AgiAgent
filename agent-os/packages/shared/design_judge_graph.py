"""
LangGraph: Parallel Design Proposals + LLM-as-Judge.

Flow (Map-Reduce):
  START --conditional Send--> designer × N (fan-out)
       --fan-in via proposals reducer--> judge --> END

LLM calls reuse NanoMate LiteLLMProvider via openrouter_llm.chat_text.
"""

from __future__ import annotations

import json
import logging
import operator
import re
import time
from typing import Annotated, Any, List, Optional, TypedDict

from pydantic import BaseModel, Field

from .openrouter_llm import (
    build_requirement_with_attachments,
    chat_text,
    make_openrouter_provider,
    normalize_attachments,
    normalize_openrouter_model,
)

logger = logging.getLogger("DesignJudge")

try:
    from langgraph.graph import END, START, StateGraph
    from langgraph.types import Send

    LANGGRAPH_AVAILABLE = True
except ImportError:  # pragma: no cover
    LANGGRAPH_AVAILABLE = False
    END = START = StateGraph = Send = None  # type: ignore


# ---------------------------------------------------------------------------
# Structured judge output
# ---------------------------------------------------------------------------

class ScoreDetails(BaseModel):
    requirement_fit: float = Field(ge=0, le=10)
    feasibility: float = Field(ge=0, le=10)
    innovation: float = Field(ge=0, le=10)
    maintainability: float = Field(ge=0, le=10)
    overall_quality: float = Field(ge=0, le=10)


class ProposalScore(BaseModel):
    id: str
    total: float
    details: ScoreDetails
    reason: str = ""


class JudgeResult(BaseModel):
    scores: List[ProposalScore]
    best_id: str
    summary: str = ""


# ---------------------------------------------------------------------------
# Graph state
# ---------------------------------------------------------------------------

class DesignerSpec(TypedDict, total=False):
    id: str
    style: str
    model: str


class DesignState(TypedDict, total=False):
    requirement: str
    designers: List[dict]
    judge_model: str
    temperature: float
    attachment_names: List[str]
    # Send payload fields for designer node
    designer_id: str
    style: str
    model: str
    # Aggregated
    proposals: Annotated[List[dict], operator.add]
    scores: List[dict]
    best_proposal: dict
    final_report: str
    judge_raw: str
    error: str


def _extract_json_object(text: str) -> dict:
    """Parse JSON object from model output; tolerate fences and json_repair."""
    raw = (text or "").strip()
    if not raw:
        raise ValueError("empty judge output")

    # Strip ```json fences
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw, re.IGNORECASE)
    if fence:
        raw = fence.group(1).strip()

    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass

    # First {...} block
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        snippet = raw[start : end + 1]
        try:
            data = json.loads(snippet)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
        try:
            import json_repair

            data = json_repair.loads(snippet)
            if isinstance(data, dict):
                return data
        except Exception:
            pass

    try:
        import json_repair

        data = json_repair.loads(raw)
        if isinstance(data, dict):
            return data
    except Exception as e:
        raise ValueError(f"failed to parse judge JSON: {e}") from e

    raise ValueError("judge output is not a JSON object")


def _provider_holder(provider: Any) -> dict[str, Any]:
    """Mutable holder so graph closures can share one provider instance."""
    return {"provider": provider}


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

async def designer_node(state: DesignState, *, _holder: dict[str, Any]) -> dict:
    """Generate one design proposal (invoked once per Send fan-out)."""
    provider = _holder["provider"]
    designer_id = state.get("designer_id") or "designer"
    style = state.get("style") or "通用"
    model = normalize_openrouter_model(state.get("model"))
    requirement = state.get("requirement") or ""
    temperature = float(state.get("temperature") if state.get("temperature") is not None else 0.5)

    prompt = (
        f"你是「{style}」风格的资深设计顾问。\n"
        f"需求：\n{requirement}\n\n"
        "请给出完整、可落地的设计方案，结构清晰，至少包含：\n"
        "1. 方案概述\n"
        "2. 关键设计决策\n"
        "3. 结构 / 流程 / 模块划分\n"
        "4. 优点与风险 / 取舍\n"
        "5. 落地步骤建议\n"
        "直接输出方案正文，不要寒暄。"
    )
    proposal: dict[str, Any] = {
        "id": designer_id,
        "style": style,
        "model": model,
        "content": "",
        "error": None,
    }
    try:
        content = await chat_text(
            provider,
            [
                {"role": "system", "content": f"You are a {style} design specialist. Write in the user's language."},
                {"role": "user", "content": prompt},
            ],
            model=model,
            temperature=temperature,
            max_tokens=4096,
        )
        proposal["content"] = content
    except Exception as e:
        logger.warning("Designer %s failed: %s", designer_id, e)
        proposal["error"] = str(e)
        proposal["content"] = f"[designer failed] {e}"
    return {"proposals": [proposal]}


async def judge_node(state: DesignState, *, _holder: dict[str, Any]) -> dict:
    """Score all proposals and pick the best (structured JSON)."""
    provider = _holder["provider"]
    requirement = state.get("requirement") or ""
    proposals = state.get("proposals") or []
    judge_model = normalize_openrouter_model(state.get("judge_model"))
    temperature = float(state.get("temperature") if state.get("temperature") is not None else 0.2)

    valid = [p for p in proposals if p.get("content") and not p.get("error")]
    if not valid:
        return {
            "scores": [],
            "best_proposal": {},
            "final_report": "所有提案均失败，无法评判。",
            "judge_raw": "",
            "error": "no_valid_proposals",
        }

    proposals_text = "\n\n".join(
        [
            f"### 方案 {p.get('id')}（风格: {p.get('style')} / 模型: {p.get('model')}）\n{p.get('content')}"
            for p in valid
        ]
    )
    ids = [str(p.get("id")) for p in valid]

    judge_prompt = f"""你是严格的设计评审专家。
需求：
{requirement}

以下是多个设计方案：
{proposals_text}

请按以下标准对每个方案打分（每项 1-10 分）：
1. requirement_fit — 需求匹配度
2. feasibility — 可行性
3. innovation — 创新性
4. maintainability — 可维护性
5. overall_quality — 整体质量

total = 五项之和（满分 50）。

严格输出 JSON（不要 Markdown 围栏），格式：
{{
  "scores": [
    {{
      "id": "{ids[0]}",
      "total": 0,
      "details": {{
        "requirement_fit": 0,
        "feasibility": 0,
        "innovation": 0,
        "maintainability": 0,
        "overall_quality": 0
      }},
      "reason": "简短理由"
    }}
  ],
  "best_id": "{ids[0]}",
  "summary": "最终推荐理由"
}}

可用 id 仅限: {json.dumps(ids, ensure_ascii=False)}
"""

    messages = [
        {
            "role": "system",
            "content": "You are a strict design judge. Output valid JSON only. Match the schema exactly.",
        },
        {"role": "user", "content": judge_prompt},
    ]

    raw = ""
    parsed: Optional[JudgeResult] = None
    last_err: Optional[str] = None

    for attempt in range(2):
        try:
            if attempt == 0:
                raw = await chat_text(
                    provider,
                    messages,
                    model=judge_model,
                    temperature=temperature,
                    max_tokens=4096,
                )
            else:
                repair_messages = messages + [
                    {"role": "assistant", "content": raw},
                    {
                        "role": "user",
                        "content": (
                            f"Previous output failed validation: {last_err}. "
                            "Return ONLY a corrected JSON object matching the schema."
                        ),
                    },
                ]
                raw = await chat_text(
                    provider,
                    repair_messages,
                    model=judge_model,
                    temperature=0.0,
                    max_tokens=4096,
                )

            data = _extract_json_object(raw)
            parsed = JudgeResult.model_validate(data)
            if parsed.best_id not in ids:
                # Fallback: highest total
                best = max(parsed.scores, key=lambda s: s.total)
                parsed.best_id = best.id if best.id in ids else ids[0]
            break
        except Exception as e:
            last_err = str(e)
            logger.warning("Judge parse attempt %s failed: %s", attempt + 1, e)

    if not parsed:
        # Deterministic fallback: pick first valid proposal
        best = valid[0]
        return {
            "scores": [],
            "best_proposal": best,
            "final_report": f"评判 JSON 解析失败，回退到首个有效方案 {best.get('id')}。错误: {last_err}",
            "judge_raw": raw,
            "error": f"judge_parse_failed: {last_err}",
        }

    by_id = {str(p.get("id")): p for p in proposals}
    best_proposal = by_id.get(parsed.best_id) or valid[0]
    scores_out = [s.model_dump() for s in parsed.scores]

    return {
        "scores": scores_out,
        "best_proposal": best_proposal,
        "final_report": parsed.summary,
        "judge_raw": raw,
        "error": "",
    }


def route_to_designers(state: DesignState) -> list:
    """Conditional edge from START: fan-out Send to designer nodes."""
    designers = state.get("designers") or []
    requirement = state.get("requirement") or ""
    temperature = state.get("temperature", 0.5)
    sends = []
    for d in designers:
        did = str(d.get("id") or f"designer_{len(sends)}")
        style = str(d.get("style") or "通用")
        model = normalize_openrouter_model(d.get("model"))
        sends.append(
            Send(
                "designer",
                {
                    "requirement": requirement,
                    "designer_id": did,
                    "style": style,
                    "model": model,
                    "temperature": temperature,
                },
            )
        )
    return sends


def build_design_judge_graph(provider: Any):
    """Compile LangGraph for parallel design + judge."""
    if not LANGGRAPH_AVAILABLE:
        raise ImportError(
            "langgraph is not installed. Run: cd agent-os && uv add langgraph && uv sync"
        )

    holder = _provider_holder(provider)

    async def _designer(state: DesignState):
        return await designer_node(state, _holder=holder)

    async def _judge(state: DesignState):
        return await judge_node(state, _holder=holder)

    builder = StateGraph(DesignState)
    builder.add_node("designer", _designer)
    builder.add_node("judge", _judge)
    # Fan-out from START via Send (do NOT register fan_out as a node)
    builder.add_conditional_edges(START, route_to_designers)
    builder.add_edge("designer", "judge")
    builder.add_edge("judge", END)
    return builder.compile()


async def run_design_judge(
    requirement: str,
    designers: list[dict] | None = None,
    judge_model: str | None = None,
    temperature: float = 0.4,
    provider: Any = None,
    attachments: list[dict] | None = None,
) -> dict[str, Any]:
    """
    Execute parallel proposals + judge.

    ``attachments``: optional list of {name, content, media_type?} file excerpts
    merged into the requirement context for designers and judge.

    Returns dict with proposals, scores, best_proposal, final_report, models_used, duration_ms.
    """
    requirement_raw = (requirement or "").strip()
    files = normalize_attachments(attachments)
    # Allow file-only submissions (requirement text optional if files present)
    if not requirement_raw and not files:
        raise ValueError("requirement or attachments is required")

    composed = build_requirement_with_attachments(requirement_raw, files)
    attachment_names = [f["name"] for f in files]

    if designers is None:
        designers = [
            {"id": "designer_a", "style": "极简实用", "model": "deepseek/deepseek-v4-flash-0731"},
            {"id": "designer_b", "style": "创新大胆", "model": "x-ai/grok-4.5"},
            {"id": "designer_c", "style": "稳重可靠", "model": "deepseek/deepseek-v4-pro"},
        ]
    if not designers:
        raise ValueError("at least one designer is required")

    judge_model = normalize_openrouter_model(judge_model or "x-ai/grok-4.5")
    designers_norm = [
        {
            "id": str(d.get("id") or f"designer_{i}"),
            "style": str(d.get("style") or "通用"),
            "model": normalize_openrouter_model(d.get("model")),
        }
        for i, d in enumerate(designers)
    ]

    own_provider = provider is None
    if provider is None:
        provider = make_openrouter_provider(default_model=judge_model)

    t0 = time.time()
    graph = build_design_judge_graph(provider)
    initial: DesignState = {
        "requirement": composed,
        "designers": designers_norm,
        "judge_model": judge_model,
        "temperature": temperature,
        "attachment_names": attachment_names,
        "proposals": [],
        "scores": [],
        "best_proposal": {},
        "final_report": "",
        "judge_raw": "",
        "error": "",
    }
    result = await graph.ainvoke(initial)
    duration_ms = int((time.time() - t0) * 1000)

    models_used = {
        "designers": {d["id"]: d["model"] for d in designers_norm},
        "judge": judge_model,
        "gateway": "openrouter",
    }

    return {
        "requirement": requirement_raw,
        "attachments": [
            {"name": f["name"], "size": f.get("size"), "truncated": f.get("truncated"), "media_type": f.get("media_type")}
            for f in files
        ],
        "proposals": result.get("proposals") or [],
        "scores": result.get("scores") or [],
        "best_proposal": result.get("best_proposal") or {},
        "final_report": result.get("final_report") or "",
        "judge_raw": result.get("judge_raw") or "",
        "error": result.get("error") or "",
        "models_used": models_used,
        "duration_ms": duration_ms,
        "provider_owned": own_provider,
    }
