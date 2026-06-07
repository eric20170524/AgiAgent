from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
import time
from loguru import logger

from app.db.audit import audit_log_manager
from app.pipeline.qa_pipeline import pipeline
from app.api.v1 import docs_management
from app.api.v1 import drafts

router = APIRouter()
router.include_router(docs_management.router, prefix="/docs", tags=["Knowledge Base"])
router.include_router(drafts.router, prefix="/drafts", tags=["Draft Workflow"])

class ChatRequest(BaseModel):
    question: str = Field(..., description="The user's medical question.")
    mode: str = Field("auto", description="Generation mode: template, llm, auto.")
    top_k: int = Field(10, description="Max evidence items to retrieve.")
    return_evidence: bool = Field(True, description="Whether to include raw graph evidence in response.")

class ChatResponse(BaseModel):
    answer: str = ""
    template_answer: str = ""
    nlu: Dict[str, Any] = Field(default_factory=dict)
    plan: Dict[str, Any] = Field(default_factory=dict)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    risk_level: str = "low_risk"
    mode: str = "template"
    disclaimer: str = "以上内容仅供健康科普参考，不能替代专业医疗建议。"

class EvidenceSearchRequest(BaseModel):
    query: str = Field(..., description="Evidence search query.")
    top_k: int = Field(10, ge=1, le=50, description="Max evidence cards to return.")
    include_answer_draft: bool = Field(False, description="Whether to include a bounded draft answer.")

class EvidenceCard(BaseModel):
    id: str
    title: str
    snippet: str
    source_type: str
    source_name: str
    source_file: str = ""
    entity: str = ""
    relation: str = ""
    risk_level: str = "public_basic"
    confidence: float = 1.0
    provenance: Dict[str, Any] = Field(default_factory=dict)

class EvidenceSearchResponse(BaseModel):
    query: str
    status: str
    risk_level: str
    evidence_cards: List[EvidenceCard]
    answer_draft: Optional[str] = None
    answer_policy: str
    disclaimer: str
    audit_event_id: int

class AuditEventResponse(BaseModel):
    id: int
    endpoint: str
    query: str
    status: str
    risk_level: str
    evidence_count: int
    high_risk_triggered: bool
    refused: bool
    evidence_refs: List[str]
    created_at: str

def _max_risk_level(evidence: List[Dict[str, Any]]) -> str:
    ranks = {"public_basic": 0, "low_risk": 0, "clinical_context": 1, "high_risk": 2}
    if not evidence:
        return "public_basic"
    return max((ev.get("risk_level", "public_basic") for ev in evidence), key=lambda level: ranks.get(level, 0))

def _source_name(ev: Dict[str, Any]) -> str:
    source_file = ev.get("source_file", "") or ""
    if source_file:
        return source_file.split("/")[-1]
    return ev.get("source", "") or ev.get("import_batch", "") or "knowledge_graph"

def _evidence_title(ev: Dict[str, Any]) -> str:
    if ev.get("source") == "document_rag":
        return _source_name(ev)
    subject = ev.get("subject") or ev.get("entity") or ev.get("d.name") or "证据"
    relation = ev.get("predicate") or ev.get("normalized_relation") or ""
    return f"{subject} - {relation}" if relation else str(subject)

def _evidence_snippet(ev: Dict[str, Any]) -> str:
    content = ev.get("content") or ev.get("object") or ""
    if not content:
        content = "；".join(str(value) for value in ev.values() if value and not isinstance(value, (dict, list)))
    content = str(content).replace("\n", " ").strip()
    return content[:500].rstrip()

