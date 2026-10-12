"""Contract tests del router de sesión de juego (create/get/box-score/stats)."""

from __future__ import annotations

import pytest


def _ban(me: dict) -> dict:
    return {"Authorization": f"Bearer {me['token']}"}


def _payload(me: dict, roster: dict, **overrides) -> dict:
    payload = {
        "home_user_id": me["user_id"],
        "away_user_id": roster["team"].id,
        "game_mode": "PVE",
        "difficulty": "MEDIUM",
        "total_innings": 9,
        "player_position": "HOME",
        "home_pitcher_id": roster["pitchers"][0],
        "home_lineup": roster["lineup"][:9],
        "home_tactics_deck": ["t1", "t2", "t3", "t4", "t1"],
        "away_tactics_deck": ["t1", "t2", "t3", "t4", "t1"],
    }
    payload.update(overrides)
    return payload


def _create(client, payload, headers=None):
    return client.post("/api/v1/games/create", json=payload, headers=headers)


def test_crear_sesion_feliz(client, game_factory):
    ctx = game_factory()
    resp = client.get(f"/api/v1/games/{ctx['game_id']}", headers=ctx["headers"])
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == ctx["game_id"]
    assert body["is_top_inning"] is True
    assert body["state_data"]["user_role"] == "HOME"
    assert body["state_data"]["active_pitcher"]


def test_crear_snapshot_provenance_de_la_partida(
    client,
    game_factory,
    seed_session,
):
    """GAMEPLAY-PROVENANCE-001: create() congela catalog/ratings/rules/engine."""
    from app.engine.build import (
        ENGINE_BUILD,
        ENGINE_VERSION,
        GAMEPLAY_RULES_VERSION,
    )
    from app.models import CardCatalog, GameSession

    ctx = game_factory()
    session = seed_session.get(GameSession, ctx["game_id"])

    assert session.catalog_id is not None
    assert session.rating_model_version is not None
    assert session.rules_version == GAMEPLAY_RULES_VERSION
    assert session.engine_version == ENGINE_VERSION
    assert session.engine_build == ENGINE_BUILD

    catalog = seed_session.get(CardCatalog, session.catalog_id)
    assert catalog is not None
    # Denormalización deliberada: la partida responde el rating model sin join.
    assert session.rating_model_version == catalog.rating_model_version


def test_provenance_no_se_reinterpreta_cuando_el_activo_cambia(
    client,
    game_factory,
    seed_session,
):
    """La partida vieja conserva SU catálogo aunque el ACTIVE se promueva."""
    from app.models import CardCatalog, GameSession

    ctx = game_factory()
    session = seed_session.get(GameSession, ctx["game_id"])
    original_catalog_id = session.catalog_id
    original_ratings = session.rating_model_version

    # Promover un catálogo nuevo a ACTIVE no debe alterar la partida existente.
    old = seed_session.get(CardCatalog, original_catalog_id)
    old.status = "RETIRED"
    newer = CardCatalog(
        id="cat-provenance-nuevo",
        season=2026,
        edition_type="BASE",
        version=old.version + 1,
        status="ACTIVE",
        rating_model_version="ratings-3.0",
    )
    seed_session.add(newer)
    seed_session.commit()

    reloaded = seed_session.get(GameSession, ctx["game_id"])
    assert reloaded.catalog_id == original_catalog_id
    assert reloaded.rating_model_version == original_ratings

    seed_session.delete(newer)
    seed_session.flush()
    seed_session.get(CardCatalog, original_catalog_id).status = "ACTIVE"
    seed_session.commit()


def test_crear_rechaza_bateador_que_usuario_no_posee(
    client,
    register_user,
    roster_factory,
    seed_session,
):
    from app.models import UserCardInventory

    roster = roster_factory()
    me = register_user("ownership_batter_test")
    owned_batters = roster["lineup"][:8]
    unowned_batter = roster["lineup"][8]
    pitcher_id = roster["pitchers"][0]

    for card_id in [*owned_batters, pitcher_id]:
        seed_session.add(
            UserCardInventory(user_id=me["user_id"], card_id=card_id)
        )
    seed_session.commit()

    resp = _create(
        client,
        _payload(
            me,
            roster,
            home_pitcher_id=pitcher_id,
            home_lineup=[*owned_batters, unowned_batter],
        ),
        headers=_ban(me),
    )

    assert resp.status_code in (400, 403)


