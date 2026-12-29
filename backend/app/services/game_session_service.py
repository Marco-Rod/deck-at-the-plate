"""
Servicio de aplicación: sesiones de juego
==========================================
Centraliza la creación e inicialización de una sesión 1v1 (el orquestador
aplicativo que antes vivia en ``routers/games.py``). El router queda con la
capa HTTP (auth y mapeo de errores); este modulo con las reglas de dominio y
la persistencia.

Pauta: los servicios pueden lanzar HTTPException (frontera HTTP del handler);
los repos no.
"""

import uuid
import logging

from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.models import GameSession
from app.schemas import CreateGameRequest
from app.core.card_ratings import pitching_overall
from app.engine.build import (
    ENGINE_BUILD,
    ENGINE_VERSION,
    GAMEPLAY_RULES_VERSION,
)
from app.engine.deck_manager import initialize_tactics_state
from app.engine.lineup_builder import build_batting_lineup
from app.repositories import (
    find_cards_by_team,
    find_inventory_entry,
    find_user_inventory_pitchers,
    get_active_catalog,
    get_active_lineup,
    get_card_by_id,
    get_team_by_id,
)

logger = logging.getLogger(__name__)

# Mazos de tacticas predeterminados por defecto
DEFAULT_TACTICS_DECK = ["t1", "t2", "t3", "t4", "t1"]

# El catálogo V1 vigente todavía contiene pitchers como ``P``. Los roles
# específicos publicados por el ETL se prefieren sin romper esas cartas.
_STARTER_POSITION_PRIORITY = {
    "SP": 0, "P": 1, "TWP": 2, "RP": 3, "SU": 3, "CP": 3, "CL": 3,
}
_BULLPEN_POSITION_PRIORITY = {
    "RP": 0, "SU": 0, "CP": 0, "CL": 0, "P": 1, "TWP": 2, "SP": 3,
}


def _sorted_cpu_pitchers(cards, *, bullpen: bool = False):
    """Ordena pitchers CPU por rol operativo y luego por calidad estable."""
    priority = _BULLPEN_POSITION_PRIORITY if bullpen else _STARTER_POSITION_PRIORITY
    return sorted(
        cards,
        key=lambda card: (priority.get(card.position, 99), -pitching_overall(card), card.id),
    )


def _validate_human_roster(
    db: Session,
    *,
    user_id: str,
    lineup_ids: list[str],
    pitcher_id: str | None,
) -> None:
    """Valida estructura y ownership del roster humano resuelto."""
    if len(lineup_ids) != 9:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El lineup debe contener exactamente 9 bateadores",
        )
    if len(set(lineup_ids)) != 9:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El lineup no puede contener cartas duplicadas",
        )

    for card_id in lineup_ids:
        if find_inventory_entry(db, user_id, card_id) is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="El lineup contiene una carta que no pertenece al usuario",
            )
        card = get_card_by_id(db, card_id)
        if card is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El lineup contiene una carta inexistente",
            )
        if not card.is_batter:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El lineup contiene una carta que no es bateador",
            )

    if pitcher_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Se requiere un pitcher inicial",
        )
    if find_inventory_entry(db, user_id, pitcher_id) is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El pitcher inicial no pertenece al usuario",
        )
    pitcher = get_card_by_id(db, pitcher_id)
    if pitcher is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El pitcher inicial no existe",
        )
    if not pitcher.is_pitcher:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La carta seleccionada como pitcher inicial no es pitcher",
        )


