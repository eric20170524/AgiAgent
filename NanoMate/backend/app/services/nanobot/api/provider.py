import asyncio
import os
from typing import Any, Optional

from app.utils.logger import service_logger
from ..core import CommandResult
from ..base import BaseNanobotCLI


DEFAULT_API_BASES: dict[str, str] = {
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "deepseek": "https://api.deepseek.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "aihubmix": "https://aihubmix.com/v1",
    "siliconflow": "https://api.siliconflow.cn/v1",
    "volcengine": "https://ark.cn-beijing.volces.com/api/v3",
    "openai_codex": "https://chatgpt.com/backend-api",
    "moonshot": "https://api.moonshot.ai/v1",
    "minimax": "https://api.minimax.chat/v1",
}

DEFAULT_TEST_MODELS: dict[str, str] = {
    "openrouter": "meta-llama/llama-3.1-8b-instruct",
    "minimax": "MiniMax-M2.7",
    "vertexai": "gemini-2.5-flash",
    "gemini": "gemini-2.5-flash",
    "deepseek": "deepseek-chat",
    "anthropic": "claude-3-5-haiku-latest",
    "openai": "gpt-4o-mini",
    "zhipu": "glm-4-flash",
    "dashscope": "qwen-turbo",
    "moonshot": "moonshot-v1-8k",
    "mistral": "mistral-small-latest",
    "groq": "llama-3.1-8b-instant",
    "siliconflow": "Qwen/Qwen2.5-7B-Instruct",
    "aihubmix": "gpt-4o-mini",
    "volcengine": "doubao-1-5-lite-32k-250115",
    "ollama": "qwen3.5:9b",
}


def _is_masked_secret(value: str) -> bool:
    return "......" in value or "********" in value


def _resolve_test_model(spec: Any, raw_model: str) -> str:
    """Normalize and prefix a model name for LiteLLM connection testing."""
    import litellm

    model = raw_model.strip()
    if spec.name == "openrouter":
        # Already LiteLLM-prefixed: openrouter/<vendor>/<model>
        if model.startswith("openrouter/") and model.count("/") >= 2:
            return model
        # Bare OpenAI model names hit LiteLLM's open_ai_chat_completion_models branch
        # before openrouter, causing OpenrouterConfig's top-level `usage` field to
        # fail in AsyncCompletions.create().
        if "/" not in model and model in litellm.open_ai_chat_completion_models:
            model = f"openai/{model}"
        return f"openrouter/{model}"

    if spec.strip_model_prefix:
        model = model.split("/")[-1]
    elif "/" in model and spec.litellm_prefix:
        prefix, remainder = model.split("/", 1)
        if prefix.lower().replace("-", "_") == spec.name:
            model = f"{spec.litellm_prefix}/{remainder}"

    if spec.name in ("custom", "ovms"):
        return model if model.startswith("openai/") else f"openai/{model}"

    if spec.litellm_prefix:
        model_lower = model.lower()
        skip = tuple(p.lower() for p in spec.skip_prefixes)
        if not any(model_lower.startswith(p) for p in skip):
            model = f"{spec.litellm_prefix}/{model}"

    return model


