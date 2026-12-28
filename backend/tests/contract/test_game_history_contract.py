"""Contract tests del récord y el historial de partidas terminadas."""

from __future__ import annotations

import datetime as dt

import pytest

URL = "/api/v1/games/history"
EMPTY = {"wins": 0, "losses": 0, "games": [], "has_more": False}


def _day(day: int) -> dt.datetime:
    return dt.datetime(2026, 12, day, 12, tzinfo=dt.timezone.utc)


@pytest.fixture
def add_game(seed_session):
    """Guarda una partida del usuario sin pasar por el motor."""

    def _add(game_id, user_id, user_score, rival_score, *, home=True, over=True, at=None):
        from app.models import GameSession

        seed_session.add(
            GameSession(
                id=game_id,
                home_user_id=user_id if home else "CPU_BOT",
                away_user_id="CPU_BOT" if home else user_id,
                score_home=user_score if home else rival_score,
                score_away=rival_score if home else user_score,
                state_data={
                    "mode": "PVE",
                    "is_game_over": over,
                    "rival_team_name": f"Rival de {game_id}",
                },
            )
        )
        seed_session.flush()
        # UPDATE explícito: en el INSERT, un None dispararía el default de la columna.
        seed_session.query(GameSession).filter(GameSession.id == game_id).update(
            {"updated_at": at}
        )
        seed_session.commit()

    return _add


@pytest.fixture
def me(register_user):
    user = register_user("history_me")
    return {**user, "headers": {"Authorization": f"Bearer {user['token']}"}}


def test_sin_token_401(client):
    assert client.get(URL).status_code == 401


def test_cuenta_nueva_empieza_en_cero(client, me):
    resp = client.get(URL, headers=me["headers"])
    assert resp.status_code == 200
    assert resp.json() == EMPTY


def test_partida_terminada_por_el_motor_aparece_en_el_historial(
    client, game_factory, mutate_game, seed_session
):
    from app.models import GameSession

    ctx = game_factory()
    # Alta de la 9.ª con el local muy arriba: al tercer out termina el partido.
    mutate_game(
        ctx["game_id"],
        columns={"current_inning": 9, "outs": 2, "score_home": 90, "score_away": 1},
        state={},
    )
    assert client.get(URL, headers=ctx["headers"]).json() == EMPTY

    for _ in range(300):
        pitch = client.post(
            f"/api/v1/games/{ctx['game_id']}/pitch",
            json={"pitch_type": "FF", "zone": 5},
            headers=ctx["headers"],
        )
        assert pitch.status_code == 200, pitch.text
        seed_session.expire_all()
        game = seed_session.get(GameSession, ctx["game_id"])
        if game.state_data["is_game_over"]:
            break
    else:
        pytest.fail("la partida no terminó")

    body = client.get(URL, headers=ctx["headers"]).json()
    assert (body["wins"], body["losses"]) == (1, 0)
    [entry] = body["games"]
    assert entry["id"] == ctx["game_id"]
    assert entry["mode"] == "PVE"
    assert entry["rival_name"] == ctx["roster"]["team"].name
    assert entry["won"] is True
    assert (entry["user_score"], entry["rival_score"]) == (90, game.score_away)
    assert entry["finished_at"] is not None


@pytest.mark.parametrize("home", [True, False])
def test_resultado_visto_por_el_usuario_en_casa_y_de_visitante(client, me, add_game, home):
    add_game("ganada", me["user_id"], 5, 2, home=home, at=_day(2))
    add_game("perdida", me["user_id"], 3, 4, home=home, at=_day(1))

    body = client.get(URL, headers=me["headers"]).json()
    assert (body["wins"], body["losses"]) == (1, 1)
    assert [
        (g["id"], g["won"], g["user_score"], g["rival_score"]) for g in body["games"]
    ] == [("ganada", True, 5, 2), ("perdida", False, 3, 4)]


def test_no_cuenta_pendientes_ni_partidas_ajenas(client, me, add_game):
    add_game("pendiente", me["user_id"], 5, 2, over=False, at=_day(1))
    add_game("ajena", "otro-usuario", 5, 2, at=_day(1))
    assert client.get(URL, headers=me["headers"]).json() == EMPTY


def test_pagina_todo_el_historial_del_mas_reciente_al_mas_antiguo(client, me, add_game):
    add_game("sin_fecha", me["user_id"], 1, 0, at=None)
    for day in (3, 1, 2):
        add_game(f"dia_{day}", me["user_id"], 1, 0, at=_day(day))

    first = client.get(URL, params={"limit": 2}, headers=me["headers"]).json()
    second = client.get(URL, params={"limit": 2, "offset": 2}, headers=me["headers"]).json()

    assert [g["id"] for g in first["games"]] == ["dia_3", "dia_2"]
    assert [g["id"] for g in second["games"]] == ["dia_1", "sin_fecha"]
    assert (first["has_more"], second["has_more"]) == (True, False)
    assert second["games"][-1]["finished_at"] is None
    # El récord siempre es el total, no el de la página.
    assert first["wins"] == second["wins"] == 4


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 51}, {"offset": -1}])
def test_paginacion_invalida_422(client, me, params):
    assert client.get(URL, params=params, headers=me["headers"]).status_code == 422
