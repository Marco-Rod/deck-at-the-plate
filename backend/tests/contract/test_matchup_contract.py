"""El swing resuelto por la API usa los splits por mano y el historial que guarda el ETL."""

from __future__ import annotations

from datetime import date

from app.core.enums import BatterSide, Handedness, ThrowHand
from app.models import (
    BatterHandednessSplit,
    BatterPitcherMatchup,
    GameSession,
    PitchEventLog,
    PitcherHandednessSplit,
    PlayerCardModel,
)

NEUTRAL = {"swings": 400, "whiffs": 100, "hits": 66, "home_runs": 9, "walks": 27, "strikeouts": 66}
STRONG = {"swings": 400, "whiffs": 60, "hits": 90, "home_runs": 24, "walks": 27, "strikeouts": 45}


def _swing_log(client, ctx, mutate_game, seed_session):
    batter, pitcher = _active_cards(ctx, seed_session)
    mutate_game(
        ctx["game_id"],
        columns={"is_top_inning": False},
        state={
            "current_pitch": None,
            "active_batter": batter.id,
            "active_pitcher": pitcher.id,
            "home_batter_index": 0,
            "runners": {"1b": None, "2b": None, "3b": None},
            "active_tactics": {"home": None, "away": None},
        },
    )
    resp = client.post(
        f"/api/v1/games/{ctx['game_id']}/swing",
        json={"swing_type": "NORMAL", "guessed_zone": 5},
        headers=ctx["headers"],
    )
    assert resp.status_code == 200, resp.text
    seed_session.expire_all()
    return (
        seed_session.query(PitchEventLog)
        .filter(PitchEventLog.game_id == ctx["game_id"])
        .one()
    )


def _active_cards(ctx, seed_session):
    batter = seed_session.get(PlayerCardModel, ctx["roster"]["lineup"][0])
    game = seed_session.get(GameSession, ctx["game_id"])
    # En la Baja lanza el visitante (CPU).
    pitcher = seed_session.get(PlayerCardModel, game.state_data["away_pitcher_id"])
    return batter, pitcher


def test_swing_aplica_los_splits_de_bateador_y_pitcher(
    client, game_factory, mutate_game, seed_session
):
    ctx = game_factory()
    batter, pitcher = _active_cards(ctx, seed_session)
    batter.player.bats = Handedness.SWITCH
    pitcher.player.throws = ThrowHand.LEFT
    for hand, line in ((ThrowHand.LEFT, STRONG), (ThrowHand.RIGHT, NEUTRAL)):
        seed_session.add(BatterHandednessSplit(
            player_season_id=batter.player_season_id, pitcher_hand=hand,
            pa=300, sample_size=300, **line,
        ))
    for side in (BatterSide.LEFT, BatterSide.RIGHT):
        seed_session.add(PitcherHandednessSplit(
            player_season_id=pitcher.player_season_id, batter_side=side,
            batters_faced=300, sample_size=300,
            swings=400, whiffs=100, hits_allowed=66, home_runs_allowed=9,
            walks=27, strikeouts=66,
        ))
    seed_session.commit()

    log = _swing_log(client, ctx, mutate_game, seed_session)

    assert log.pitcher_card_id == pitcher.id
    matchup = log.matchup_inputs["matchup"]
    # El ambidiestro se para a la derecha contra un zurdo.
    assert (matchup["batter_side"], matchup["pitcher_hand"]) == ("R", "L")
    assert matchup["power_points"] > 1.0
    assert matchup["whiff_points"] < -1.0


def test_sin_manos_conocidas_el_swing_se_resuelve_sin_ajuste(
    client, game_factory, mutate_game, seed_session
):
    log = _swing_log(client, game_factory(), mutate_game, seed_session)
    assert log.matchup_inputs["matchup"] is None


def test_swing_usa_el_historial_de_carrera_antes_que_el_de_la_temporada(
    client, game_factory, mutate_game, seed_session
):
    ctx = game_factory()
    batter, pitcher = _active_cards(ctx, seed_session)
    for season_start, pa in ((2026, 3), (2008, 60)):
        seed_session.add(BatterPitcherMatchup(
            batter_id=batter.player_id, pitcher_id=pitcher.player_id,
            season_start=season_start, season_end=2026, data_end_date=date(2026, 9, 27),
            plate_appearances=pa, sample_size=pa, swings=100, whiffs=10,
            hits=pa // 2, home_runs=pa // 6, walks=0, strikeouts=0,
        ))
    seed_session.commit()

    matchup = _swing_log(client, ctx, mutate_game, seed_session).matchup_inputs["matchup"]

    assert matchup["head_to_head_pa"] == 60
    assert matchup["power_points"] > 0 > matchup["whiff_points"]
