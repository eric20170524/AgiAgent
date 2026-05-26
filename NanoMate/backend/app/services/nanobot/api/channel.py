import asyncio
from pathlib import Path

from app.utils.logger import service_logger
from ..core import CommandResult
from ..base import BaseNanobotCLI

class ChannelMixin(BaseNanobotCLI):
    async def channel_get(self, channel_name: str) -> dict:
        """获取通道配置"""
        def _get():
            from nanobot.config.loader import load_config
            from nanobot.config.schema import ChannelsConfig
            config = load_config()
            name = channel_name.lower()
            if name not in config.channels.model_fields:
                return {"error": f"Unknown channel: {channel_name}"}
            
            channel_config = getattr(config.channels, name, None)

            if channel_config is None:
                default_channels = ChannelsConfig()
                channel_config = getattr(default_channels, name)

            try:
                data = channel_config.model_dump(mode="json")
                if name == "agentmate":
                    import json
                    raw_workspace = getattr(config, 'workspace_path', None)
                    if raw_workspace:
                        workspace_path = Path(raw_workspace).expanduser()
                    else:
                        workspace_path = Path.home() / ".nanobot" / "workspace"
                        
                    if not workspace_path.is_absolute():
                        project_root = Path(__file__).resolve().parent.parent.parent.parent.parent.parent
                        workspace_path = (project_root / workspace_path).resolve()
                    
                    pairing_info_path = workspace_path / ".keys" / "pairing_info.json"
                    if pairing_info_path.exists():
                        try:
                            with open(pairing_info_path, "r", encoding="utf-8") as f:
                                data["pairing_info"] = json.load(f)
                        except Exception:
                            pass
                return data
            except Exception as e:
                default_channels = ChannelsConfig()
                default_channel_config = getattr(default_channels, name)
                return default_channel_config.model_dump(mode="json")
        
        return await asyncio.to_thread(_get)

    async def channel_update(self, channel_name: str, config_updates: dict) -> CommandResult:
        """更新通道配置"""
        def _update():
            from nanobot.config.loader import load_config, save_config
            try:
                config = load_config()
                name = channel_name.lower()
                if name not in config.channels.model_fields:
                    return CommandResult(success=False, output="", error=f"Unknown channel: {channel_name}")
                channel_config = getattr(config.channels, name, None)
                if not channel_config:
                    return CommandResult(success=False, output="", error=f"Channel not found: {channel_name}")
                for key, value in config_updates.items():
                    if hasattr(channel_config, key):
                        setattr(channel_config, key, value)
                save_config(config)
                return CommandResult(success=True, output=f"Channel {channel_name} updated successfully")
            except Exception as e:
                return CommandResult(success=False, output="", error=str(e))
        
        return await asyncio.to_thread(_update)

    async def channel_toggle(self, channel_name: str, enabled: bool) -> CommandResult:
        """启用/禁用通道"""
        return await self.channel_update(channel_name, {"enabled": enabled})

    async def channels_status(self) -> dict:
        """获取通道状态"""
        def _get():
            from nanobot.config.loader import load_config
            import json
            
            config = load_config()
            channels = {}
            
            raw_workspace = getattr(config, 'workspace_path', None)
            if raw_workspace:
                workspace_path = Path(raw_workspace).expanduser()
            else:
                workspace_path = Path.home() / ".nanobot" / "workspace"
            
            if not workspace_path.is_absolute():
                project_root = Path(__file__).resolve().parent.parent.parent.parent.parent.parent
                workspace_path = (project_root / workspace_path).resolve()
            
            status_file = workspace_path / "channel_status.json"
            runtime_status = {}
            if status_file.exists():
                try:
                    with open(status_file, "r", encoding="utf-8") as f:
                        runtime_status = json.load(f)
                except Exception:
                    pass
                    
            for field_name in config.channels.model_fields:
                if field_name in ("send_progress", "send_tool_hints"):
                    continue
                channel_conf = getattr(config.channels, field_name, None)
                if channel_conf is None or not hasattr(channel_conf, "enabled"):
                    continue
                    
                ch_name = field_name.lower()
                is_enabled = getattr(channel_conf, "enabled", False)
                
                ch_info = {
                    "enabled": is_enabled,
                    "config": "configured" if is_enabled else "not configured"
                }
                
                if is_enabled:
                    ch_info["connected"] = runtime_status.get(ch_name, {}).get("connected", False)
                
                if ch_name == "agentmate" and is_enabled:
                    if hasattr(channel_conf, "user_id") and channel_conf.user_id:
                        ch_info["user_id"] = channel_conf.user_id
                    
                    pairing_info_path = workspace_path / ".keys" / "pairing_info.json"
                    if pairing_info_path.exists():
                        try:
                            with open(pairing_info_path, "r", encoding="utf-8") as f:
                                pairing_data = json.load(f)
                                if "pairing_pin" in pairing_data:
                                    ch_info["pairing_pin"] = pairing_data["pairing_pin"]
                                if "device_id" in pairing_data:
                                    ch_info["device_id"] = pairing_data["device_id"]
                        except Exception:
                            pass
                    
                channels[ch_name] = ch_info
            return channels
        return await asyncio.to_thread(_get)
