"""
Módulo: platoon
===============
Ventaja o desventaja del turno según la mano del pitcher y el lado del bateador.

Convierte los splits reales (bateador contra zurdos/derechos, pitcher contra
zurdos/derechos) en dos ajustes que ``calculator`` suma a su resolución:

    whiff_points   puntos de porcentaje sobre la tasa de abanicado
    power_points   puntos sobre el ``power_score`` de la bola en juego

Los ratings de la carta ya describen al jugador en general, así que aquí sólo
entra la DIFERENCIA contra una mano u otra:

    1. Brecha del jugador entre ambas manos, acercada a la brecha normal de la
       liga cuando su muestra es chica.
    2. Desvío contra la mano de este turno respecto a su propio promedio.
    3. Se suman bateador y pitcher, y se resta el efecto de liga de ese cruce,
       que ambos desvíos ya incluyen (si no, contaría dos veces).

Es puro: no conoce la base de datos. Los datos faltantes nunca impiden jugar:
sin splits se usa la brecha de la liga y sin manos conocidas no hay ajuste.
"""

from typing import Mapping, NamedTuple, Optional

from app.core.engine_types import MatchupModifiers
from app.core.enums import BatterSide, Handedness, ThrowHand

L, R = BatterSide.LEFT.value, BatterSide.RIGHT.value

# Muestra (PA de la mano menos enfrentada) con la que el dato del jugador pesa
# lo mismo que el promedio de la liga.
PLATOON_STABILIZATION_PA = 200

# Topes por turno: la mano inclina el duelo, no lo decide.
MAX_WHIFF_POINTS = 6.0
MAX_POWER_POINTS = 5.0

# Bases promedio de un hit que no fue jonrón (MLB 2026).
_BASES_PER_NON_HR_HIT = 1.26
# Un punto de power_score mueve 1% de las bolas en juego por cada uno de los
# cuatro umbrales de hit (1B, 2B, 3B, HR): 0.04 bases por bola en juego.
_BASES_PER_POWER_POINT = 0.04


class SplitLine(NamedTuple):
    """Totales de un jugador contra una sola mano."""

    pa: int
    swings: int
    whiffs: int
    hits: int
    home_runs: int
    walks: int
    strikeouts: int


class _Rates(NamedTuple):
    whiff: float  # abanicados / swings
    bases: float  # bases por bola en juego


# MLB 2026, temporada regular completa (Baseball Savant, 183,849 PA).
# Clave: (lado del bateador, mano del pitcher).
_LEAGUE_CELLS: dict[tuple[str, str], _Rates] = {
    (L, L): _Rates(0.2571, 0.4826),
    (L, R): _Rates(0.2445, 0.5301),
    (R, L): _Rates(0.2490, 0.5220),
    (R, R): _Rates(0.2576, 0.5074),
}
_LEAGUE_OVERALL = _Rates(0.2508, 0.5164)
# Proporción de PA contra zurdos: de pitchers (para el bateador) y de bateadores
# (para el pitcher). Sólo se usa cuando el jugador no trae splits.
_LEAGUE_SHARE_VS_LHP = 0.30
_LEAGUE_SHARE_VS_LHB = 0.49


def effective_batter_side(bats: Optional[str], throws: Optional[str]) -> Optional[str]:
    """Lado desde el que batea: el ambidiestro se para contrario al pitcher."""
    if bats == Handedness.SWITCH.value:
        if throws not in (L, R):
            return None
        return R if throws == ThrowHand.LEFT.value else L
    return bats if bats in (L, R) else None


def _rates(line: SplitLine) -> Optional[_Rates]:
    balls_in_play = line.pa - line.walks - line.strikeouts
    if line.swings <= 0 or balls_in_play <= 0:
        return None
    bases = (line.hits - line.home_runs) * _BASES_PER_NON_HR_HIT + line.home_runs * 4
    return _Rates(line.whiffs / line.swings, bases / balls_in_play)


def _player_deviation(
    splits: Mapping[str, SplitLine],
    faced: str,
    league_vs_left: _Rates,
    league_vs_right: _Rates,
    league_share_left: float,
) -> _Rates:
    """Desvío del jugador contra ``faced`` (L/R) respecto a su propio promedio."""
    left, right = splits.get(L), splits.get(R)
    left_rates = _rates(left) if left else None
    right_rates = _rates(right) if right else None

    weight = 0.0
    share_left = league_share_left
    if left_rates and right_rates:
        sample = min(left.pa, right.pa)
        weight = sample / (sample + PLATOON_STABILIZATION_PA)
        share_left = left.pa / (left.pa + right.pa)

    # Cuanto menos enfrenta a una mano, más se aleja esa mano de su promedio.
    share = (1.0 - share_left) if faced == L else -share_left

    def deviation(metric: str) -> float:
        gap = getattr(league_vs_left, metric) - getattr(league_vs_right, metric)
        if weight:
            own_gap = getattr(left_rates, metric) - getattr(right_rates, metric)
            gap += weight * (own_gap - gap)
        return share * gap

    return _Rates(deviation("whiff"), deviation("bases"))


def _clamp(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))


def platoon_modifiers(
    *,
    bats: Optional[str],
    throws: Optional[str],
    batter_splits: Mapping[str, SplitLine] | None = None,
    pitcher_splits: Mapping[str, SplitLine] | None = None,
) -> Optional[MatchupModifiers]:
    """Ajuste del turno por manos, o ``None`` si alguna mano es desconocida.

    Args:
        bats:           Mano declarada del bateador (L/R/S).
        throws:         Mano del pitcher (L/R).
        batter_splits:  Totales del bateador por mano del pitcher.
        pitcher_splits: Totales del pitcher por lado del bateador.
    """
    side = effective_batter_side(bats, throws)
    if side is None or throws not in (L, R):
        return None

    # Un ambidiestro batea de un lado distinto contra cada mano, y su brecha
    # normal de liga compara esos dos lados.
    batter = _player_deviation(
        batter_splits or {}, throws,
        _LEAGUE_CELLS[(effective_batter_side(bats, L), L)],
        _LEAGUE_CELLS[(effective_batter_side(bats, R), R)],
        _LEAGUE_SHARE_VS_LHP,
    )
    pitcher = _player_deviation(
        pitcher_splits or {}, side,
        _LEAGUE_CELLS[(L, throws)], _LEAGUE_CELLS[(R, throws)],
        _LEAGUE_SHARE_VS_LHB,
    )
    cell = _LEAGUE_CELLS[(side, throws)]
    whiff = batter.whiff + pitcher.whiff - (cell.whiff - _LEAGUE_OVERALL.whiff)
    bases = batter.bases + pitcher.bases - (cell.bases - _LEAGUE_OVERALL.bases)

    return {
        "batter_side": side,
        "pitcher_hand": throws,
        "whiff_points": _clamp(whiff * 100.0, MAX_WHIFF_POINTS),
        "power_points": _clamp(bases / _BASES_PER_POWER_POINT, MAX_POWER_POINTS),
    }
