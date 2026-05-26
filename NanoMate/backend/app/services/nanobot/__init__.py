"""
NanoMate CLI Service - 命令执行器

负责执行 nanobot CLI 命令并返回结果
"""

from typing import Optional

from .core import CommandResult
from .base import BaseNanobotCLI
from .api.agent import AgentMixin
from .api.gateway import GatewayMixin
from .api.channel import ChannelMixin
from .api.cron import CronMixin
from .api.provider import ProviderMixin
from .api.logs import LogsMixin

class NanobotCLI(AgentMixin, GatewayMixin, ChannelMixin, CronMixin, ProviderMixin, LogsMixin):
    """Nanobot CLI 命令执行器"""
    pass

# 全局实例
_cli = NanobotCLI()

def get_cli() -> NanobotCLI:
    """获取 CLI 实例"""
    return _cli
