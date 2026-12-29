import logging
from typing import Dict, List, Tuple, Callable, Protocol

logger = logging.getLogger(__name__)


class WSConnection(Protocol):
    """
    Contrato mínimo que el motor exige a una conexión WebSocket.

    Depender de este Protocol (en lugar de importar ``fastapi.WebSocket``) hace
    que ``websocket_manager`` —y por tanto el engine— no dependa de FastAPI.
    La instancia real de FastAPI (``fastapi.WebSocket``) satisface este
    Protocol estructuralmente (tiene ``accept()`` y ``send_json()``).
    """

    async def accept(self) -> None: ...

    async def send_json(self, data: object) -> None: ...


class ConnectionManager:
    def __init__(self):
        # game_id -> Lista de (WebSocket, user_id) activos (Jugador Local y Visitante)
        self.active_connections: Dict[str, List[Tuple[WSConnection, str]]] = {}

    async def connect(self, websocket: WSConnection, game_id: str, user_id: str):
        await websocket.accept()
        if game_id not in self.active_connections:
            self.active_connections[game_id] = []
        self.active_connections[game_id].append((websocket, user_id))

    def disconnect(self, websocket: WSConnection, game_id: str):
        if game_id in self.active_connections:
            self.active_connections[game_id] = [
                (ws, uid) for ws, uid in self.active_connections[game_id] if ws is not websocket
            ]
            if not self.active_connections[game_id]:
                del self.active_connections[game_id]

    async def _send(self, connection: WSConnection, game_id: str, payload: dict) -> None:
        """
        Envía a un cliente; si su conexión ya se cayó, la retira y sigue.

        Los avisos salen DESPUÉS de confirmar la jugada: un envío fallido no
        puede convertir en error una jugada guardada ni dejar sin aviso al resto.
        El cliente recibe el estado completo al reconectarse.
        """
        try:
            await connection.send_json(payload)
        except Exception as error:  # noqa: BLE001 - el tipo depende del servidor ASGI
            logger.info("WS envio fallido, se retira la conexion: game=%s (%r)", game_id, error)
            self.disconnect(connection, game_id)

    async def broadcast_to_game(self, game_id: str, message: dict):
        """Envia un evento en JSON a todos los jugadores conectados a la sala del partido."""
        for connection, _ in list(self.active_connections.get(game_id, [])):
            await self._send(connection, game_id, message)

    async def broadcast_to_game_view(self, game_id: str, build_message: Callable[[str], dict | None]):
        """
        Envía un evento en JSON PERO calculando un payload distinto por destinatario.
        ``build_message(user_id)`` recibe el user_id de cada cliente conectado y
        retorna el dict que se le enviará (o ``None`` para omitirlo).

        Es el canal correcto para mensajes que incluyen ``state_data`` sujeto a
        Fog of War: permite sanitizar la información por jugador.
        """
        for connection, user_id in list(self.active_connections.get(game_id, [])):
            payload = build_message(user_id)
            if payload is not None:
                await self._send(connection, game_id, payload)


# Instancia global para ser utilizada en los routers
manager = ConnectionManager()
