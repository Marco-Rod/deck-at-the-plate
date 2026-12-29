"""
Módulo: matchup
===============
Ajuste propio del duelo entre este bateador y este pitcher.

Combina dos señales reales y las convierte en lo que ``calculator`` suma a su
resolución:

    whiff_points   puntos de porcentaje sobre la tasa de abanicado
    power_points   puntos sobre el ``power_score`` de la bola en juego

    1. Manos: ventaja o desventaja por zurdo o derecho (``app.engine.platoon``).
    2. Historial directo: cuánto se apartó el resultado entre ellos de lo que
       cabía esperar por los números de ambos. Pesa según sus turnos:
       3% con 5, 29% con 61.

Es puro y nunca obliga a tener datos: la señal que falte simplemente no cuenta.
"""

from typing import Mapping, Optional

from app.core.engine_types import MatchupModifiers
from app.engine.platoon import (
    L,
    LEAGUE_OVERALL,
    R,
    Rates,
    SplitLine,
    complete_rates,
    effective_batter_side,
    platoon_shift,
    split_rates,
)

# Turnos entre ambos con los que el historial pesa la mitad.
HEAD_TO_HEAD_STABILIZATION_PA = 150

# Topes de cada señal: inclinan el duelo, no lo deciden.
MAX_WHIFF_POINTS = 6.0
MAX_POWER_POINTS = 5.0

# Un punto de power_score mueve 1% de las bolas en juego por cada uno de los
# cuatro umbrales de hit (1B, 2B, 3B, HR): 0.04 bases por bola en juego.
_BASES_PER_POWER_POINT = 0.04

_NEUTRAL = Rates(0.0, 0.0)


def _overall_rates(splits: Mapping[str, SplitLine]) -> Rates:
    """Promedio del jugador en la temporada, o el de la liga si no hay datos."""
    if not splits:
        return LEAGUE_OVERALL
    totals = SplitLine(*(sum(column) for column in zip(*splits.values())))
    return complete_rates(totals) or LEAGUE_OVERALL


def _head_to_head_shift(
    history: SplitLine,
    platoon: Rates,
    batter_splits: Mapping[str, SplitLine],
    pitcher_splits: Mapping[str, SplitLine],
) -> Rates:
    weight = history.pa / (history.pa + HEAD_TO_HEAD_STABILIZATION_PA)
    batter, pitcher = _overall_rates(batter_splits), _overall_rates(pitcher_splits)
    # Lo esperado ya incluye las manos: así esa ventaja no se cuenta dos veces.
    return Rates(*(
        0.0 if seen is None else weight * (seen - (own + allowed - league + hands))
        for seen, own, allowed, league, hands in zip(
            split_rates(history), batter, pitcher, LEAGUE_OVERALL, platoon
        )
    ))


def _clamp(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))


def _points(shift: Rates) -> tuple[float, float]:
    return (
        _clamp(shift.whiff * 100.0, MAX_WHIFF_POINTS),
        _clamp(shift.bases / _BASES_PER_POWER_POINT, MAX_POWER_POINTS),
    )


def build_matchup_modifiers(
    *,
    bats: Optional[str],
    throws: Optional[str],
    batter_splits: Mapping[str, SplitLine] | None = None,
    pitcher_splits: Mapping[str, SplitLine] | None = None,
    head_to_head: Optional[SplitLine] = None,
) -> Optional[MatchupModifiers]:
    """Ajuste del turno, o ``None`` si no hay manos ni historial conocidos."""
    batter_splits, pitcher_splits = batter_splits or {}, pitcher_splits or {}
    side = effective_batter_side(bats, throws)
    hands_known = side is not None and throws in (L, R)
    if not hands_known and head_to_head is None:
        return None

    platoon = history = _NEUTRAL
    if hands_known:
        platoon = platoon_shift(
            side=side, throws=throws, bats=bats,
            batter_splits=batter_splits, pitcher_splits=pitcher_splits,
        )
    if head_to_head is not None:
        history = _head_to_head_shift(
            head_to_head, platoon, batter_splits, pitcher_splits
        )

    platoon_whiff, platoon_power = _points(platoon)
    history_whiff, history_power = _points(history)
    return {
        "batter_side": side if hands_known else None,
        "pitcher_hand": throws if hands_known else None,
        "head_to_head_pa": head_to_head.pa if head_to_head else 0,
        "whiff_points": platoon_whiff + history_whiff,
        "power_points": platoon_power + history_power,
    }
