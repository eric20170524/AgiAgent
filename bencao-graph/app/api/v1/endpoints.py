from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Dict, Any, List
import time
from loguru import logger

from app.pipeline.qa_pipeline import pipeline
from app.api.v1 import docs_management

router = APIRouter()
router.include_router(docs_management.router, prefix="/docs", tags=["Knowledge Base"])

class Message(BaseModel):
    role: str = Field(..., description="Message role, either 'user' or 'assistant'")
    content: str = Field(..., description="Message content")

class ChatRequest(BaseModel):
    question: str = Field(..., description="The user's medical question.")
    history: List[Message] = Field(default_factory=list, description="Optional conversation history for context.")
    mode: str = Field("auto", description="Generation mode: template, llm, auto.")
    top_k: int = Field(10, description="Max evidence items to retrieve.")
    return_evidence: bool = Field(True, description="Whether to include raw graph evidence in response.")

class ChatResponse(BaseModel):
    answer: str
    nlu: Dict[str, Any]
    evidence: List[Dict[str, Any]]
    mode: str
    disclaimer: str = "以上内容仅供健康科普参考，不能替代专业医疗建议。"

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Main endpoint for Q&A. Takes a natural language question and returns an answer based on the medical knowledge graph.
    """
    start_time = time.time()
    logger.info(f"Received question: '{request.question}' | mode: {request.mode}")
    try:
        history_dicts = [{"role": msg.role, "content": msg.content} for msg in request.history]
        result = await pipeline.run(request.question, mode=request.mode, history=history_dicts)
        
        response = {
            "answer": result["answer"],
            "nlu": result.get("nlu", {}),
            "evidence": result.get("evidence", []) if request.return_evidence else [],
            "mode": result.get("mode", "template"),
            "disclaimer": "以上内容仅供健康科普参考，不能替代专业医疗建议。"
        }
        
        latency = (time.time() - start_time) * 1000
        logger.info(f"Query processed successfully in {latency:.2f}ms | intent: {result.get('nlu', {}).get('intent', {}).get('name')}")
        
        return response
    except Exception as e:
        latency = (time.time() - start_time) * 1000
        logger.error(f"Error processing query after {latency:.2f}ms: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")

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
