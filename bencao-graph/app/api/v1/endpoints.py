from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
from app.pipeline.qa_pipeline import pipeline

router = APIRouter()

class ChatRequest(BaseModel):
    question: str = Field(..., description="The user's medical question.")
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
    try:
        # Currently pipeline.run handles template generation.
        # It could be expanded to support 'llm' mode based on request.mode.
        result = pipeline.run(request.question)
        
        response = {
            "answer": result["answer"],
            "nlu": result.get("nlu", {}),
            "evidence": result.get("evidence", []) if request.return_evidence else [],
            "mode": result.get("mode", "template"),
            "disclaimer": "以上内容仅供健康科普参考，不能替代专业医疗建议。"
        }
        return response
    except Exception as e:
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
