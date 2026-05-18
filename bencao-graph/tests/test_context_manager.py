import pytest
from app.pipeline.qa_pipeline import pipeline
from app.api.v1.endpoints import ChatRequest, Message
import httpx

@pytest.mark.asyncio
async def test_context_manager_rewrite_bypass():
    """Test that context manager bypasses rewrite if history is empty"""
    question = "它怎么治疗"
    result = await pipeline.run(question, mode="template", history=[])
    
    # Should not be rewritten
    assert result["rewritten_query"] == None
    assert result["question"] == question

@pytest.mark.asyncio
async def test_context_manager_rewrite_execution(mocker):
    """Test that context manager rewrites query when history is provided"""
    # Mock the LLM rewrite so we don't need real API key for testing
    mocker.patch(
        'app.pipeline.context_manager.ContextManager.rewrite_query',
        return_value="百日咳怎么治疗"
    )
    
    question = "它怎么治疗"
    history = [{"role": "user", "content": "什么是百日咳？"}, {"role": "assistant", "content": "百日咳是一种呼吸道传染病。"}]
    
    result = await pipeline.run(question, mode="llm", history=history)
    
    # Check that query was "rewritten" (mocked) and NLU found the entity
    assert result["rewritten_query"] == "百日咳怎么治疗"
    assert result["nlu"]["entities"][0]["name"] == "百日咳"

