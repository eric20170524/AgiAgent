import asyncio
from typing import Optional

from app.utils.logger import service_logger
from ..core import CommandResult
from ..base import BaseNanobotCLI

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
            if "api_key" in data and data["api_key"]:
                ak = data["api_key"]
                data["api_key"] = ak[:4] + "......" + ak[-4:] if len(ak) > 8 else "********"
            return data
        
        return await asyncio.to_thread(_get)

    async def provider_update(self, provider_name: str, config_updates: dict) -> CommandResult:
        """更新供应商配置"""
        def _update():
            from nanobot.config.loader import load_config, save_config
            DEFAULT_API_BASES = {"openai": "https://api.openai.com/v1", "gemini": "https://generativelanguage.googleapis.com/v1beta/openai", "deepseek": "https://api.deepseek.com/v1", "openrouter": "https://openrouter.ai/api/v1", "aihubmix": "https://aihubmix.com/v1", "siliconflow": "https://api.siliconflow.cn/v1", "volcengine": "https://ark.cn-beijing.volces.com/api/v3", "openai_codex": "https://chatgpt.com/backend-api", "moonshot": "https://api.moonshot.ai/v1", "minimax": "https://api.minimax.chat/v1"}
            try:
                config = load_config()
                name = provider_name.lower()
                
                if name not in config.providers.model_fields:
                    return CommandResult(success=False, output="", error=f"Unknown provider: {provider_name}")
                    
                if "api_key" in config_updates and config_updates["api_key"]:
                    ak = config_updates["api_key"]
                    if "......" in ak or "********" in ak:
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

    async def provider_test(self, provider_name: str) -> CommandResult:
        """测试供应商连接"""
        from nanobot.config.loader import load_config
        from litellm import acompletion
        from nanobot.providers.registry import find_by_name
        try:
            config = await asyncio.to_thread(load_config)
            name = provider_name.lower()
            
            if name not in config.providers.model_fields:
                return CommandResult(success=False, output="", error=f"Unknown provider: {provider_name}")
                
            spec = find_by_name(name)
            if not spec:
                return CommandResult(success=False, output="", error=f"Provider {provider_name} registry spec not found")
            
            # Use the configured model if available, otherwise fallback to gpt-3.5-turbo
            test_model = "gpt-3.5-turbo"
            p_config = getattr(config.providers, name, None)
            if p_config and p_config.model:
                test_model = p_config.model
                
            if spec.litellm_prefix:
                # If the configured model already has the prefix, don't duplicate it
                if not any(test_model.startswith(prefix) for prefix in spec.skip_prefixes):
                    test_model = f"{spec.litellm_prefix}/{test_model}"
            kwargs = {}
            api_key = getattr(p_config, "api_key", None)
            if not api_key:
                api_key = config.get_api_key(test_model)
            if api_key:
                kwargs["api_key"] = api_key

            api_base = getattr(p_config, "api_base", None)
            if not api_base:
                api_base = config.get_api_base(test_model)
            if api_base:
                kwargs["api_base"] = api_base

            p = config.get_provider(test_model)
            if p and getattr(p, "extra_headers", None):
                kwargs["extra_headers"] = p.extra_headers
            try:
                res = await asyncio.wait_for(acompletion(model=test_model, messages=[{"role": "user", "content": "hi"}], max_tokens=1, drop_params=True, **kwargs), timeout=15.0)
                return CommandResult(success=True, output="Connection successful")
            except Exception as e:
                return CommandResult(success=False, output="", error=f"Connection failed: {str(e)}")
        except Exception as e:
            return CommandResult(success=False, output="", error=str(e))