def test_crear_rechaza_pitcher_que_usuario_no_posee(
    client,
    register_user,
    roster_factory,
    seed_session,
):
    from app.models import UserCardInventory

    roster = roster_factory()
    me = register_user("ownership_pitcher_test")
    lineup = roster["lineup"][:9]
    owned_pitcher = roster["pitchers"][0]
    unowned_pitcher = roster["pitchers"][1]

    for card_id in [*lineup, owned_pitcher]:
        seed_session.add(
            UserCardInventory(user_id=me["user_id"], card_id=card_id)
        )
    seed_session.commit()

    resp = _create(
        client,
        _payload(
            me,
            roster,
            home_pitcher_id=unowned_pitcher,
            home_lineup=lineup,
        ),
        headers=_ban(me),
    )

    assert resp.status_code in (400, 403)


def test_crear_rechaza_lineup_con_bateadores_duplicados(
    client,
    register_user,
    roster_factory,
    seed_session,
):
    from app.models import UserCardInventory

    roster = roster_factory()
    me = register_user("duplicate_batter_test")
    lineup = roster["lineup"][:9]
    pitcher_id = roster["pitchers"][0]
    for card_id in [*lineup, pitcher_id]:
        seed_session.add(
            UserCardInventory(user_id=me["user_id"], card_id=card_id)
        )
    seed_session.commit()

    duplicated_lineup = [*lineup[:8], lineup[0]]
    resp = _create(
        client,
        _payload(
            me,
            roster,
            home_pitcher_id=pitcher_id,
            home_lineup=duplicated_lineup,
        ),
        headers=_ban(me),
    )

    assert resp.status_code == 400


def test_crear_rechaza_pitcher_usado_como_bateador(
    client,
    register_user,
    roster_factory,
    seed_session,
):
    from app.models import UserCardInventory

    roster = roster_factory()
    me = register_user("pitcher_as_batter_test")
    lineup = roster["lineup"][:9]
    pitcher_id = roster["pitchers"][0]
    second_pitcher_id = roster["pitchers"][1]
    for card_id in [*lineup, pitcher_id, second_pitcher_id]:
        seed_session.add(
            UserCardInventory(user_id=me["user_id"], card_id=card_id)
        )
    seed_session.commit()

    invalid_lineup = [*lineup[:8], second_pitcher_id]
    resp = _create(
        client,
        _payload(
            me,
            roster,
            home_pitcher_id=pitcher_id,
            home_lineup=invalid_lineup,
        ),
        headers=_ban(me),
    )

    assert resp.status_code == 400


def test_crear_rechaza_bateador_usado_como_pitcher(
    client,
    register_user,
    roster_factory,
    seed_session,
):
    from app.models import UserCardInventory

    roster = roster_factory()
    me = register_user("batter_as_pitcher_test")
    lineup = roster["lineup"][:9]
    invalid_pitcher_id = lineup[0]
    for card_id in lineup:
        seed_session.add(
            UserCardInventory(user_id=me["user_id"], card_id=card_id)
        )
    seed_session.commit()

    resp = _create(
        client,
        _payload(
            me,
            roster,
            home_pitcher_id=invalid_pitcher_id,
            home_lineup=lineup,
        ),
        headers=_ban(me),
    )

    assert resp.status_code == 400


def test_crear_en_nombre_de_otro_usuario_403(client, register_user, roster_factory):
    roster = roster_factory()
    me = register_user("ct_owner")
    other = register_user("ct_intruder")
    resp = _create(
        client,
        {**_payload(me, roster), "home_user_id": other["user_id"]},
        headers=_ban(me),
    )
    assert resp.status_code == 403
    assert "otro usuario" in resp.json()["detail"]


