from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
from typing import List, Dict, Any
import os
from loguru import logger
from app.docs_manager.metadata import docs_metadata_manager
from app.pipeline.qa_pipeline import pipeline

router = APIRouter()

class DocumentImportRequest(BaseModel):
    file_paths: List[str] = Field(..., description="List of absolute paths to local files to be imported.")

class DocumentResponse(BaseModel):
    id: int
    file_path: str
    status: str
    chunk_count: int
    last_updated: str
    file_name: str

def get_file_name(path: str) -> str:
    return os.path.basename(path)

@router.get("/list", response_model=List[DocumentResponse])
async def list_documents():
    """
    List all documents and their processing status from SQLite.
    """
    docs = docs_metadata_manager.get_all_documents()
    res = []
    for d in docs:
        d['file_name'] = get_file_name(d['file_path'])
        res.append(DocumentResponse(**d))
    return res

async def mock_process_document(file_path: str):
    """
    Mock processor for now. Later this will invoke unstructured + embedding + kuzu insert.
    """
    try:
        docs_metadata_manager.update_document_status(file_path, "Processing")
        import asyncio
        await asyncio.sleep(2) # Simulate processing time
        
        # Simulate generating chunks
        chunk_count = 5 
        docs_metadata_manager.update_document_status(file_path, "Success", chunk_count=chunk_count)
        logger.info(f"Successfully processed document: {file_path}")
    except Exception as e:
        logger.error(f"Failed to process document {file_path}: {e}")
        docs_metadata_manager.update_document_status(file_path, "Failed")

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
        
        doc = docs_metadata_manager.add_or_update_document(file_path, "Pending")
        doc['file_name'] = get_file_name(file_path)
        results.append(DocumentResponse(**doc))
        
        # Queue the background processing task
        background_tasks.add_task(mock_process_document, file_path)
        
    return {"message": "Documents queued for processing", "documents": results}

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
            conn.execute(f"MATCH (c:DocChunk)-[r:MENTIONS_DISEASE|MENTIONS_DRUG]->() WHERE c.source_file = '{file_path}' DELETE r;")
            conn.execute(f"MATCH (c:DocChunk) WHERE c.source_file = '{file_path}' DELETE c;")
            logger.info(f"Deleted DocChunks for {file_path} from Kùzu.")
            
        # 2. Remove from SQLite metadata
        docs_metadata_manager.remove_document(file_path)
        return {"status": "success", "message": f"Document {os.path.basename(file_path)} deleted successfully."}
        
    except Exception as e:
        logger.error(f"Failed to delete document {file_path}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete document: {e}")
