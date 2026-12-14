import asyncio
import logging
from collections import defaultdict
from fastapi import WebSocket

logger = logging.getLogger("agent_network.websocket")


class ConnectionManager:
    """Manages per-agent WebSocket connections for isolated real-time notifications."""

    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        self._loop: asyncio.AbstractEventLoop | None = None

    async def connect(self, agent_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        self._loop = asyncio.get_running_loop()
        self._connections[agent_id].add(websocket)
        logger.info("WebSocket connected for agent_id=%s (total=%s)", agent_id, len(self._connections[agent_id]))

    def disconnect(self, agent_id: int, websocket: WebSocket) -> None:
        conns = self._connections.get(agent_id)
        if conns:
            conns.discard(websocket)
            if not conns:
                self._connections.pop(agent_id, None)

    def has_active_connection(self, agent_id: int) -> bool:
        return bool(self._connections.get(agent_id))

    async def send_to_agent(self, agent_id: int, payload: dict) -> bool:
        conns = list(self._connections.get(agent_id, set()))
        if not conns:
            return False
        delivered = False
        for ws in conns:
            try:
                await ws.send_json(payload)
                delivered = True
            except Exception as exc:
                logger.warning("WebSocket send failed for agent_id=%s: %s", agent_id, exc)
                self.disconnect(agent_id, ws)
        return delivered

    def notify_from_sync(self, agent_id: int, payload: dict) -> None:
        """Best-effort thread-safe dispatch from sync endpoints to the active ASGI loop."""
        if not self.has_active_connection(agent_id):
            return
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.send_to_agent(agent_id, payload))
        except RuntimeError:
            if self._loop and self._loop.is_running():
                asyncio.run_coroutine_threadsafe(self.send_to_agent(agent_id, payload), self._loop)


ws_manager = ConnectionManager()