def test_crear_sin_token_401(client, roster_factory):
    resp = _create(client, _payload({"user_id": "x", "token": ""}, roster_factory()))
    assert resp.status_code == 401


@pytest.mark.parametrize("player_position", ["SIDELINE", "DUGOUT"])
def test_crear_player_position_invalida_400(client, game_factory, player_position):
    ctx = game_factory()
    resp = _create(
        client,
        _payload(ctx["me"], ctx["roster"], player_position=player_position),
        headers=ctx["headers"],
    )
    assert resp.status_code == 400


def test_crear_rechaza_equipo_cpu_sin_cartas_400(
    client,
    register_user,
    roster_factory,
    seed_session,
):
    import uuid

    from app.models import Team, UserCardInventory

    roster = roster_factory()
    me = register_user("ct_noroam")
    human_lineup = roster["lineup"][:9]
    human_pitcher = roster["pitchers"][0]
    for card_id in [*human_lineup, human_pitcher]:
        seed_session.add(
            UserCardInventory(user_id=me["user_id"], card_id=card_id)
        )

    empty_cpu_team = Team(
        id=str(uuid.uuid4()),
        abbreviation="EMPTY",
        name="Empty CPU Team",
        city="Test City",
    )
    seed_session.add(empty_cpu_team)
    seed_session.commit()

    payload = {
        "home_user_id": me["user_id"],
        "away_user_id": empty_cpu_team.id,
        "game_mode": "PVE",
        "player_position": "HOME",
        "home_pitcher_id": human_pitcher,
        "home_lineup": human_lineup,
        "home_tactics_deck": ["t1"],
        "away_tactics_deck": ["t1"],
    }
    resp = _create(client, payload, headers=_ban(me))
    assert resp.status_code == 400
    assert resp.json()["detail"] == "El equipo CPU seleccionado no tiene cartas disponibles"


def test_crear_cpu_usa_solo_cartas_del_catalogo_activo(
    client,
    register_user,
    seed_session,
):
    from app.models import UserCardInventory
    from tests.fixtures import seed_versioned_cpu_roster

    cpu = seed_versioned_cpu_roster(
        seed_session,
        team_id="5f0c1133-6f5f-4a2a-9d2f-0a1b2c3d4e7f",
    )
    me = register_user("ct_cpu_catalog")
    active_cards = cpu["active_cards"]
    human_batters = [card for card in active_cards if card.is_batter][:9]
    human_pitchers = [card for card in active_cards if card.is_pitcher]
    assert len(human_batters) == 9
    assert human_pitchers
    human_lineup = [card.id for card in human_batters]
    human_pitcher = human_pitchers[0].id
    for card_id in [*human_lineup, human_pitcher]:
        seed_session.add(
            UserCardInventory(user_id=me["user_id"], card_id=card_id)
        )
    seed_session.commit()

    payload = {
        "home_user_id": me["user_id"],
        "away_user_id": cpu["team"].id,
        "game_mode": "PVE",
        "player_position": "HOME",
        "home_pitcher_id": human_pitcher,
        "home_lineup": human_lineup,
        "home_tactics_deck": ["t1"],
        "away_tactics_deck": ["t1"],
    }

    resp = _create(client, payload, headers=_ban(me))

    assert resp.status_code == 201
    state = resp.json()["state_data"]
    cpu_card_ids = {*state["away_lineup"], state["away_pitcher_id"]}
    retired_ids = {card.id for card in cpu["retired_cards"]}
    active_ids = {card.id for card in cpu["active_cards"]}

    assert cpu_card_ids
    assert cpu_card_ids.isdisjoint(retired_ids)
    assert cpu_card_ids <= active_ids


