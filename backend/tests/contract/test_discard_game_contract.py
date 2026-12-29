"""Contract tests para descartar una partida sin terminar."""

from __future__ import annotations

import pytest

PENDING = "/api/v1/games/pending"
HISTORY = "/api/v1/games/history"


def _url(ctx) -> str:
    return f"/api/v1/games/{ctx['game_id']}"


def test_descartar_la_quita_sin_afectar_el_record(client, game_factory, seed_session):
    from app.models import GameSession

    ctx = game_factory()
    before = client.get(HISTORY, headers=ctx["headers"]).json()

    assert client.delete(_url(ctx), headers=ctx["headers"]).status_code == 204

    assert client.get(PENDING, headers=ctx["headers"]).json() is None
    assert client.get(HISTORY, headers=ctx["headers"]).json() == before
    assert (before["wins"], before["losses"], before["games"]) == (0, 0, [])
    # La fila se conserva: la telemetría la referencia.
    assert seed_session.get(GameSession, ctx["game_id"]).discarded_at is not None


def test_tras_descartar_se_ofrece_la_pendiente_anterior(client, game_factory, seed_session):
    from app.models import GameSession

    ctx = game_factory()
    source = seed_session.get(GameSession, ctx["game_id"])
    seed_session.add(
        GameSession(
            id="game_nueva",
            home_user_id=source.home_user_id,
            away_user_id=source.away_user_id,
            state_data=dict(source.state_data),
        )
    )
    seed_session.commit()
    assert client.get(PENDING, headers=ctx["headers"]).json()["id"] == "game_nueva"

    resp = client.delete("/api/v1/games/game_nueva", headers=ctx["headers"])

    assert resp.status_code == 204
    assert client.get(PENDING, headers=ctx["headers"]).json()["id"] == ctx["game_id"]


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "", None),
        ("DELETE", "", None),
        ("POST", "/pitch", {"pitch_type": "IBB", "zone": 5}),
        ("POST", "/swing", {"swing_type": "NORMAL"}),
        ("POST", "/acknowledge-pitcher-change", None),
        ("POST", "/steal", {"target_base": "2b"}),
    ],
)
def test_una_partida_descartada_ya_no_existe_para_la_api(
    client, game_factory, method, path, body
):
    ctx = game_factory()
    client.delete(_url(ctx), headers=ctx["headers"])
    resp = client.request(method, _url(ctx) + path, json=body, headers=ctx["headers"])
    assert resp.status_code == 404, resp.text


def test_una_partida_terminada_no_se_puede_descartar(client, game_factory, mutate_game):
    ctx = game_factory()
    mutate_game(
        ctx["game_id"],
        columns={"score_home": 1, "score_away": 4},
        state={"is_game_over": True},
    )
    assert client.delete(_url(ctx), headers=ctx["headers"]).status_code == 409
    assert client.get(HISTORY, headers=ctx["headers"]).json()["losses"] == 1


def test_no_se_puede_descartar_la_partida_de_otro_usuario(
    client, game_factory, register_user
):
    ctx = game_factory()
    other = register_user("discard_other")
    resp = client.delete(_url(ctx), headers={"Authorization": f"Bearer {other['token']}"})
    assert resp.status_code == 403
    assert client.get(PENDING, headers=ctx["headers"]).json()["id"] == ctx["game_id"]


def test_sin_token_401(client, game_factory):
    assert client.delete(_url(game_factory())).status_code == 401
