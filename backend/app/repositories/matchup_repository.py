"""
Repositorio del duelo pitcher-bateador
======================================
Lee los totales contra zurdos y derechos y el historial directo que guarda el
ETL, y los entrega como ``SplitLine``, la forma que consume ``app.engine.matchup``.

Pauta: los repos NO lanzan HTTPException; solo acceden a datos. Una carta sin
corte asociado (seeds antiguos) simplemente no tiene splits.
"""

from app.engine.platoon import SplitLine
from app.models import BatterHandednessSplit, BatterPitcherMatchup, PitcherHandednessSplit


def get_batter_splits(db, player_season_id: str | None) -> dict[str, SplitLine]:
    """Totales del bateador indexados por la mano del pitcher (L/R)."""
    if player_season_id is None:
        return {}
    rows = db.query(BatterHandednessSplit).filter(
        BatterHandednessSplit.player_season_id == player_season_id
    )
    return {
        row.pitcher_hand.value: SplitLine(
            pa=row.pa, swings=row.swings, whiffs=row.whiffs, hits=row.hits,
            home_runs=row.home_runs, walks=row.walks, strikeouts=row.strikeouts,
        )
        for row in rows
    }


def get_pitcher_splits(db, player_season_id: str | None) -> dict[str, SplitLine]:
    """Totales permitidos por el pitcher indexados por el lado del bateador (L/R)."""
    if player_season_id is None:
        return {}
    rows = db.query(PitcherHandednessSplit).filter(
        PitcherHandednessSplit.player_season_id == player_season_id
    )
    return {
        row.batter_side.value: SplitLine(
            pa=row.batters_faced, swings=row.swings, whiffs=row.whiffs,
            hits=row.hits_allowed, home_runs=row.home_runs_allowed,
            walks=row.walks, strikeouts=row.strikeouts,
        )
        for row in rows
    }


def get_head_to_head(
    db, batter_id: str | None, pitcher_id: str | None
) -> SplitLine | None:
    """Historial directo de la ventana más larga disponible.

    Prefiere la carrera completa; si sólo existe la temporada del corte, usa esa.
    """
    if batter_id is None or pitcher_id is None:
        return None
    row = (
        db.query(BatterPitcherMatchup)
        .filter(
            BatterPitcherMatchup.batter_id == batter_id,
            BatterPitcherMatchup.pitcher_id == pitcher_id,
        )
        .order_by(
            BatterPitcherMatchup.season_start.asc(),
            BatterPitcherMatchup.data_end_date.desc(),
        )
        .first()
    )
    if row is None:
        return None
    return SplitLine(
        pa=row.plate_appearances, swings=row.swings, whiffs=row.whiffs, hits=row.hits,
        home_runs=row.home_runs, walks=row.walks, strikeouts=row.strikeouts,
    )
