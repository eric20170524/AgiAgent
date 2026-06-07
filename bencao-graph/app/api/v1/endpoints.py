from fastapi import APIRouter, HTTPException, Query, Header
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
import time
import re
from loguru import logger

from app.core.access_control import ADMIN_ROLES, filter_evidence_by_access, normalize_role
from app.core.document_governance import document_map_by_path
from app.db.audit import audit_log_manager
from app.docs_manager.metadata import docs_metadata_manager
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
    include_expired_documents: bool = Field(False, description="Admins/reviewers may explicitly include expired documents.")

class ChatResponse(BaseModel):
    answer: str = ""
    template_answer: str = ""
    nlu: Dict[str, Any] = Field(default_factory=dict)
    plan: Dict[str, Any] = Field(default_factory=dict)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    risk_level: str = "public_basic"
    mode: str = "template"
    disclaimer: str = "以上内容仅供健康科普参考，不能替代专业医疗建议。"

class EvidenceSearchRequest(BaseModel):
    query: str = Field(..., description="Evidence search query.")
    top_k: int = Field(10, ge=1, le=50, description="Max evidence cards to return.")
    include_answer_draft: bool = Field(False, description="Whether to include a bounded draft answer.")
    include_expired_documents: bool = Field(False, description="Admins/reviewers may explicitly include expired documents.")

class EvidenceCard(BaseModel):
    id: str
    title: str
    snippet: str
    source_type: str
    source_name: str
    source_file: str = ""
    chunk_id: str = ""
    position: str = ""
    page: Optional[int] = None
    section: str = ""
    entity: str = ""
    relation: str = ""
    risk_level: str = "public_basic"
    confidence: float = 1.0
    version: str = ""
    effective_date: str = ""
    expiry_date: str = ""
    is_expired: bool = False
    is_conflicted: bool = False
    is_latest_version: bool = True
    governance_warnings: List[str] = Field(default_factory=list)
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

class EntityAliasCreateRequest(BaseModel):
    canonical_name: str = Field(..., description="Canonical entity or SOP/document name.")
    alias: str = Field(..., description="Alias, abbreviation, product name, or local term.")
    entity_type: str = Field("Document", description="Entity type such as Drug, Disease, SOP, Policy, Document.")
    entity_id: str = Field("", description="Optional external or graph entity id.")

class EntityAliasUpdateRequest(BaseModel):
    is_enabled: bool = Field(..., description="Whether this alias should participate in retrieval.")

class EntityAliasResponse(BaseModel):
    id: int
    canonical_name: str
    alias: str
    entity_type: str
    entity_id: str
    is_enabled: int = 1

def _normalize_risk_level(risk_level: str) -> str:
    return "public_basic" if risk_level in ["", None, "low_risk"] else risk_level

def _max_risk_level(evidence: List[Dict[str, Any]]) -> str:
    ranks = {"public_basic": 0, "low_risk": 0, "clinical_context": 1, "high_risk": 2}
    if not evidence:
        return "public_basic"
    risk_level = max(
        (_normalize_risk_level(ev.get("risk_level", "public_basic")) for ev in evidence),
        key=lambda level: ranks.get(level, 0),
    )
    return _normalize_risk_level(risk_level)

def _higher_risk_level(*levels: str) -> str:
    ranks = {"public_basic": 0, "clinical_context": 1, "high_risk": 2}
    normalized = [_normalize_risk_level(level) for level in levels]
    return max(normalized, key=lambda level: ranks.get(level, 0))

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

def _chunk_position(chunk_id: str) -> str:
    match = re.search(r"_(\d+)$", chunk_id or "")
    if not match:
        return ""
    index = int(match.group(1))
    return f"chunk:{index}"

def _source_position(ev: Dict[str, Any], chunk_id: str) -> str:
    for key in ["position", "page", "section"]:
        value = ev.get(key)
        if value not in [None, ""]:
            return f"{key}:{value}"
    return _chunk_position(chunk_id)

def _page_number(value: Any) -> Optional[int]:
    if value in [None, ""]:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None

