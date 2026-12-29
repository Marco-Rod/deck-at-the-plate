"""
Repositorio de sesiones de juego (GameSession)
===============================================
Centraliza las consultas de lectura/escritura de partidas.
"""
from sqlalchemy import and_, case, func, or_

from app.core.time import utcnow
from app.models import GameSession  # noqa: F401  (re-export para tipo)


def get_game_by_id(db, game_id) -> "GameSession | None":
    """
    Retorna la sesión de juego con el id dado, o None si no existe o si el
    usuario la descartó: una partida descartada no se consulta ni se juega.
    """
    return (
        db.query(GameSession)
        .filter(GameSession.id == game_id, GameSession.discarded_at.is_(None))
        .first()
    )


def discard_unfinished_game(db, game_id) -> bool:
    """
    Marca la partida como descartada. Retorna False si ya terminó o ya estaba
    descartada. La condición va en el UPDATE para no descartar una partida que
    termina al mismo tiempo. No hace commit.
    """
    updated = (
        db.query(GameSession)
        .filter(
            GameSession.id == game_id,
            GameSession.discarded_at.is_(None),
            GameSession.state_data["is_game_over"].as_boolean().is_(False),
        )
        .update({"discarded_at": utcnow()}, synchronize_session=False)
    )
    return updated == 1


def _user_games_filter(user_id, *, finished: bool):
    """Partidas del usuario, como local o visitante, terminadas o pendientes, sin las descartadas."""
    return and_(
        or_(
            GameSession.home_user_id == user_id,
            GameSession.away_user_id == user_id,
        ),
        GameSession.discarded_at.is_(None),
        GameSession.state_data["is_game_over"].as_boolean().is_(finished),
    )


def find_pending_game(db, user_id) -> "GameSession | None":
    """
    Retorna la partida sin terminar que el usuario jugó más recientemente, o
    None si no tiene ninguna. Las partidas sin fecha (previas a la migración
    0045) quedan al final.
    """
    return (
        db.query(GameSession)
        .filter(_user_games_filter(user_id, finished=False))
        .order_by(GameSession.updated_at.desc().nulls_last(), GameSession.id)
        .first()
    )


def find_finished_games(db, user_id, *, limit: int, offset: int = 0) -> list:
    """
    Partidas terminadas del usuario, de la más reciente a la más antigua. Las
    que no tienen fecha (previas a la migración 0045) quedan al final.

    Devuelve filas con lo necesario para el historial, sin cargar ``state_data``.
    """
    return (
        db.query(
            GameSession.id,
            GameSession.home_user_id,
            GameSession.score_home,
            GameSession.score_away,
            GameSession.updated_at,
            GameSession.state_data["mode"].as_string().label("mode"),
            GameSession.state_data["rival_team_name"].as_string().label("rival_team_name"),
        )
        .filter(_user_games_filter(user_id, finished=True))
        .order_by(GameSession.updated_at.desc().nulls_last(), GameSession.id)
        .offset(offset)
        .limit(limit)
        .all()
    )


def count_wins_and_losses(db, user_id) -> tuple[int, int]:
    """Victorias y derrotas del usuario en todas sus partidas terminadas."""
    is_home = GameSession.home_user_id == user_id
    home_won = GameSession.score_home > GameSession.score_away
    away_won = GameSession.score_away > GameSession.score_home
    won = or_(and_(is_home, home_won), and_(~is_home, away_won))
    lost = or_(and_(is_home, away_won), and_(~is_home, home_won))
    wins, losses = (
        db.query(
            func.coalesce(func.sum(case((won, 1), else_=0)), 0),
            func.coalesce(func.sum(case((lost, 1), else_=0)), 0),
        )
        .filter(_user_games_filter(user_id, finished=True))
        .one()
    )
    return wins, losses
