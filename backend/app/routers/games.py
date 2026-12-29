"""
Router: Gestión de Sesión de Juego 1v1
========================================
Endpoints para crear y consultar sesiones de juego:
  - POST /create        → Crea una nueva sesión e inicializa todo el estado del partido.
  - GET  /pending       → Retorna la partida sin terminar más reciente del usuario, o null.
  - GET  /history       → Retorna el récord y las partidas terminadas del usuario.
  - GET  /{game_id}     → Retorna el estado sanitizado (Fog of War aplicado según el rol del usuario).
  - DELETE /{game_id}   → Descarta una partida sin terminar.
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import GameSession
from app.schemas import (
    CreateGameRequest,
    GameHistoryEntry,
    GameHistoryResponse,
    GameSessionResponse,
)
from app.auth import get_current_user

from app.engine.fog_of_war import sanitize_state_for_player
from app.repositories import (
    count_wins_and_losses,
    discard_unfinished_game,
    find_finished_games,
    find_pending_game,
    get_game_by_id,
)
from app.services.game_session_service import GameSessionService

router = APIRouter(prefix="/api/v1/games", tags=["Gestión de Sesión 1v1"])

logger = logging.getLogger(__name__)


def _build_session_response(game: GameSession, user_id: str) -> GameSessionResponse:
    """Estado de la partida visto por ``user_id``, con Fog of War aplicado."""
    sanitized_state = sanitize_state_for_player(
        state_data=game.state_data,
        requesting_user_id=user_id,
        home_user_id=game.home_user_id,
        away_user_id=game.away_user_id,
        is_top_inning=game.is_top_inning,
    )

    return GameSessionResponse(
        id=game.id,
        home_user_id=game.home_user_id,
        away_user_id=game.away_user_id,
        current_inning=game.current_inning,
        is_top_inning=game.is_top_inning,
        outs=game.outs,
        balls=game.balls,
        strikes=game.strikes,
        score_home=game.score_home,
        score_away=game.score_away,
        state_data={
            **sanitized_state,
            "user_role": "HOME" if user_id == game.home_user_id else "AWAY",
        },
    )


@router.post("/create", response_model=GameSessionResponse, status_code=status.HTTP_201_CREATED, summary="Iniciar nueva partida 1v1")
def create_game_session(
    payload: CreateGameRequest,
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    """
    Crea una nueva sesión de juego 1v1 e inicializa todo el estado del partido.

    Seguridad: el usuario humano de la partida se deriva del JWT; no se permite
    crear una partida en nombre de otro usuario. La inicialización de la sesión
    (lineups, roster CPU, tácticas, state_data) queda en GameSessionService.
    """
    # El jugador humano siempre debe ser el usuario autenticado.
    if payload.home_user_id != current_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puedes crear una partida en nombre de otro usuario.",
        )

    return GameSessionService.create(db, payload)

# "/pending" y "/history" van antes de "/{game_id}": si no, se leerían como un id.
@router.get("/pending", response_model=Optional[GameSessionResponse], summary="Obtener la partida pendiente del usuario")
def get_pending_game_session(
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    """
    Retorna la partida sin terminar más reciente del usuario autenticado, o
    ``null`` si no tiene ninguna. Permite retomarla tras volver a iniciar sesión.
    """
    game = find_pending_game(db, current_user_id)
    return _build_session_response(game, current_user_id) if game else None


@router.get("/history", response_model=GameHistoryResponse, summary="Obtener récord e historial del usuario")
def get_game_history(
    limit: int = Query(5, ge=1, le=50),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    """
    Retorna el récord global del usuario autenticado y una página de sus
    partidas terminadas, de la más reciente a la más antigua.
    """
    wins, losses = count_wins_and_losses(db, current_user_id)
    # Una fila extra indica si queda otra página.
    rows = find_finished_games(db, current_user_id, limit=limit + 1, offset=offset)

    games = []
    for row in rows[:limit]:
        is_home = row.home_user_id == current_user_id
        user_score = row.score_home if is_home else row.score_away
        rival_score = row.score_away if is_home else row.score_home
        games.append(
            GameHistoryEntry(
                id=row.id,
                mode=row.mode or "PVE",
                rival_name=row.rival_team_name,
                # El motor no termina una partida empatada (ver check_game_over).
                won=user_score > rival_score,
                user_score=user_score,
                rival_score=rival_score,
                # La última actividad de una partida terminada es su jugada final.
                finished_at=row.updated_at,
            )
        )

    return GameHistoryResponse(
        wins=wins, losses=losses, games=games, has_more=len(rows) > limit
    )


@router.get("/{game_id}", response_model=GameSessionResponse, summary="Obtener estado sanitizado de la partida")
def get_game_session(
    game_id: str,
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    """
    Obtiene el estado de la partida aplicando Niebla de Guerra.
    Si el bateador consulta, no verá la zona ni el tipo de pitcheo del rival.

    Seguridad: la identidad del usuario se deriva del JWT (no del query param),
    y solo un usuario perteneciente a la partida puede consultarla.
    """
    game = get_game_by_id(db, game_id)
    if not game:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No se encontró la sesión de juego '{game_id}'."
        )

    # Solo los usuarios involucrados en la partida pueden acceder a su estado.
    if current_user_id not in (game.home_user_id, game.away_user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a esta partida."
        )

    return _build_session_response(game, current_user_id)


@router.delete("/{game_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Descartar una partida sin terminar")
def discard_game_session(
    game_id: str,
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    """
    Descarta una partida sin terminar: ya no se puede retomar ni jugar, y no
    cuenta en el récord ni en el historial. Una partida terminada no se puede
    descartar (409).
    """
    game = get_game_by_id(db, game_id)
    if not game:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No se encontró la sesión de juego '{game_id}'."
        )

    if current_user_id not in (game.home_user_id, game.away_user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a esta partida."
        )

    if not discard_unfinished_game(db, game_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La partida ya terminó y no se puede descartar."
        )
    db.commit()


@router.get("/{game_id}/box-score", summary="Obtener box score de la partida")
def get_box_score(
    game_id: str,
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    """
    Obtiene el resumen de estadísticas (box score) de una partida completada.
    
    Incluye:
    - Estadísticas de bateadores (AB, H, 2B, 3B, HR, RBI, R, SO, BB)
    - Estadísticas de pitchers (SO, BB, H, HR, R)

    Seguridad: solo los usuarios participantes de la partida pueden consultarla.
    """
    from app.repositories import get_game_box_score
    
    game = get_game_by_id(db, game_id)
    if not game:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Partida '{game_id}' no encontrada."
        )

    # Solo los usuarios involucrados en la partida pueden acceder.
    if current_user_id not in (game.home_user_id, game.away_user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a esta partida."
        )
    
    box_score = get_game_box_score(db, game_id)
    return {
        "game_id": game_id,
        "final_score": {
            "home": game.score_home,
            "away": game.score_away,
        },
        "box_score": box_score,
    }


@router.get("/{game_id}/player/{player_id}/stats", summary="Obtener estadísticas de un jugador en la partida")
def get_player_game_stats(
    game_id: str,
    player_id: str,
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    """
    Obtiene las estadísticas de un jugador específico en una partida.
    Puede ser bateador o pitcher.

    Seguridad: solo los usuarios participantes de la partida pueden consultarla.
    """
    from app.repositories import get_player_game_stats as calc_player_stats
    
    game = get_game_by_id(db, game_id)
    if not game:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Partida '{game_id}' no encontrada."
        )

    # Solo los usuarios involucrados en la partida pueden acceder.
    if current_user_id not in (game.home_user_id, game.away_user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes acceso a esta partida."
        )
    
    stats = calc_player_stats(db, game_id, player_id)
    return {
        "game_id": game_id,
        "player_id": player_id,
        "stats": stats,
    }
