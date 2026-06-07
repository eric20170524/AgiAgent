from fastapi import APIRouter, HTTPException, BackgroundTasks, UploadFile, File, Form, Header
from pydantic import BaseModel, Field
from typing import List
import os
import shutil
import re
from loguru import logger
from app.core.config import settings
from app.core.access_control import filter_documents
from app.core.document_governance import annotate_documents, annotate_document
from app.docs_manager.metadata import docs_metadata_manager
from app.pipeline.qa_pipeline import pipeline
from app.pipeline.ingestion import document_ingestion_pipeline

router = APIRouter()

class DocumentImportRequest(BaseModel):
    file_paths: List[str] = Field(..., description="List of absolute paths to local files to be imported.")
    source_department: str = ""
    version: str = ""
    effective_date: str = ""
    expiry_date: str = ""
    category: str = ""
    uploader: str = ""

class DocumentResponse(BaseModel):
    id: int
    file_path: str
    source_exists: bool = True
    status: str
    chunk_count: int
    progress: int = 0
    stage: str = ""
    error_message: str = ""
    last_updated: str
    file_name: str
    source_department: str = ""
    version: str = ""
    effective_date: str = ""
    expiry_date: str = ""
    category: str = ""
    is_enabled: int = 1
    uploader: str = ""
    is_expired: bool = False
    is_conflicted: bool = False
    is_latest_version: bool = True
    latest_document_id: int | None = None
    conflict_with: List[dict] = Field(default_factory=list)
    governance_warnings: List[str] = Field(default_factory=list)

def get_file_name(path: str) -> str:
    return os.path.basename(path)

def _safe_upload_name(filename: str) -> str:
    base = os.path.basename(filename or "uploaded_document")
    safe = re.sub(r"[^0-9A-Za-z._\-\u4e00-\u9fff]+", "_", base).strip("._")
    return safe or "uploaded_document"

@router.get("", response_model=List[DocumentResponse])
@router.get("/", response_model=List[DocumentResponse], include_in_schema=False)
@router.get("/list", response_model=List[DocumentResponse])
async def list_documents(
    x_user_role: str = Header("admin", alias="X-User-Role"),
    x_user_department: str = Header("", alias="X-User-Department"),
):
    """
    List all documents and their processing status from SQLite.
    """
    docs = filter_documents(
        annotate_documents(docs_metadata_manager.get_all_documents()),
        role=x_user_role,
        department=x_user_department,
    )
    res = []
    for d in docs:
        d['file_name'] = get_file_name(d['file_path'])
        d['source_exists'] = os.path.exists(d['file_path'])
        res.append(DocumentResponse(**d))
    return res

def process_document(file_path: str):
    """
    Parse, chunk, vectorize, link entities, and write document chunks to Kùzu.
    """
    try:
        doc = docs_metadata_manager.get_document(file_path)
        file_hash = doc.get("file_hash", "") if doc else ""
        docs_metadata_manager.update_document_status(
            file_path, "Processing", progress=5, stage="准备处理", error_message=""
        )
        
        def update_progress(progress: int, stage: str):
            docs_metadata_manager.update_document_status(
                file_path, "Processing", progress=progress, stage=stage
            )

        chunk_count = document_ingestion_pipeline.process_file(
            file_path, file_hash, progress_callback=update_progress
        )
        if chunk_count <= 0:
            raise RuntimeError("未能从文档中提取有效文本切片")

        docs_metadata_manager.update_document_status(
            file_path, "Success", chunk_count=chunk_count, progress=100, stage="完成", error_message=""
        )
        logger.info(f"Successfully processed document: {file_path}")
    except Exception as e:
        logger.error(f"Failed to process document {file_path}: {e}")
        docs_metadata_manager.update_document_status(
            file_path, "Failed", progress=100, stage="失败", error_message=str(e)
        )

@router.post("/import")
async def import_documents(request: DocumentImportRequest, background_tasks: BackgroundTasks):
    """
    Enqueue documents for processing and RAG indexing.
    """
    results = []
    for file_path in request.file_paths:
        if not os.path.exists(file_path):
             logger.warning(f"File not found: {file_path}")
             continue
        
        abs_path = os.path.abspath(file_path)
        doc = docs_metadata_manager.add_or_update_document(
            abs_path,
            status="Pending",
            progress=0,
            stage="排队中",
            error_message="",
            source_department=request.source_department,
            version=request.version,
            effective_date=request.effective_date,
            expiry_date=request.expiry_date,
            category=request.category,
            uploader=request.uploader
        )
        doc['file_name'] = get_file_name(file_path)
        results.append(DocumentResponse(**doc))
        
        # Queue the background processing task
        background_tasks.add_task(process_document, abs_path)
        
    return {"message": "Documents queued for processing", "documents": results}

