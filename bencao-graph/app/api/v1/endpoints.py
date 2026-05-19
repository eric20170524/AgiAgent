from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Dict, Any, List
import time
from loguru import logger

from app.pipeline.qa_pipeline import pipeline
from app.api.v1 import docs_management

router = APIRouter()
router.include_router(docs_management.router, prefix="/docs", tags=["Knowledge Base"])

class ChatRequest(BaseModel):
    question: str = Field(..., description="The user's medical question.")
    mode: str = Field("auto", description="Generation mode: template, llm, auto.")
    top_k: int = Field(10, description="Max evidence items to retrieve.")
    return_evidence: bool = Field(True, description="Whether to include raw graph evidence in response.")

class ChatResponse(BaseModel):
    template_answer: str = ""
    nlu: Dict[str, Any] = Field(default_factory=dict)
    plan: Dict[str, Any] = Field(default_factory=dict)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    risk_level: str = "low_risk"
    mode: str = "template"
    disclaimer: str = "以上内容仅供健康科普参考，不能替代专业医疗建议。"

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Main endpoint for Q&A. Takes a natural language question and returns an answer based on the medical knowledge graph.
    """
    start_time = time.time()
    logger.info(f"Received question: '{request.question}' | mode: {request.mode}")
    try:
        result = await pipeline.run(request.question, mode=request.mode)

        response = {
            "template_answer": result.get("template_answer", ""),
            "nlu": result.get("nlu", {}),
            "plan": result.get("plan", {}),
            "evidence": result.get("evidence", []) if request.return_evidence else [],
            "risk_level": result.get("risk_level", "low_risk"),
            "mode": result.get("mode", "template"),
            "disclaimer": "以上内容仅供健康科普参考，不能替代专业医疗建议。"
        }

        elapsed_time = time.time() - start_time
        logger.info(f"Answer generated in {elapsed_time:.3f}s. NLU Intent: {response['nlu'].get('intent', {}).get('name')}")
        return response
    except Exception as e:
        logger.exception(f"Error processing query: {e}")
        raise HTTPException(status_code=500, detail=str(e))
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