class ProviderMixin(BaseNanobotCLI):
    async def provider_login(self, provider: str) -> CommandResult:
        """OAuth 登录"""
        return await self._run_command_async(["provider", "login", provider], timeout=120)

    async def provider_get(self, provider_name: str) -> dict:
        """获取供应商配置"""
        def _get():
            from nanobot.config.loader import load_config
            config = load_config()
            name = provider_name.lower()
            
            if name not in config.providers.model_fields:
                return {"error": f"Unknown provider: {provider_name}"}
                
            provider_config = getattr(config.providers, name, None)
            if not provider_config:
                return {"error": f"Provider not found: {provider_name}"}
                
            data = provider_config.model_dump(by_alias=True, mode="json")
            for key_field in ("apiKey", "api_key"):
                if key_field in data and data[key_field]:
                    ak = data[key_field]
                    data[key_field] = ak[:4] + "......" + ak[-4:] if len(ak) > 8 else "********"
            return data
        
        return await asyncio.to_thread(_get)

    async def provider_update(self, provider_name: str, config_updates: dict) -> CommandResult:
        """更新供应商配置"""
        def _update():
            from nanobot.config.loader import load_config, save_config
            try:
                config = load_config()
                name = provider_name.lower()
                
                if name not in config.providers.model_fields:
                    return CommandResult(success=False, output="", error=f"Unknown provider: {provider_name}")
                    
                if "api_key" in config_updates and config_updates["api_key"]:
                    ak = config_updates["api_key"]
                    if _is_masked_secret(ak):
                        config_updates.pop("api_key")
                        
                if "api_key" in config_updates and config_updates["api_key"]:
                    if "api_base" not in config_updates or not config_updates.get("api_base"):
                        default_base = DEFAULT_API_BASES.get(name)
                        if default_base:
                            config_updates["api_base"] = default_base
                            
                provider_config = getattr(config.providers, name, None)
                if not provider_config:
                    return CommandResult(success=False, output="", error=f"Provider not found: {provider_name}")
                    
                for key, value in config_updates.items():
                    if hasattr(provider_config, key):
                        setattr(provider_config, key, value)
                        
                save_config(config)
                return CommandResult(success=True, output=f"Provider {provider_name} updated successfully")
            except Exception as e:
                return CommandResult(success=False, output="", error=str(e))
        
        return await asyncio.to_thread(_update)

    async def provider_clear(self, provider_name: str) -> CommandResult:
        """清除供应商配置"""
        def _clear():
            from nanobot.config.loader import load_config, save_config
            try:
                config = load_config()
                name = provider_name.lower()
                
                if name not in config.providers.model_fields:
                    return CommandResult(success=False, output="", error=f"Unknown provider: {provider_name}")
                    
                provider_config = getattr(config.providers, name, None)
                if not provider_config:
                    return CommandResult(success=True, output=f"Provider {provider_name} already cleared")
                    
                for field in provider_config.model_fields:
                    setattr(provider_config, field, "" if field != "extra_headers" else {})
                        
                save_config(config)
                return CommandResult(success=True, output=f"Provider {provider_name} cleared successfully")
            except Exception as e:
                return CommandResult(success=False, output="", error=str(e))
        
        return await asyncio.to_thread(_clear)

    async def provider_test(
        self,
        provider_name: str,
        overrides: Optional[dict[str, Any]] = None,
    ) -> CommandResult:
        """测试供应商连接"""
        from nanobot.config.loader import load_config
        from litellm import acompletion
        from nanobot.providers.registry import find_by_name
        try:
            config = await asyncio.to_thread(load_config)
            name = provider_name.lower()

            if name not in type(config.providers).model_fields:
                return CommandResult(success=False, output="", error=f"Unknown provider: {provider_name}")

            spec = find_by_name(name)
            if not spec:
                return CommandResult(success=False, output="", error=f"Provider {provider_name} registry spec not found")

            p_config = getattr(config.providers, name, None)
            overrides = overrides or {}

            submitted_model = (overrides.get("model") or "").strip() if isinstance(overrides.get("model"), str) else ""
            saved_model = (getattr(p_config, "model", None) or "").strip() if p_config else ""
            default_agent_model = ""
            if getattr(config.agents.defaults, "provider", None) == name:
                default_agent_model = (getattr(config.agents.defaults, "model", None) or "").strip()

            raw_model = (
                submitted_model
                or saved_model
                or default_agent_model
                or DEFAULT_TEST_MODELS.get(name, "gpt-4o-mini")
            )
            test_model = _resolve_test_model(spec, raw_model)

            submitted_key = (overrides.get("api_key") or "").strip() if isinstance(overrides.get("api_key"), str) else ""
            if submitted_key and not _is_masked_secret(submitted_key):
                api_key = submitted_key
            else:
                api_key = getattr(p_config, "api_key", None) or None
                if not api_key and spec.env_key:
                    api_key = os.getenv(spec.env_key) or None

            submitted_base = (overrides.get("api_base") or "").strip() if isinstance(overrides.get("api_base"), str) else ""
            api_base = submitted_base or getattr(p_config, "api_base", None) or spec.default_api_base or None

            kwargs: dict[str, Any] = {}
            if spec.litellm_kwargs:
                kwargs.update(spec.litellm_kwargs)

            if spec.name == "vertexai":
                # For Vertex AI, api_key stores the GCP project ID and api_base stores
                # the Vertex location (e.g. "us-central1" or "global"). Passing api_base
                # to LiteLLM causes InvalidUrlClientError (/generateContent).
                project = api_key or os.getenv("VERTEXAI_PROJECT") or os.getenv("GOOGLE_CLOUD_PROJECT")
                location = api_base or os.getenv("VERTEXAI_LOCATION") or spec.default_api_base or "us-central1"
                if project:
                    kwargs["vertex_project"] = project
                    os.environ.setdefault("GOOGLE_CLOUD_QUOTA_PROJECT", project)
                if location:
                    kwargs["vertex_location"] = location
            else:
                if api_key:
                    kwargs["api_key"] = api_key
                elif spec.name in ("custom", "ovms"):
                    kwargs["api_key"] = "dummy"
                if api_base and spec.pass_api_base:
                    kwargs["api_base"] = api_base

            extra_headers = overrides.get("extra_headers") or getattr(p_config, "extra_headers", None)
            if extra_headers:
                kwargs["extra_headers"] = extra_headers

            model_lower = test_model.lower()
            for pattern, model_ov in spec.model_overrides:
                if pattern in model_lower:
                    kwargs.update(model_ov)
                    break

            test_timeout = 25.0
            try:
                await asyncio.wait_for(
                    acompletion(
                        model=test_model,
                        messages=[{"role": "user", "content": "hi"}],
                        max_tokens=1,
                        drop_params=True,
                        **kwargs,
                    ),
                    timeout=test_timeout,
                )
                return CommandResult(success=True, output="Connection successful")
            except asyncio.TimeoutError:
                return CommandResult(
                    success=False,
                    output="",
                    error=f"Connection failed: Request timed out after {int(test_timeout)}s",
                )
            except Exception as e:
                detail = str(e) or type(e).__name__
                return CommandResult(success=False, output="", error=f"Connection failed: {detail}")
        except Exception as e:
            return CommandResult(success=False, output="", error=str(e))