@router.post("/upload")
async def upload_documents(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    source_department: str = Form(""),
    version: str = Form(""),
    effective_date: str = Form(""),
    expiry_date: str = Form(""),
    category: str = Form(""),
    uploader: str = Form(""),
):
    """
    Save uploaded files into the local knowledge-base upload directory, then enqueue them for indexing.
    """
    upload_dir = os.path.join(os.path.dirname(settings.docs_metadata_db_path), "uploads")
    os.makedirs(upload_dir, exist_ok=True)
    results = []

    for upload in files:
        safe_name = _safe_upload_name(upload.filename)
        abs_path = os.path.abspath(os.path.join(upload_dir, safe_name))
        stem, ext = os.path.splitext(abs_path)
        suffix = 1
        while os.path.exists(abs_path):
            abs_path = f"{stem}_{suffix}{ext}"
            suffix += 1

        try:
            with open(abs_path, "wb") as out_file:
                shutil.copyfileobj(upload.file, out_file)
        finally:
            upload.file.close()

        doc = docs_metadata_manager.add_or_update_document(
            abs_path,
            status="Pending",
            progress=0,
            stage="上传完成，排队中",
            error_message="",
            source_department=source_department,
            version=version,
            effective_date=effective_date,
            expiry_date=expiry_date,
            category=category,
            uploader=uploader,
        )
        doc["file_name"] = get_file_name(abs_path)
        results.append(DocumentResponse(**doc))
        background_tasks.add_task(process_document, abs_path)

    return {"message": "Documents uploaded and queued for processing", "documents": results}

@router.post("/{doc_id}/reindex")
async def reindex_document(doc_id: int, background_tasks: BackgroundTasks):
    """
    Rebuild one document's DocChunk nodes and relationships from its original file.
    """
    docs = docs_metadata_manager.get_all_documents()
    target = next((d for d in docs if d["id"] == doc_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Document not found.")

    file_path = target["file_path"]
    if not os.path.exists(file_path):
        docs_metadata_manager.update_document_status(
            file_path,
            "Failed",
            progress=100,
            stage="源文件不存在",
            error_message=f"File not found: {file_path}",
        )
        raise HTTPException(status_code=404, detail=f"Source file not found: {file_path}")

    docs_metadata_manager.update_document_status(
        file_path, "Pending", progress=0, stage="等待重建索引", error_message=""
    )
    background_tasks.add_task(process_document, file_path)
    return {"status": "queued", "message": f"Reindex queued for {os.path.basename(file_path)}"}

@router.delete("/{doc_id}")
async def delete_document(doc_id: int):
    """
    Delete a document from metadata and remove its chunks from Kuzu DB.
    """
    docs = docs_metadata_manager.get_all_documents()
    target = next((d for d in docs if d["id"] == doc_id), None)
    
    if not target:
        raise HTTPException(status_code=404, detail="Document not found.")
        
    file_path = target["file_path"]
    
    try:
        # 1. Remove from Kuzu DB
        if pipeline.retriever and hasattr(pipeline.retriever, 'conn'):
            conn = pipeline.retriever.conn
            # Delete relationship first then node (cascade delete if supported)
            conn.execute(
                "MATCH (c:DocChunk)-[r:MENTIONS_DISEASE|MENTIONS_DRUG]->() "
                "WHERE c.source_file = $file_path DELETE r",
                parameters={"file_path": file_path},
            )
            conn.execute(
                "MATCH (c:DocChunk) WHERE c.source_file = $file_path DELETE c",
                parameters={"file_path": file_path},
            )
            logger.info(f"Deleted DocChunks for {file_path} from Kùzu.")
            
        # 2. Remove from SQLite metadata
        docs_metadata_manager.remove_document(file_path)
        return {"status": "success", "message": f"Document {os.path.basename(file_path)} deleted successfully."}
        
    except Exception as e:
        logger.error(f"Failed to delete document {file_path}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete document: {e}")

class DocumentUpdateRequest(BaseModel):
    source_department: str = None
    version: str = None
    effective_date: str = None
    expiry_date: str = None
    category: str = None
    is_enabled: int = None
    uploader: str = None

@router.put("/{doc_id}", response_model=DocumentResponse)
async def update_document(doc_id: int, request: DocumentUpdateRequest):
    """
    Update document metadata details or enabling/disabling status.
    """
    docs = docs_metadata_manager.get_all_documents()
    target = next((d for d in docs if d["id"] == doc_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Document not found.")
    
    updated = docs_metadata_manager.update_document_metadata(
        target["file_path"],
        source_department=request.source_department,
        version=request.version,
        effective_date=request.effective_date,
        expiry_date=request.expiry_date,
        category=request.category,
        is_enabled=request.is_enabled,
        uploader=request.uploader
    )
    if not updated:
        raise HTTPException(status_code=500, detail="Failed to update document metadata.")
    
    updated = annotate_document(updated, docs_metadata_manager.get_all_documents())
    updated["file_name"] = get_file_name(updated["file_path"])
    updated["source_exists"] = os.path.exists(updated["file_path"])
    return DocumentResponse(**updated)
