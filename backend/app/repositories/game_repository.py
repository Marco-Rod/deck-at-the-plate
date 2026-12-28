"""
Repositorio de sesiones de juego (GameSession)
===============================================
Centraliza las consultas de lectura/escritura de partidas.
"""
from sqlalchemy import or_

from app.models import GameSession  # noqa: F401  (re-export para tipo)


def get_game_by_id(db, game_id) -> "GameSession | None":
    """
    Retorna la sesión de juego con el id dado, o None si no existe.
    """
    return db.query(GameSession).filter(GameSession.id == game_id).first()


def find_pending_game(db, user_id) -> "GameSession | None":
    """
    Retorna la partida sin terminar que el usuario jugó más recientemente, o
    None si no tiene ninguna. Las partidas sin fecha (previas a la migración
    0045) quedan al final.
    """
    return (
        db.query(GameSession)
        .filter(
            or_(
                GameSession.home_user_id == user_id,
                GameSession.away_user_id == user_id,
            ),
            GameSession.state_data["is_game_over"].as_boolean().is_(False),
        )
        .order_by(GameSession.updated_at.desc().nulls_last(), GameSession.id)
        .first()
    )
