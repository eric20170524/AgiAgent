from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from app.docs_manager.draft_manager import draft_manager

router = APIRouter()

class DraftCreateRequest(BaseModel):
    draft_type: str = Field(..., description="Type of draft: health_education or pharmacy_consultation")
    query: str = Field(..., description="The original query text")
    content: str = Field(..., description="Draft content text")
    evidence_ids: List[str] = Field(default_factory=list, description="List of evidence card IDs referenced")
    editor: str = Field("", description="Name of the editor creating the draft")

class DraftUpdateRequest(BaseModel):
    content: Optional[str] = Field(None, description="Updated content text")
    status: Optional[str] = Field(None, description="Updated status: pending_confirm or confirmed")
    editor: str = Field("", description="Name of the editor saving changes")

class DraftTemplateResponse(BaseModel):
    id: str
    draft_type: str
    name: str
    description: str
    content: str

class DraftRevisionResponse(BaseModel):
    id: int
    draft_id: int
    version: int
    content: str
    status: str
    editor: str
    updated_at: str

class DraftResponse(BaseModel):
    id: int
    draft_type: str
    query: str
    content: str
    evidence_ids: List[str]
    status: str
    editor: str
    version: int
    created_at: str
    updated_at: str
    revisions: Optional[List[DraftRevisionResponse]] = None

class DraftExportResponse(BaseModel):
    draft_id: int
    draft_type: str
    export_type: str
    filename: str
    status: str
    review_status: str
    version: int
    confirmed_by: str
    confirmed_at: str
    evidence_ids: List[str]
    content: str

VALID_DRAFT_TYPES = {"health_education", "pharmacy_consultation", "nursing_question_bank"}

@router.post("/", response_model=DraftResponse)
async def create_draft(request: DraftCreateRequest):
    """
    Create a new patient education or pharmacy consultation draft with initial content and evidence references.
    """
    if request.draft_type not in VALID_DRAFT_TYPES:
        raise HTTPException(status_code=400, detail="Invalid draft_type.")
    try:
        draft = draft_manager.create_draft(
            draft_type=request.draft_type,
            query=request.query,
            content=request.content,
            evidence_ids=request.evidence_ids,
            editor=request.editor
        )
        return draft
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/templates", response_model=List[DraftTemplateResponse])
async def list_draft_templates(
    draft_type: Optional[str] = Query(None, description="Filter by draft type")
):
    """
    List built-in draft templates for health education, pharmacy consultation, and nursing training.
    """
    if draft_type and draft_type not in VALID_DRAFT_TYPES:
        raise HTTPException(status_code=400, detail="Invalid draft_type.")
    return draft_manager.list_templates(draft_type=draft_type)

@router.get("/list", response_model=List[DraftResponse])
async def list_drafts(
    draft_type: Optional[str] = Query(None, description="Filter by draft type"),
    status: Optional[str] = Query(None, description="Filter by draft status")
):
    """
    List all drafts, optionally filtered by type and status.
    """
    try:
        drafts = draft_manager.list_drafts(draft_type=draft_type, status=status)
        return drafts
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/{draft_id}", response_model=DraftResponse)
async def get_draft(draft_id: int, include_revisions: bool = Query(True, description="Whether to include revision history")):
    """
    Get a single draft's details, including its revision history by default.
    """
    draft = draft_manager.get_draft(draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found.")
    
    if include_revisions:
        draft["revisions"] = draft_manager.get_revisions(draft_id)
    return draft

@router.get("/{draft_id}/export", response_model=DraftExportResponse)
async def export_draft(
    draft_id: int,
    export_type: str = Query("markdown", description="Export type: markdown or plain_text")
):
    """
    Export a draft as Markdown or plain text while preserving evidence references and review metadata.
    """
    draft = draft_manager.get_draft(draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found.")
    if export_type not in {"markdown", "plain_text"}:
        raise HTTPException(status_code=400, detail="Invalid export_type.")
    exported = draft_manager.export_draft(draft_id, export_type=export_type)
    return exported

@router.put("/{draft_id}", response_model=DraftResponse)
async def update_draft(draft_id: int, request: DraftUpdateRequest):
    """
    Update draft content and/or status, saving a new revision.
    """
    draft = draft_manager.get_draft(draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found.")
        
    try:
        updated = draft_manager.update_draft(
            draft_id=draft_id,
            content=request.content,
            status=request.status,
            editor=request.editor
        )
        return updated
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/{draft_id}/confirm", response_model=DraftResponse)
async def confirm_draft(draft_id: int, editor: Optional[str] = Query("", description="Name of the editor confirming the draft")):
    """
    Manually confirm a draft. This updates its status to 'confirmed', logs the event for auditing, and saves a revision.
    """
    draft = draft_manager.get_draft(draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found.")
        
    try:
        confirmed = draft_manager.confirm_draft(draft_id, editor=editor)
        return confirmed
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{draft_id}")
async def delete_draft(draft_id: int):
    """
    Delete a draft and its revision history.
    """
    draft = draft_manager.get_draft(draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="Draft not found.")
        
    try:
        deleted = draft_manager.delete_draft(draft_id)
        return {"status": "success", "message": f"Draft {draft_id} deleted successfully."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
