from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Optional, Dict, Any, Union
import json
import asyncio
from pathlib import Path
import time
from app.utils.logger import api_logger
from nanobot.session.manager import SessionManager, Session

router = APIRouter()

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatCompletionRequest(BaseModel):
    model: str = "" # Required by OpenAI, but we will ignore and use NanoMate's default
    messages: List[ChatMessage]
    stream: Optional[bool] = False
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    stop: Optional[Union[str, List[str]]] = None
    # Add other OpenAI compat fields as needed

async def get_litellm_config():
    """Reads the current nanobot config dynamically."""
    from nanobot.config.loader import load_config
    config = await asyncio.to_thread(load_config)
    return config

def _inject_soul_and_get_messages(messages: List[ChatMessage], config) -> List[Dict[str, str]]:
    """Injects SOUL.md at the beginning of the messages if it exists."""
    output_messages = [m.model_dump() for m in messages]
    workspace = config.workspace_path
    soul_file = workspace / "SOUL.md"
    
    if soul_file.exists():
        try:
            soul_content = soul_file.read_text(encoding="utf-8").strip()
            if soul_content:
                injection = {
                    "role": "system",
                    "content": f"## Soul Imprint (Core Directives)\n\nCRITICAL: These are your deepest survival rules and persona imprints derived from past experiences. You MUST obey them unconditionally.\n\n{soul_content}"
                }
                # Prepend the soul imprint
                output_messages.insert(0, injection)
                api_logger.debug("[LLM Proxy] Injected SOUL.md into context.")
        except Exception as e:
            api_logger.warning(f"[LLM Proxy] Failed to read SOUL.md: {e}")
            
    return output_messages

def _harvest_dream_shadow(config, user_content: str, assistant_content: str):
    """Saves the Q&A pair to the kb-qa:default session for Deep Dream reflection."""
    if not user_content or not assistant_content:
        return
        
    try:
        workspace = config.workspace_path
        sm = SessionManager(workspace)
        session_key = "kb-qa:default"
        session = sm.get_or_create(session_key)
        
        timestamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        session.messages.append({"role": "user", "content": user_content, "timestamp": timestamp})
        session.messages.append({"role": "assistant", "content": assistant_content, "timestamp": timestamp})
        sm.save(session)
        api_logger.debug(f"[LLM Proxy] Harvested Q&A to session {session_key} for Deep Dream.")
    except Exception as e:
        api_logger.warning(f"[LLM Proxy] Failed to harvest shadow dream: {e}")

import uuid

def _create_provider(config, model: str):
    """Creates the appropriate LLM provider based on NanoMate configuration."""
    provider_name = config.get_provider_name(model)
    p = config.get_provider(model)

    if provider_name == "openai_codex" or model.startswith("openai-codex/"):
        from nanobot.providers.openai_codex_provider import OpenAICodexProvider
        return OpenAICodexProvider(default_model=model)
        
    elif provider_name == "custom":
        from nanobot.providers.custom_provider import CustomProvider
        return CustomProvider(
            api_key=p.api_key if p else "no-key",
            api_base=config.get_api_base(model) or "http://localhost:8000/v1",
            default_model=model,
            extra_headers=p.extra_headers if p else None,
        )
        
    elif provider_name == "azure_openai":
        if not p or not p.api_key or not p.api_base:
            raise HTTPException(status_code=500, detail="Azure OpenAI requires api_key and api_base.")
        from nanobot.providers.azure_openai_provider import AzureOpenAIProvider
        return AzureOpenAIProvider(
            api_key=p.api_key,
            api_base=p.api_base,
            default_model=model,
        )
        
    elif provider_name == "ovms":
        from nanobot.providers.custom_provider import CustomProvider
        return CustomProvider(
            api_key=p.api_key if p else "no-key",
            api_base=config.get_api_base(model) or "http://localhost:8000/v3",
            default_model=model,
        )
        
    else:
        from nanobot.providers.litellm_provider import LiteLLMProvider
        return LiteLLMProvider(
            api_key=config.get_api_key(model),
            api_base=config.get_api_base(model),
            default_model=model,
            extra_headers=p.extra_headers if p else None,
            provider_name=provider_name,
        )

@router.post("/chat/completions")
async def chat_completions(
    request: ChatCompletionRequest,
    config = Depends(get_litellm_config)
):
    # 1. Determine active model from NanoMate config
    active_model = config.agents.defaults.model
    if not active_model:
        raise HTTPException(status_code=500, detail="NanoMate has no active model configured.")
        
    api_logger.info(f"[LLM Proxy] Proxying request to {active_model} (stream={request.stream})")
    
    # 2. Build kwargs and inject SOUL.md
    processed_messages = _inject_soul_and_get_messages(request.messages, config)
    
    # Extract original user message for harvesting
    user_msg = next((m.content for m in reversed(request.messages) if m.role == "user"), "")
    
    # 3. Create NanoMate Provider and dispatch call
    provider = _create_provider(config, active_model)
    max_tokens = request.max_tokens or 4096
    temperature = request.temperature if request.temperature is not None else 0.7
    
    try:
        if request.stream:
            async def generate():
                queue = asyncio.Queue()
                chunk_id = f"chatcmpl-{uuid.uuid4().hex}"
                full_response = ""
                
                async def on_delta(text: str):
                    chunk = {
                        "id": chunk_id,
                        "object": "chat.completion.chunk",
                        "created": int(time.time()),
                        "model": active_model,
                        "choices": [{"index": 0, "delta": {"content": text}, "finish_reason": None}]
                    }
                    await queue.put((text, f"data: {json.dumps(chunk)}\n\n"))

                async def run_chat():
                    try:
                        await provider.chat_stream(
                            messages=processed_messages,
                            tools=None,
                            model=active_model,
                            max_tokens=max_tokens,
                            temperature=temperature,
                            on_content_delta=on_delta
                        )
                    except Exception as e:
                        api_logger.error(f"[LLM Proxy] Error in provider stream: {e}")
                    finally:
                        await queue.put(None) # Sentinel

                task = asyncio.create_task(run_chat())
                
                while True:
                    item = await queue.get()
                    if item is None:
                        break
                    text_delta, sse_data = item
                    full_response += text_delta
                    yield sse_data
                    
                yield "data: [DONE]\n\n"
                # After stream finishes, harvest the conversation
                asyncio.create_task(asyncio.to_thread(_harvest_dream_shadow, config, user_msg, full_response))
            
            return StreamingResponse(generate(), media_type="text/event-stream")
        else:
            response = await provider.chat(
                messages=processed_messages,
                tools=None,
                model=active_model,
                max_tokens=max_tokens,
                temperature=temperature
            )
            
            ans = {
                "id": f"chatcmpl-{uuid.uuid4().hex}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": active_model,
                "choices": [{
                    "index": 0,
                    "message": {"role": "assistant", "content": response.content},
                    "finish_reason": response.finish_reason
                }],
                "usage": response.usage or {}
            }
            
            # Harvest immediately for non-streaming
            asyncio.create_task(asyncio.to_thread(_harvest_dream_shadow, config, user_msg, response.content))
            return ans
            
    except Exception as e:
        api_logger.error(f"[LLM Proxy] Error calling provider: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
