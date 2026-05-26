import asyncio
import json
import os
import sys
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

logger = logging.getLogger("nanomate.backend.terminal")
logger.setLevel(logging.INFO)

terminal_router = APIRouter()

@terminal_router.websocket("/ws")
async def terminal_ws(websocket: WebSocket):
    logger.info("WebSocket connection initiated on /ws")
    await websocket.accept()
    from app.utils.pty_wrapper import PTYWrapper
    from pathlib import Path
    
    project_root = Path(__file__).resolve().parents[5]
    script_path = project_root / "run_nanomate.py"
    
    cmd = [sys.executable, str(script_path), "chat"]
    env = os.environ.copy()
    env["TERM"] = "xterm-256color"
    env["LANG"] = "en_US.UTF-8"
    env["LC_ALL"] = "en_US.UTF-8"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    
    pty = PTYWrapper(cmd, env=env)
    try:
        pty.spawn()
        logger.info(f"PTY spawned successfully for command: {cmd}")
    except Exception as e:
        logger.error(f"Failed to spawn PTY: {e}")
        await websocket.send_bytes(f"\r\n\033[31mFailed to start terminal: {e}\033[0m\r\n".encode('utf-8'))
        await websocket.close()
        return

    async def pty_read():
        logger.info("pty_read reader loop started")
        try:
            loop = asyncio.get_running_loop()
            while pty.isalive():
                try:
                    def _read():
                        return pty.read(4096)
                    data = await loop.run_in_executor(None, _read)
                    if not data:
                        break
                    await websocket.send_bytes(data)
                except EOFError:
                    logger.info("pty_read: EOFError encountered")
                    break
                except Exception as e:
                    logger.error(f"pty_read: exception in reading: {e}")
                    break
        finally:
            logger.info("pty_read loop exiting")
            if pty.isalive():
                pty.terminate()
            try:
                await websocket.close()
            except Exception as e:
                logger.debug(f"Error closing web socket: {e}")

    async def ws_read():
        logger.info("ws_read writer loop started")
        try:
            while pty.isalive():
                try:
                    message = await websocket.receive()
                    if message["type"] == "websocket.disconnect":
                        logger.info("ws_read: Received websocket disconnect event")
                        break
                    
                    if "text" in message:
                        msg_str = message["text"]
                        try:
                            msg_json = json.loads(msg_str)
                            if isinstance(msg_json, dict) and msg_json.get("type") == "resize":
                                logger.info(f"ws_read: Resizing PTY to {msg_json['rows']}x{msg_json['cols']}")
                                pty.resize(msg_json["rows"], msg_json["cols"])
                                continue
                        except json.JSONDecodeError:
                            pass
                        pty.write(msg_str)
                    elif "bytes" in message:
                        msg_bytes = message["bytes"]
                        pty.write(msg_bytes)
                except Exception as e:
                    logger.error(f"ws_read: exception: {e}")
                    break
        finally:
            logger.info("ws_read loop exiting")
            if pty.isalive():
                pty.terminate()

    logger.info("Creating tasks for pty_read and ws_read loops")
    task_read = asyncio.create_task(pty_read())
    task_ws = asyncio.create_task(ws_read())
    await asyncio.gather(task_read, task_ws, return_exceptions=True)
    logger.info("WebSocket terminal ws session completed.")
