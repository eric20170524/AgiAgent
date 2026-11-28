import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from typer.testing import CliRunner

from nanobot.bus.events import OutboundMessage
from nanobot.cli.commands import app

runner = CliRunner()


def test_consume_outbound_exception_safety():
    """Test that _consume_outbound handles rendering exceptions safely and unlocks the terminal."""
    # 1. Mock prompt session to input 'test-input' and then exit with EOF
    mock_prompt = MagicMock()
    mock_prompt.prompt_async = AsyncMock(side_effect=["test-input", EOFError()])
    
    # 2. Mock StreamRenderer so its on_delta method raises an exception
    mock_renderer_inst = MagicMock()
    mock_renderer_inst.on_delta = AsyncMock(side_effect=ValueError("Simulated renderer error"))
    mock_renderer_inst.streamed = False
    mock_renderer_inst.close = AsyncMock()
    
    # 3. Mock MessageBus
    mock_bus_inst = MagicMock()
    mock_bus_inst.publish_inbound = AsyncMock()
    
    # Simple list-based queue for outbound messages to simulate stream delta then sleep
    messages = [
        OutboundMessage(channel="cli", chat_id="test", content="some delta", metadata={"_stream_delta": True})
    ]
    
    async def mock_consume():
        if messages:
            return messages.pop(0)
        try:
            await asyncio.sleep(10)
            raise asyncio.TimeoutError()
        except asyncio.CancelledError:
            raise
            
    mock_bus_inst.consume_outbound = mock_consume
    
    # 4. Mock AgentLoop
    mock_loop_inst = MagicMock()
    mock_loop_inst.run = AsyncMock()
    mock_loop_inst.stop = MagicMock()
    mock_loop_inst.close_mcp = AsyncMock()
    mock_loop_inst.sessions = MagicMock()
    mock_loop_inst.channels_config = None
    
    with patch("nanobot.cli.commands._PROMPT_SESSION", mock_prompt), \
         patch("nanobot.cli.commands.patch_stdout"), \
         patch("nanobot.cli.commands.StreamRenderer", return_value=mock_renderer_inst), \
         patch("nanobot.bus.queue.MessageBus", return_value=mock_bus_inst), \
         patch("nanobot.agent.loop.AgentLoop", return_value=mock_loop_inst), \
         patch("nanobot.cli.commands._load_runtime_config"), \
         patch("nanobot.cli.commands.sync_workspace_templates"), \
         patch("nanobot.cli.commands._make_provider"), \
         patch("nanobot.cli.commands._init_prompt_session"), \
         patch("nanobot.cli.commands._flush_pending_tty_input"):
         
        # Run the 'agent' command in Typer runner
        result = runner.invoke(app, ["agent"])
        
        # Verify that the command exited cleanly with 0
        assert result.exit_code == 0
        # Check that the exception didn't crash the terminal loop
        assert "Goodbye!" in result.stdout


def test_deadlock_detection_on_agent_loop_crash():
    """Test that active deadlock detection detects agent loop crashes and unlocks the terminal."""
    # 1. Mock prompt session to input 'test-input' and then exit with EOF
    mock_prompt = MagicMock()
    mock_prompt.prompt_async = AsyncMock(side_effect=["test-input", EOFError()])
    
    # 2. Mock MessageBus
    mock_bus_inst = MagicMock()
    mock_bus_inst.publish_inbound = AsyncMock()
    
    # consume_outbound will raise TimeoutError so the loop waits
    async def mock_consume_hang():
        await asyncio.sleep(10)
        raise asyncio.TimeoutError()
    mock_bus_inst.consume_outbound = mock_consume_hang
    
    # 3. Mock AgentLoop. Its run() method will raise an exception (crash!)
    mock_loop_inst = MagicMock()
    mock_loop_inst.run = AsyncMock(side_effect=RuntimeError("Fatal agent loop crash"))
    mock_loop_inst.stop = MagicMock()
    mock_loop_inst.close_mcp = AsyncMock()
    mock_loop_inst.sessions = MagicMock()
    mock_loop_inst.channels_config = None
    
    with patch("nanobot.cli.commands._PROMPT_SESSION", mock_prompt), \
         patch("nanobot.cli.commands.patch_stdout"), \
         patch("nanobot.bus.queue.MessageBus", return_value=mock_bus_inst), \
         patch("nanobot.agent.loop.AgentLoop", return_value=mock_loop_inst), \
         patch("nanobot.cli.commands._load_runtime_config"), \
         patch("nanobot.cli.commands.sync_workspace_templates"), \
         patch("nanobot.cli.commands._make_provider"), \
         patch("nanobot.cli.commands._init_prompt_session"), \
         patch("nanobot.cli.commands._flush_pending_tty_input"):
         
        result = runner.invoke(app, ["agent"])
        
        assert result.exit_code == 0
        # The stdout should contain the error message printed by our deadlock detector
        assert "Error: Agent core processing loop terminated with exception" in result.stdout
        assert "Fatal agent loop" in result.stdout
        assert "crash" in result.stdout
        assert "Goodbye!" in result.stdout