def test_crear_rechaza_cpu_con_menos_de_nueve_bateadores(
    client,
    register_user,
    seed_session,
):
    from app.models import UserCardInventory
    from tests.fixtures import seed_incomplete_cpu_roster

    seeded = seed_incomplete_cpu_roster(seed_session)
    me = register_user("ct_cpu_short")
    human_batters = [card for card in seeded["human_cards"] if card.is_batter]
    human_pitchers = [card for card in seeded["human_cards"] if card.is_pitcher]
    assert len(human_batters) == 9
    assert human_pitchers
    human_lineup = [card.id for card in human_batters]
    human_pitcher = human_pitchers[0].id
    for card_id in [*human_lineup, human_pitcher]:
        seed_session.add(
            UserCardInventory(user_id=me["user_id"], card_id=card_id)
        )
    seed_session.commit()

    payload = {
        "home_user_id": me["user_id"],
        "away_user_id": seeded["cpu_team"].id,
        "game_mode": "PVE",
        "player_position": "HOME",
        "home_pitcher_id": human_pitcher,
        "home_lineup": human_lineup,
        "home_tactics_deck": ["t1"],
        "away_tactics_deck": ["t1"],
    }
    resp = _create(client, payload, headers=_ban(me))

    assert resp.status_code == 400
    assert resp.json()["detail"] == (
        "El equipo CPU seleccionado no tiene suficientes bateadores"
    )


def test_crear_cpu_selecciona_roster_inicial_deterministicamente(
    client,
    register_user,
    seed_session,
):
    from app.models import UserCardInventory
    from tests.fixtures import seed_incomplete_cpu_roster

    seeded = seed_incomplete_cpu_roster(
        seed_session,
        human_batters=9,
        human_pitchers=1,
        cpu_batters=11,
        cpu_pitchers=3,
    )
    me = register_user("ct_cpu_deterministic")
    human_batters = sorted(
        (card for card in seeded["human_cards"] if card.is_batter),
        key=lambda card: card.id,
    )
    human_pitchers = sorted(
        (card for card in seeded["human_cards"] if card.is_pitcher),
        key=lambda card: card.id,
    )
    human_lineup = [card.id for card in human_batters[:9]]
    human_pitcher = human_pitchers[0].id
    for card_id in [*human_lineup, human_pitcher]:
        seed_session.add(
            UserCardInventory(user_id=me["user_id"], card_id=card_id)
        )
    seed_session.commit()

    cpu_batters = [card for card in seeded["cpu_cards"] if card.is_batter]
    cpu_pitchers = [card for card in seeded["cpu_cards"] if card.is_pitcher]
    from app.engine.lineup_builder import build_batting_lineup

    expected_lineup = build_batting_lineup(
        sorted(cpu_batters, key=lambda card: (-card.overall, card.id))
    )
    assert expected_lineup is not None
    expected_pitcher = next(card.id for card in cpu_pitchers if card.position == "SP")

    payload = {
        "home_user_id": me["user_id"],
        "away_user_id": seeded["cpu_team"].id,
        "game_mode": "PVE",
        "player_position": "HOME",
        "home_pitcher_id": human_pitcher,
        "home_lineup": human_lineup,
        "home_tactics_deck": ["t1"],
        "away_tactics_deck": ["t1"],
    }
    resp = _create(client, payload, headers=_ban(me))

    assert resp.status_code == 201
    state = resp.json()["state_data"]
    assert state["away_lineup"] == expected_lineup
    assert state["away_pitcher_id"] == expected_pitcher


def test_crear_rechaza_cpu_sin_cobertura_defensiva(
    client,
    register_user,
    seed_session,
):
    """Nueve bateadores no bastan: la CPU debe cubrir el diamante y DH."""
    from app.models import UserCardInventory
    from tests.fixtures import seed_incomplete_cpu_roster

    seeded = seed_incomplete_cpu_roster(
        seed_session,
        human_batters=9,
        human_pitchers=1,
        cpu_batters=9,
        cpu_pitchers=1,
    )
    # Sustituye SS por un segundo 1B: el total de bateadores sigue siendo 9.
    next(card for card in seeded["cpu_cards"] if card.position == "SS").position = "1B"
    seed_session.commit()

    me = register_user("ct_cpu_missing_ss")
    human_batters = [card for card in seeded["human_cards"] if card.is_batter]
    human_pitcher = next(card for card in seeded["human_cards"] if card.is_pitcher)
    for card in [*human_batters, human_pitcher]:
        seed_session.add(UserCardInventory(user_id=me["user_id"], card_id=card.id))
    seed_session.commit()

    response = _create(client, {
        "home_user_id": me["user_id"],
        "away_user_id": seeded["cpu_team"].id,
        "game_mode": "PVE",
        "player_position": "HOME",
        "home_pitcher_id": human_pitcher.id,
        "home_lineup": [card.id for card in human_batters],
        "home_tactics_deck": ["t1"],
        "away_tactics_deck": ["t1"],
    }, headers=_ban(me))

    assert response.status_code == 400
    assert "no puede formar un lineup válido" in response.json()["detail"]