class GameSessionService:
    """Operaciones aplicativas sobre sesiones de juego."""

    @staticmethod
    def create(db: Session, payload: CreateGameRequest) -> GameSession:
        """
        Crea una nueva sesión de juego 1v1 e inicializa:
        - Marcador 0-0, Inning 1 Alta.
        - Lineups de 9 bateadores por equipo.
        - Mazos tacticos mezclados con mano inicial de 3 cartas.
        - Pitcher activo inicial (el local lanza en la Alta del primer inning).

        En modo PVE el equipo visitante es la CPU.

        Nota: la autorizacion (el humano de la partida debe ser el usuario del
        token) se valida en el router antes de llamar a este servicio.
        """
        # MAPEO: Determinar posiciones basadas en player_position
        if payload.player_position == "AWAY":
            # Usuario elige ser visitante -> CPU es local
            home_user_id = "CPU_BOT"
            away_user_id = payload.home_user_id
            rival_team_id = payload.away_user_id  # Equipo CPU
        elif payload.player_position == "HOME":
            # Usuario elige ser local (comportamiento actual)
            home_user_id = payload.home_user_id
            away_user_id = "CPU_BOT"
            rival_team_id = payload.away_user_id  # Equipo CPU
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="player_position debe ser 'HOME' o 'AWAY'"
            )

        # 1. Obtener lineup del jugador humano
        human_user_id = payload.home_user_id  # El usuario humano siempre viene en home_user_id
        human_is_home = (payload.player_position == "HOME")

        # Inicializar variables
        home_lineup_ids = []
        away_lineup_ids = []
        home_pitcher_id = None
        away_pitcher_id = None

        # Determinar lineup y pitcher del usuario humano según su posición
        if human_is_home:
            home_lineup_ids = payload.home_lineup or []
            home_pitcher_id = payload.home_pitcher_id
        else:
            away_lineup_ids = payload.away_lineup or []
            away_pitcher_id = payload.away_pitcher_id

        # Si no viene provisto, buscar del usuario
        if (human_is_home and (not home_lineup_ids or len(home_lineup_ids) < 9)) or \
           (not human_is_home and (not away_lineup_ids or len(away_lineup_ids) < 9)):
            user_lineup = get_active_lineup(db, human_user_id)
            if user_lineup and user_lineup.slots:
                # Normalizar slots: se acepta tanto el objeto completo de la carta
                # ({"id": "card_xxx", ...}) como un id plano ("card_xxx"). Esto hace
                # la carga robusta ante cualquier formato previamente persistido.
                lineup_cards = []
                pitcher_card = None
                for slot, card in user_lineup.slots.items():
                    card_id = (
                        card.get("id")
                        if isinstance(card, dict) and isinstance(card.get("id"), str)
                        else card if isinstance(card, str) else None
                    )
                    if not card_id:
                        continue
                    if slot == "P":
                        pitcher_card = card_id
                    else:
                        lineup_cards.append(card_id)
                lineup_cards = lineup_cards[:9]

                if human_is_home:
                    home_lineup_ids = lineup_cards
                    home_pitcher_id = pitcher_card
                else:
                    away_lineup_ids = lineup_cards
                    away_pitcher_id = pitcher_card

        if human_is_home:
            human_lineup_ids = home_lineup_ids
            human_pitcher_id = home_pitcher_id
        else:
            human_lineup_ids = away_lineup_ids
            human_pitcher_id = away_pitcher_id
        _validate_human_roster(
            db,
            user_id=human_user_id,
            lineup_ids=human_lineup_ids,
            pitcher_id=human_pitcher_id,
        )
        human_bullpen = [
            pitcher.id
            for pitcher in find_user_inventory_pitchers(
                db,
                user_id=human_user_id,
                excluded_id=human_pitcher_id,
            )
        ]

        # 2. Obtener datos de CPU (equipo rival)
        active_catalog = get_active_catalog(
            db,
            season=2026,
            edition_type="BASE",
        )
        if active_catalog is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No hay un catálogo activo disponible para la partida",
            )
        cpu_cards = find_cards_by_team(
            db,
            rival_team_id,
            catalog_id=active_catalog.id,
        )

        # Cargar nombre completo del equipo rival desde la tabla Team
        rival_team_obj = get_team_by_id(db, rival_team_id)
        rival_team_name = rival_team_obj.name if rival_team_obj else rival_team_id

        # El rival elegido define su roster: nunca se mezcla silenciosamente
        # con cartas globales de otro equipo.
        if not cpu_cards:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El equipo CPU seleccionado no tiene cartas disponibles",
            )

        # La regla "es pitcher" vive en PlayerCardModel.is_pitcher / core.PITCHER_POSITIONS
        pitchers = _sorted_cpu_pitchers(
            (card for card in cpu_cards if card.is_pitcher),
        )
        batters = sorted(
            (card for card in cpu_cards if card.is_batter),
            key=lambda card: (-card.overall, card.id),
        )
        if len(batters) < 9:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El equipo CPU seleccionado no tiene suficientes bateadores",
            )
        if not pitchers:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El equipo CPU seleccionado no tiene lanzadores disponibles",
            )
        cpu_lineup = build_batting_lineup(batters)
        if cpu_lineup is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "El equipo CPU seleccionado no puede formar un lineup válido "
                    "con C, 1B, 2B, 3B, SS, LF, CF, RF y DH"
                ),
            )

        cpu_starter = pitchers[0]
        cpu_bullpen = [
            pitcher.id
            for pitcher in _sorted_cpu_pitchers(
                (pitcher for pitcher in pitchers if pitcher.id != cpu_starter.id),
                bullpen=True,
            )
        ]

        # Asignar cartas CPU según su posición
        if human_is_home:
            # CPU es visitante (away)
            if not away_pitcher_id:
                away_pitcher_id = cpu_starter.id
            if not away_lineup_ids or len(away_lineup_ids) < 9:
                away_lineup_ids = cpu_lineup
            home_bullpen = human_bullpen
            away_bullpen = cpu_bullpen
        else:
            # CPU es local (home)
            if not home_pitcher_id:
                home_pitcher_id = cpu_starter.id
            if not home_lineup_ids or len(home_lineup_ids) < 9:
                home_lineup_ids = cpu_lineup
            home_bullpen = cpu_bullpen
            away_bullpen = human_bullpen

        # Validaciones de seguridad
        if not home_pitcher_id or not away_pitcher_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Se requiere un lanzador valido para ambos equipos. home={home_pitcher_id}, away={away_pitcher_id}"
            )

        home_tactics = payload.home_tactics_deck or DEFAULT_TACTICS_DECK
        away_tactics = payload.away_tactics_deck or DEFAULT_TACTICS_DECK

        tactics_state = initialize_tactics_state(home_tactics, away_tactics)

        total_innings = payload.total_innings if payload.total_innings in (3, 6, 9) else 9

        # Snapshot de provenance (GAMEPLAY-PROVENANCE-001). Inmutable desde aquí
        # en adelante: nunca se relee el catálogo ACTIVE para reinterpretar una
        # partida existente. ``active_catalog`` se resolvió una vez arriba y es
        # la única fuente de verdad del catálogo de esta partida.
        game = GameSession(
            id=f"game_{uuid.uuid4().hex[:8]}",
            home_user_id=home_user_id,
            away_user_id=away_user_id,
            catalog_id=active_catalog.id,
            rating_model_version=active_catalog.rating_model_version,
            rules_version=GAMEPLAY_RULES_VERSION,
            engine_version=ENGINE_VERSION,
            engine_build=ENGINE_BUILD,
            state_data={
                "mode": payload.game_mode,
                "difficulty": payload.difficulty,
                "total_innings": total_innings,
                "home_lineup": home_lineup_ids,
                "away_lineup": away_lineup_ids,
                "home_bullpen": home_bullpen,
                "away_bullpen": away_bullpen,
                "home_batter_index": 0,
                "away_batter_index": 0,
                "tactics": tactics_state,
                "active_pitcher": home_pitcher_id,  # El local (home) lanza en la Alta
                "active_batter": away_lineup_ids[0] if away_lineup_ids else None,
                "home_pitcher_id": home_pitcher_id,
                "away_pitcher_id": away_pitcher_id,
                "runners": {"1b": None, "2b": None, "3b": None},
                "current_pitch": None,
                "active_tactics": {"home": None, "away": None},
                "pitch_counts": {},
                "last_event": "Juego iniciado",
                "is_game_over": False,
                "rival_team_name": rival_team_name,
                "user_role": payload.player_position,
            }
        )

        db.add(game)
        db.commit()
        db.refresh(game)

        logger.info(
            "Partida creada: %s | modo=%s | dificultad=%s | local=%s | visitante=%s",
            game.id, payload.game_mode, payload.difficulty, home_user_id, away_user_id,
        )

        return game