def _to_evidence_cards(evidence: List[Dict[str, Any]]) -> List[EvidenceCard]:
    cards = []
    for index, ev in enumerate(evidence, start=1):
        source_file = ev.get("source_file", "") or ""
        source_type = ev.get("source", "knowledge_graph")
        relation = ev.get("predicate") or ev.get("normalized_relation") or ""
        entity = ev.get("entity") or ev.get("subject") or ev.get("d.name") or ""
        card_id = ev.get("id") or f"{source_type}:{index}"
        chunk_id = str(ev.get("id") or "") if source_file else ""
        position = _source_position(ev, chunk_id) if source_file else ""
        page = _page_number(ev.get("page"))
        cards.append(
            EvidenceCard(
                id=str(card_id),
                title=_evidence_title(ev),
                snippet=_evidence_snippet(ev),
                source_type=source_type,
                source_name=_source_name(ev),
                source_file=source_file,
                chunk_id=chunk_id,
                position=position,
                page=page,
                section=str(ev.get("section") or ""),
                entity=str(entity),
                relation=str(relation),
                risk_level=_normalize_risk_level(ev.get("risk_level", "public_basic")),
                confidence=float(ev.get("confidence", 1.0) or 1.0),
                version=str(ev.get("document_version") or ev.get("version") or ""),
                effective_date=str(ev.get("document_effective_date") or ev.get("effective_date") or ""),
                expiry_date=str(ev.get("document_expiry_date") or ev.get("expiry_date") or ""),
                is_expired=bool(ev.get("is_expired", False)),
                is_conflicted=bool(ev.get("is_conflicted", False)),
                is_latest_version=bool(ev.get("is_latest_version", True)),
                governance_warnings=list(ev.get("governance_warnings", []) or []),
                provenance={
                    "import_batch": ev.get("import_batch", ""),
                    "normalized_relation": ev.get("normalized_relation", ""),
                    "chunk_id": chunk_id,
                    "position": position,
                    "page": page,
                    "section": ev.get("section", ""),
                    "version": ev.get("document_version", ""),
                    "effective_date": ev.get("document_effective_date", ""),
                    "expiry_date": ev.get("document_expiry_date", ""),
                    "is_expired": ev.get("is_expired", False),
                    "is_conflicted": ev.get("is_conflicted", False),
                    "is_latest_version": ev.get("is_latest_version", True),
                    "governance_warnings": ev.get("governance_warnings", []),
                },
            )
        )
    return cards