def _to_evidence_cards(evidence: List[Dict[str, Any]]) -> List[EvidenceCard]:
    cards = []
    for index, ev in enumerate(evidence, start=1):
        source_file = ev.get("source_file", "") or ""
        source_type = ev.get("source", "knowledge_graph")
        relation = ev.get("predicate") or ev.get("normalized_relation") or ""
        entity = ev.get("entity") or ev.get("subject") or ev.get("d.name") or ""
        card_id = ev.get("id") or f"{source_type}:{index}"
        cards.append(
            EvidenceCard(
                id=str(card_id),
                title=_evidence_title(ev),
                snippet=_evidence_snippet(ev),
                source_type=source_type,
                source_name=_source_name(ev),
                source_file=source_file,
                entity=str(entity),
                relation=str(relation),
                risk_level=ev.get("risk_level", "public_basic"),
                confidence=float(ev.get("confidence", 1.0) or 1.0),
                provenance={
                    "import_batch": ev.get("import_batch", ""),
                    "normalized_relation": ev.get("normalized_relation", ""),
                },
            )
        )
    return cards

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Main endpoint for Q&A. Takes a natural language question and returns an answer based on the medical knowledge graph.
    """
    start_time = time.time()
    logger.info(f"Received question: '{request.question}' | mode: {request.mode}")
    try:
        result = await pipeline.run(request.question, mode=request.mode, top_k=request.top_k)

        response = {
            "answer": result.get("answer", result.get("template_answer", "")),
            "template_answer": result.get("template_answer", ""),
            "nlu": result.get("nlu", {}),
            "plan": result.get("plan", {}),
            "evidence": result.get("evidence", []) if request.return_evidence else [],
            "risk_level": result.get("risk_level", "low_risk"),
            "mode": result.get("mode", "template"),
            "disclaimer": "以上内容仅供健康科普参考，不能替代专业医疗建议。"
        }
        audit_log_manager.record_event(
            endpoint="/api/v1/chat",
            query=request.question,
            status="answered" if response["evidence"] else "refused_no_evidence",
            risk_level=response["risk_level"],
            evidence=response["evidence"],
            refused=not bool(response["evidence"]),
        )

        elapsed_time = time.time() - start_time
        logger.info(f"Answer generated in {elapsed_time:.3f}s. NLU Intent: {response['nlu'].get('intent', {}).get('name')}")
        return response
    except Exception as e:
        logger.exception(f"Error processing query: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/evidence/search", response_model=EvidenceSearchResponse)
async def search_evidence(request: EvidenceSearchRequest):
    """
    Search institutional evidence and return auditable evidence cards.
    """
    start_time = time.time()
    logger.info(f"Received evidence search: '{request.query}' | top_k: {request.top_k}")
    try:
        result = await pipeline.run(request.query, mode="template", top_k=request.top_k)
        evidence = result.get("evidence", [])[: request.top_k]
        risk_level = _max_risk_level(evidence)
        refused = not bool(evidence)
        status = "refused_no_evidence" if refused else "evidence_found"
        cards = _to_evidence_cards(evidence)
        disclaimer = (
            "以上仅为院内知识库资料证据，不构成个体化诊断、治疗、处方或用药建议。"
            if risk_level == "high_risk"
            else "以上仅为院内知识库资料证据，最终判断应由医疗专业人员完成。"
        )
        answer_policy = (
            "无足够证据时不回答。"
            if refused
            else "先展示证据和出处；高风险内容仅做资料提取，不给个体化结论。"
        )
        audit_event_id = audit_log_manager.record_event(
            endpoint="/api/v1/evidence/search",
            query=request.query,
            status=status,
            risk_level=risk_level,
            evidence=evidence,
            refused=refused,
        )
        elapsed_time = time.time() - start_time
        logger.info(f"Evidence search finished in {elapsed_time:.3f}s. status={status}")

        return EvidenceSearchResponse(
            query=request.query,
            status=status,
            risk_level=risk_level,
            evidence_cards=cards,
            answer_draft=result.get("template_answer") if request.include_answer_draft and not refused else None,
            answer_policy=answer_policy,
            disclaimer=disclaimer,
            audit_event_id=audit_event_id,
        )
    except Exception as e:
        logger.exception(f"Error processing evidence search: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/audit/events", response_model=List[AuditEventResponse])
async def list_audit_events(limit: int = Query(50, ge=1, le=200)):
    """
    List recent audit events for evidence and chat queries.
    """
    return audit_log_manager.list_events(limit=limit)

@router.get("/entities/search")
async def search_entities(q: str):
    """
    Utility endpoint to search for medical entities by name.
    """
    if not q:
        raise HTTPException(status_code=400, detail="Query parameter 'q' is required.")
    
    # We can reuse the NLU extractor for fuzzy matching
    results = pipeline.extractor.extract(q, top_k=5)
    return {"query": q, "results": results}
