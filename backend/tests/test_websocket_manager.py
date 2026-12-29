"""Un cliente caído no puede afectar a los avisos ni a la jugada ya guardada."""

import asyncio

import pytest

from app.engine.websocket_manager import ConnectionManager


class _Socket:
    def __init__(self, *, broken: bool = False):
        self.broken = broken
        self.sent: list[object] = []

    async def accept(self) -> None: ...

    async def send_json(self, data: object) -> None:
        if self.broken:
            raise RuntimeError("socket cerrado")
        self.sent.append(data)


def _room(*sockets):
    manager = ConnectionManager()

    async def _connect():
        for index, socket in enumerate(sockets):
            await manager.connect(socket, "g1", f"user_{index}")

    asyncio.run(_connect())
    return manager


@pytest.mark.parametrize("view", [False, True], ids=["to_game", "to_game_view"])
def test_conexion_caida_no_interrumpe_el_aviso_y_se_retira(view):
    dead, alive = _Socket(broken=True), _Socket()
    manager = _room(dead, alive)

    if view:
        asyncio.run(manager.broadcast_to_game_view("g1", lambda user: {"for": user}))
        assert alive.sent == [{"for": "user_1"}]
    else:
        asyncio.run(manager.broadcast_to_game("g1", {"type": "X"}))
        assert alive.sent == [{"type": "X"}]

    assert [ws for ws, _ in manager.active_connections["g1"]] == [alive]


def test_un_error_al_construir_el_aviso_no_se_oculta():
    manager = _room(_Socket())

    def _fail(_user):
        raise KeyError("state")

    with pytest.raises(KeyError):
        asyncio.run(manager.broadcast_to_game_view("g1", _fail))
