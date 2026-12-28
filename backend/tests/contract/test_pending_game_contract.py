"""Contract tests para retomar una partida sin terminar tras volver a entrar."""

from __future__ import annotations

import datetime as dt

URL = "/api/v1/games/pending"


def _clone_game(session, source_id, new_id, *, updated_at, **columns):
    """Otra partida del mismo usuario, con fecha controlada."""
    from app.models import GameSession

    source = session.get(GameSession, source_id)
    data = {
        "home_user_id": source.home_user_id,
        "away_user_id": source.away_user_id,
        "state_data": dict(source.state_data),
        **columns,
    }
    session.add(GameSession(id=new_id, **data))
    session.flush()
    # UPDATE explícito: en el INSERT, un None dispararía el default de la columna.
    session.query(GameSession).filter(GameSession.id == new_id).update(
        {"updated_at": updated_at}
    )
    session.commit()


def test_sin_partidas_devuelve_null(client, register_user):
    me = register_user("pending_none")
    resp = client.get(URL, headers={"Authorization": f"Bearer {me['token']}"})
    assert resp.status_code == 200
    assert resp.json() is None


def test_sin_token_401(client):
    assert client.get(URL).status_code == 401


def test_nuevo_login_recupera_la_partida_con_el_mismo_marcador(
    client, game_factory, mutate_game
):
    ctx = game_factory("pending_relogin")
    mutate_game(
        ctx["game_id"],
        columns={
            "current_inning": 4,
            "is_top_inning": False,
            "outs": 2,
            "balls": 3,
            "strikes": 1,
            "score_home": 5,
            "score_away": 2,
        },
        state={"current_pitch": {"pitch_type": "FF", "zone": 7}},
    )

    login = client.post(
        "/api/v1/auth/login",
        data={"username": "pending_relogin", "password": "Passw0rd!x"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    resp = client.get(URL, headers=headers)

    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == ctx["game_id"]
    assert (body["score_home"], body["score_away"]) == (5, 2)
    assert (body["current_inning"], body["is_top_inning"]) == (4, False)
    assert (body["outs"], body["balls"], body["strikes"]) == (2, 3, 1)
    assert body["state_data"]["user_role"] == "HOME"
    # El humano batea: el picheo de la CPU sigue oculto.
    assert body["state_data"]["current_pitch"] == {
        "has_pitched": True,
        "pitch_type": None,
        "zone": None,
    }


def test_partida_terminada_no_se_ofrece(client, game_factory, mutate_game):
    ctx = game_factory()
    mutate_game(ctx["game_id"], state={"is_game_over": True})
    assert client.get(URL, headers=ctx["headers"]).json() is None


def test_no_expone_la_partida_de_otro_usuario(client, game_factory, register_user):
    game_factory()
    other = register_user("pending_other")
    resp = client.get(URL, headers={"Authorization": f"Bearer {other['token']}"})
    assert resp.json() is None


def test_encuentra_la_partida_como_visitante(client, game_factory, seed_session):
    from app.models import GameSession

    ctx = game_factory()
    game = seed_session.get(GameSession, ctx["game_id"])
    game.home_user_id, game.away_user_id = "CPU_BOT", ctx["me"]["user_id"]
    seed_session.commit()

    body = client.get(URL, headers=ctx["headers"]).json()
    assert body["id"] == ctx["game_id"]
    assert body["state_data"]["user_role"] == "AWAY"


def test_elige_la_ultima_jugada_y_deja_al_final_las_que_no_tienen_fecha(
    client, game_factory, mutate_game, seed_session
):
    ctx = game_factory()
    past = dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc)
    future = dt.datetime(2100, 1, 1, tzinfo=dt.timezone.utc)
    _clone_game(seed_session, ctx["game_id"], "game_antigua", updated_at=past)
    _clone_game(seed_session, ctx["game_id"], "game_sin_fecha", updated_at=None)
    _clone_game(seed_session, ctx["game_id"], "game_reciente", updated_at=future)

    expected = ["game_reciente", ctx["game_id"], "game_antigua", "game_sin_fecha"]
    for game_id in expected:
        assert client.get(URL, headers=ctx["headers"]).json()["id"] == game_id
        # Al terminarla, se ofrece la siguiente.
        mutate_game(game_id, state={"is_game_over": True})
    assert client.get(URL, headers=ctx["headers"]).json() is None


def test_jugar_actualiza_la_fecha_de_la_partida(client, game_factory, seed_session):
    from app.models import GameSession

    ctx = game_factory()
    game = seed_session.get(GameSession, ctx["game_id"])
    old = dt.datetime(2020, 1, 1)
    game.updated_at = old
    seed_session.commit()

    pitch = client.post(
        f"/api/v1/games/{ctx['game_id']}/pitch",
        json={"pitch_type": "IBB", "zone": 5},
        headers=ctx["headers"],
    )
    assert pitch.status_code == 200

    seed_session.expire_all()
    assert seed_session.get(GameSession, ctx["game_id"]).updated_at > old
