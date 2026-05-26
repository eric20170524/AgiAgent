from typing import List, Dict
from fastapi import WebSocket
import logging

logger = logging.getLogger("ws_agent")

class ConnectionManager:
    def __init__(self):
        # Map websocket to its current session_id (if any)
        self.active_connections: List[WebSocket] = []
        self.session_map: Dict[str, WebSocket] = {}

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        # Remove from session_map
        sessions_to_remove = [k for k, v in self.session_map.items() if v == websocket]
        for k in sessions_to_remove:
            del self.session_map[k]

    def register_session(self, session_id: str, websocket: WebSocket):
        self.session_map[session_id] = websocket

    async def send_to_session(self, message: dict, session_id: str):
        websocket = self.session_map.get(session_id)
        if websocket:
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error(f"Failed to send message to session {session_id}: {e}")

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                pass

manager = ConnectionManager()
