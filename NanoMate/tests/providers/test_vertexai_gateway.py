import pytest
from nanobot.providers.litellm_provider import LiteLLMProvider
from nanobot.providers.registry import find_by_name

def test_vertexai_gateway_strips_model_prefix():
    provider = LiteLLMProvider(
        provider_name="vertexai",
        default_model="gemini/gemini-3.1-pro-preview"
    )
    resolved = provider._resolve_model("gemini/gemini-3.1-pro-preview")
    assert resolved == "vertex_ai/gemini-3.1-pro-preview"
    
def test_vertexai_gateway_no_prefix_remains_the_same():
    provider = LiteLLMProvider(
        provider_name="vertexai",
        default_model="gemini-3.1-pro-preview"
    )
    resolved = provider._resolve_model("gemini-3.1-pro-preview")
    assert resolved == "vertex_ai/gemini-3.1-pro-preview"