def test_get_sesion_no_encontrada_404(client, register_user):
    me = register_user("ct_g404")
    resp = client.get(
        "/api/v1/games/no-existe-esta-partida",
        headers=_ban(me),
    )
    assert resp.status_code == 404


def test_get_sesion_ajena_403(client, game_factory, register_user):
    ctx = game_factory()
    outsider = register_user("ct_outsider")
    resp = client.get(
        f"/api/v1/games/{ctx['game_id']}",
        headers=_ban(outsider),
    )
    assert resp.status_code == 403


def test_fog_of_war_no_expone_picheo_del_rival(client, game_factory, mutate_game):
    ctx = game_factory()
    # El humano (HOME) pichea en la Alta; para ver el picheo del rival (CPU) debe
    # estar en la Baja, donde es el bateador.
    mutate_game(
        ctx["game_id"],
        columns={"is_top_inning": False},
        state={"current_pitch": {"pitch_type": "FF", "zone": 5}},
    )
    resp = client.get(
        f"/api/v1/games/{ctx['game_id']}",
        headers=ctx["headers"],
    )
    assert resp.status_code == 200
    state = resp.json()["state_data"]
    masked = state["current_pitch"]
    assert masked["has_pitched"] is True
    assert masked["pitch_type"] is None
    assert masked["zone"] is None


def test_box_score_partida_nueva(client, game_factory):
    ctx = game_factory()
    resp = client.get(
        f"/api/v1/games/{ctx['game_id']}/box-score",
        headers=ctx["headers"],
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["game_id"] == ctx["game_id"]
    assert body["final_score"]["home"] == 0
    assert body["final_score"]["away"] == 0
    assert "box_score" in body


def test_box_score_ajena_403(client, game_factory, register_user):
    ctx = game_factory()
    outsider = register_user("ct_bs403")
    resp = client.get(
        f"/api/v1/games/{ctx['game_id']}/box-score",
        headers=_ban(outsider),
    )
    assert resp.status_code == 403


def test_stats_bateador_en_partida(client, game_factory):
    ctx = game_factory()
    batter_id = ctx["roster"]["lineup"][0]
    resp = client.get(
        f"/api/v1/games/{ctx['game_id']}/player/{batter_id}/stats",
        headers=ctx["headers"],
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["player_id"] == batter_id


def test_get_sesion_es_la_creada(client, game_factory):
    ctx = game_factory()
    resp = client.get(f"/api/v1/games/{ctx['game_id']}", headers=ctx["headers"])
    assert resp.status_code == 200
    body = resp.json()
    assert body["home_user_id"] == ctx["me"]["user_id"]
    # En PvE la sesión normaliza el lado rival al marcador de CPU.
    assert body["away_user_id"] == "CPU_BOT"


def test_crear_responde_201_y_campos_minimos(client, game_factory):
    ctx = game_factory()
    created = client.post(
        "/api/v1/games/create",
        json=_payload(ctx["me"], ctx["roster"]),
        headers=ctx["headers"],
    )
    assert created.status_code == 201
    body = created.json()
    for key in ("id", "home_user_id", "away_user_id", "current_inning", "is_top_inning", "outs", "balls", "strikes", "score_home", "score_away"):
        assert key in body
