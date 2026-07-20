from typing import Any, Dict, List
import json
import logging
import os
from pydantic import BaseModel
import litellm
from app.database import SessionLocal
from app.repositories.sqlalchemy_repos import SQLAlchemyLLMProviderRepository

logger = logging.getLogger("agent_os")

# Disable LiteLLM logging noise
litellm.suppress_debug_info = True
litellm.drop_params = True

class ExecutionResult(BaseModel):
    content: str
    assets: List[str] = []
    usage: Dict[str, Any] = {}
    
class LlmUniversal:
    @staticmethod
    async def execute(model_id: str, prompt: str, options: Dict[str, Any] = {}) -> ExecutionResult:
        """
        Standalone LLM Executor for Agent OS using LiteLLM.
        """
        db = SessionLocal()
        try:
            provider_repo = SQLAlchemyLLMProviderRepository(db)
            active_provider = await provider_repo.get_active()
            
            if not active_provider:
                raise ValueError("No active LLM provider configured in Settings.")
                
            api_key = active_provider.api_key
            # if not api_key:
            #     # Fallback to standard env vars based on provider name
            #     env_key = f"{active_provider.provider_name.upper()}_API_KEY"
            #     api_key = os.environ.get(env_key)

            if not api_key and active_provider.provider_name not in ['ollama', 'vllm', 'custom', 'nanomate']:
                raise ValueError(f"大语言模型供应商 '{active_provider.provider_name}' 的 API Key 未在设置中配置，请进入管理后台完善设置。")
            
            # Setup litellm kwargs
            kwargs = {}
            if api_key:
                kwargs["api_key"] = api_key
            
            if active_provider.api_base:
                kwargs["api_base"] = active_provider.api_base
            
            # Resolve actual model
            actual_model = model_id or active_provider.default_model or "gpt-3.5-turbo"
            provider_name = active_provider.provider_name
            
            # Auto-prefix logic for LiteLLM
            if provider_name in ['openrouter', 'siliconflow', 'volcengine', 'dashscope', 'gemini', 'moonshot', 'deepseek', 'minimax', 'custom']:
                prefix = f"{provider_name}/"
                if not actual_model.startswith(prefix):
                    actual_model = f"{prefix}{actual_model}"
            elif provider_name == 'zhipu':
                if not actual_model.startswith('zai/'):
                    actual_model = f"zai/{actual_model}"
            elif provider_name in ['ollama', 'nanomate']:
                if not actual_model.startswith('ollama/'):
                    actual_model = f"ollama/{actual_model}"
            # anthropic and openai are handled natively by their standard model names
            
            is_json = options.get("response_format", {}).get("type") == "json_object"
            if is_json:
                kwargs["response_format"] = { "type": "json_object" }
                
            messages = [{"role": "user", "content": prompt}]
            temperature = options.get("temperature", 0.7)
            
            logger.info(f"Executing {actual_model} via LiteLLM ({provider_name})")
            
            response = await litellm.acompletion(
                model=actual_model,
                messages=messages,
                temperature=temperature,
                **kwargs
            )
            
            content_text = response.choices[0].message.content or "{}"
            
            usage = {}
            if hasattr(response, "usage") and response.usage:
                usage = {
                    "input": getattr(response.usage, "prompt_tokens", 0),
                    "output": getattr(response.usage, "completion_tokens", 0)
                }
                
            return ExecutionResult(
                content=content_text,
                assets=[],
                usage=usage
            )
        except litellm.exceptions.BadRequestError as e:
            logger.error(f"LiteLLM BadRequestError: {str(e)}")
            raise ValueError(f"大语言模型请求失败: {str(e)}")
        except litellm.exceptions.AuthenticationError as e:
            logger.error(f"LiteLLM AuthenticationError: {str(e)}")
            raise ValueError("大语言模型鉴权失败，请检查设置中的 API Key 是否正确。")
        except litellm.exceptions.RateLimitError as e:
            logger.error(f"LiteLLM RateLimitError: {str(e)}")
            raise ValueError("大语言模型响应限流（Rate Limit），请稍后再试。")
        except Exception as e:
            logger.error(f"Error during LLM Universal execution: {str(e)}")
            raise ValueError(f"系统执行异常: {str(e)}")
        finally:
            db.close()