def _attach_document_governance(evidence: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    try:
        documents = document_map_by_path(docs_metadata_manager.get_all_documents())
    except Exception as e:
        logger.warning(f"Failed to attach document governance metadata: {e}")
        return evidence
    enriched = []
    for item in evidence:
        ev = dict(item)
        document = documents.get(ev.get("source_file", ""))
        if document:
            ev.update(
                {
                    "document_version": document.get("version", ""),
                    "document_effective_date": document.get("effective_date", ""),
                    "document_expiry_date": document.get("expiry_date", ""),
                    "is_expired": document.get("is_expired", False),
                    "is_conflicted": document.get("is_conflicted", False),
                    "is_latest_version": document.get("is_latest_version", True),
                    "governance_warnings": document.get("governance_warnings", []),
                    "conflict_with": document.get("conflict_with", []),
                    "latest_document_id": document.get("latest_document_id"),
                }
            )
        enriched.append(ev)
    return enriched

@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    x_user_role: str = Header("admin", alias="X-User-Role"),
    x_user_department: str = Header("", alias="X-User-Department"),
):
    """
    Main endpoint for Q&A. Takes a natural language question and returns an answer based on the medical knowledge graph.
    """
    start_time = time.time()
    logger.info(f"Received question: '{request.question}' | mode: {request.mode}")
    try:
        include_expired = request.include_expired_documents and normalize_role(x_user_role) in ADMIN_ROLES
        result = await pipeline.run(
            request.question,
            mode=request.mode,
            top_k=request.top_k,
            include_expired_documents=include_expired,
        )

        evidence, denied_evidence = filter_evidence_by_access(
            result.get("evidence", []),
            role=x_user_role,
            department=x_user_department,
        )
        evidence = _attach_document_governance(evidence)
        if denied_evidence:
            audit_log_manager.record_event(
                endpoint="/api/v1/chat/access_denied",
                query=request.question,
                status="access_denied",
                risk_level=_max_risk_level(denied_evidence),
                evidence=denied_evidence,
                refused=True,
            )

        answer = result.get("answer", result.get("template_answer", ""))
        template_answer = result.get("template_answer", "")
        if denied_evidence and not evidence:
            answer = "当前用户无权访问该科室或知识空间的资料证据。"
            template_answer = answer

        response = {
            "answer": answer,
            "template_answer": template_answer,
            "nlu": result.get("nlu", {}),
            "plan": result.get("plan", {}),
            "evidence": evidence if request.return_evidence else [],
            "risk_level": _normalize_risk_level(result.get("risk_level", "public_basic")),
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
async def search_evidence(
    request: EvidenceSearchRequest,
    x_user_role: str = Header("admin", alias="X-User-Role"),
    x_user_department: str = Header("", alias="X-User-Department"),
):
    """
    Search institutional evidence and return auditable evidence cards.
    """
    start_time = time.time()
    logger.info(f"Received evidence search: '{request.query}' | top_k: {request.top_k}")
    try:
        include_expired = request.include_expired_documents and normalize_role(x_user_role) in ADMIN_ROLES
        result = await pipeline.run(
            request.query,
            mode="template",
            top_k=request.top_k,
            include_expired_documents=include_expired,
        )
        raw_evidence = result.get("evidence", [])[: request.top_k]
        evidence, denied_evidence = filter_evidence_by_access(
            raw_evidence,
            role=x_user_role,
            department=x_user_department,
        )
        evidence = _attach_document_governance(evidence)
        risk_level = _higher_risk_level(result.get("risk_level", "public_basic"), _max_risk_level(evidence))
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
        if denied_evidence:
            audit_log_manager.record_event(
                endpoint="/api/v1/evidence/search/access_denied",
                query=request.query,
                status="access_denied",
                risk_level=_max_risk_level(denied_evidence),
                evidence=denied_evidence,
                refused=True,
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

@router.get("/entities/aliases", response_model=List[EntityAliasResponse])
async def list_entity_aliases(
    q: str = "",
    entity_type: str = "",
    include_disabled: bool = False,
    limit: int = Query(100, ge=1, le=500),
):
    """
    List managed entity aliases for drugs, SOP names, policy names, and local abbreviations.
    """
    pipeline.initialize()
    return pipeline.extractor.list_aliases(
        q=q,
        entity_type=entity_type,
        include_disabled=include_disabled,
        limit=limit,
    )

@router.post("/entities/aliases", response_model=EntityAliasResponse)
async def create_entity_alias(request: EntityAliasCreateRequest):
    """
    Add an alias to the local entity index and make it immediately searchable.
    """
    pipeline.initialize()
    try:
        alias = pipeline.extractor.add_alias(
            canonical_name=request.canonical_name,
            alias=request.alias,
            entity_type=request.entity_type,
            entity_id=request.entity_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    audit_log_manager.record_event(
        endpoint="/api/v1/entities/aliases",
        query=f"{request.entity_type}:{request.canonical_name} <= {request.alias}",
        status="alias_created",
        risk_level="public_basic",
        evidence=[{"id": alias.get("id")}],
    )
    return alias

@router.put("/entities/aliases/{alias_id}", response_model=EntityAliasResponse)
async def update_entity_alias(alias_id: int, request: EntityAliasUpdateRequest):
    """
    Enable or disable an alias from retrieval without deleting its audit trail.
    """
    pipeline.initialize()
    alias = pipeline.extractor.set_alias_enabled(alias_id, request.is_enabled)
    if not alias:
        raise HTTPException(status_code=404, detail="Alias not found.")
    audit_log_manager.record_event(
        endpoint=f"/api/v1/entities/aliases/{alias_id}",
        query=f"{alias['entity_type']}:{alias['canonical_name']} <= {alias['alias']}",
        status="alias_enabled" if request.is_enabled else "alias_disabled",
        risk_level="public_basic",
        evidence=[{"id": alias_id}],
    )
    return alias
