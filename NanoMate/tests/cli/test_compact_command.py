import pytest
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from nanobot.agent.loop import AgentLoop
from nanobot.bus.queue import MessageBus
from nanobot.providers.base import LLMResponse
from nanobot.bus.events import InboundMessage


class TestCompactCommand:
    """Test the /compact slash command implementation and behaviors."""

    @staticmethod
    def _make_loop(tmp_path: Path):
        bus = MessageBus()
        provider = MagicMock()
        provider.get_default_model.return_value = "test-model"
        provider.estimate_prompt_tokens.return_value = (10_000, "test")
        loop = AgentLoop(
            bus=bus,
            provider=provider,
            workspace=tmp_path,
            model="test-model",
            context_window_tokens=1,
        )
        loop.provider.chat_with_retry = AsyncMock(return_value=LLMResponse(content="ok", tool_calls=[]))
        loop.tools.get_definitions = MagicMock(return_value=[])
        return loop

    @pytest.mark.asyncio
    async def test_compact_command_already_compact(self, tmp_path: Path) -> None:
        """When there are no new messages to consolidate, /compact should report already compact."""
        loop = self._make_loop(tmp_path)
        session = loop.sessions.get_or_create("cli:test")
        session.last_consolidated = 0
        loop.sessions.save(session)

        # Trigger /compact
        msg = InboundMessage(channel="cli", sender_id="user", chat_id="test", content="/compact")
        response = await loop._process_message(msg)

        assert response is not None
        assert "already compact" in response.content.lower()
        await loop.close_mcp()

    @pytest.mark.asyncio
    async def test_compact_command_success(self, tmp_path: Path) -> None:
        """When history has messages, /compact should successfully archive them and advance last_consolidated."""
        loop = self._make_loop(tmp_path)
        session = loop.sessions.get_or_create("cli:test")
        # Add messages
        session.add_message("user", "Hello")
        session.add_message("assistant", "Hi there")
        session.last_consolidated = 0
        loop.sessions.save(session)

        # Mock archive_messages to return True (success)
        mock_archive = AsyncMock(return_value=True)
        loop.memory_consolidator.archive_messages = mock_archive

        msg = InboundMessage(channel="cli", sender_id="user", chat_id="test", content="/compact")
        response = await loop._process_message(msg)

        assert response is not None
        assert "compacted!" in response.content.lower()
        assert "history compacted" in response.content.lower()

        # Check that session's last_consolidated index was advanced to the end of messages
        session_after = loop.sessions.get_or_create("cli:test")
        assert session_after.last_consolidated == 2
        mock_archive.assert_awaited_once_with(session.messages, is_deep_dream=False)
        await loop.close_mcp()

    @pytest.mark.asyncio
    async def test_compact_command_failure(self, tmp_path: Path) -> None:
        """When archiving fails, /compact should report failure and not advance last_consolidated."""
        loop = self._make_loop(tmp_path)
        session = loop.sessions.get_or_create("cli:test")
        # Add messages
        session.add_message("user", "Hello")
        session.add_message("assistant", "Hi there")
        session.last_consolidated = 0
        loop.sessions.save(session)

        # Mock archive_messages to return False (failure)
        mock_archive = AsyncMock(return_value=False)
        loop.memory_consolidator.archive_messages = mock_archive

        msg = InboundMessage(channel="cli", sender_id="user", chat_id="test", content="/compact")
        response = await loop._process_message(msg)

        assert response is not None
        assert "failed" in response.content.lower()

        # Check that session's last_consolidated remains 0
        session_after = loop.sessions.get_or_create("cli:test")
        assert session_after.last_consolidated == 0
        await loop.close_mcp()
