"""
Módulo: platoon
===============
Ventaja o desventaja del turno según la mano del pitcher y el lado del bateador.

Convierte los splits reales (bateador contra zurdos/derechos, pitcher contra
zurdos/derechos) en un desvío de tasas que ``app.engine.matchup`` combina con el
historial directo.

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

from app.core.enums import BatterSide, Handedness, ThrowHand

L, R = BatterSide.LEFT.value, BatterSide.RIGHT.value

# Muestra (PA de la mano menos enfrentada) con la que el dato del jugador pesa
# lo mismo que el promedio de la liga.
PLATOON_STABILIZATION_PA = 200

# Bases promedio de un hit que no fue jonrón (MLB 2026).
_BASES_PER_NON_HR_HIT = 1.26


class SplitLine(NamedTuple):
    """Totales de un jugador contra una mano o contra un rival."""

    pa: int
    swings: int
    whiffs: int
    hits: int
    home_runs: int
    walks: int
    strikeouts: int


class Rates(NamedTuple):
    whiff: float  # abanicados / swings
    bases: float  # bases por bola en juego


# MLB 2026, temporada regular completa (Baseball Savant, 183,849 PA).
# Clave: (lado del bateador, mano del pitcher).
_LEAGUE_CELLS: dict[tuple[str, str], Rates] = {
    (L, L): Rates(0.2571, 0.4826),
    (L, R): Rates(0.2445, 0.5301),
    (R, L): Rates(0.2490, 0.5220),
    (R, R): Rates(0.2576, 0.5074),
}
LEAGUE_OVERALL = Rates(0.2508, 0.5164)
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


def split_rates(line: SplitLine) -> tuple[Optional[float], Optional[float]]:
    """(abanicados por swing, bases por bola en juego); ``None`` sin denominador."""
    balls_in_play = line.pa - line.walks - line.strikeouts
    bases = (line.hits - line.home_runs) * _BASES_PER_NON_HR_HIT + line.home_runs * 4
    return (
        line.whiffs / line.swings if line.swings > 0 else None,
        bases / balls_in_play if balls_in_play > 0 else None,
    )


def complete_rates(line: Optional[SplitLine]) -> Optional[Rates]:
    """Ambas tasas, o ``None`` si falta alguna."""
    if line is None:
        return None
    whiff, bases = split_rates(line)
    return None if whiff is None or bases is None else Rates(whiff, bases)


def _player_deviation(
    splits: Mapping[str, SplitLine],
    faced: str,
    league_vs_left: Rates,
    league_vs_right: Rates,
    league_share_left: float,
) -> Rates:
    """Desvío del jugador contra ``faced`` (L/R) respecto a su propio promedio."""
    left, right = splits.get(L), splits.get(R)
    left_rates = complete_rates(left)
    right_rates = complete_rates(right)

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

    return Rates(deviation("whiff"), deviation("bases"))


def platoon_shift(
    *,
    side: str,
    throws: str,
    bats: str,
    batter_splits: Mapping[str, SplitLine],
    pitcher_splits: Mapping[str, SplitLine],
) -> Rates:
    """Desvío esperado del cruce respecto a sumar los promedios de ambos.

    Args:
        side:           Lado desde el que batea en este turno (L/R).
        throws:         Mano del pitcher (L/R).
        bats:           Mano declarada del bateador (L/R/S).
        batter_splits:  Totales del bateador por mano del pitcher.
        pitcher_splits: Totales del pitcher por lado del bateador.
    """
    # Un ambidiestro batea de un lado distinto contra cada mano, y su brecha
    # normal de liga compara esos dos lados.
    batter = _player_deviation(
        batter_splits, throws,
        _LEAGUE_CELLS[(effective_batter_side(bats, L), L)],
        _LEAGUE_CELLS[(effective_batter_side(bats, R), R)],
        _LEAGUE_SHARE_VS_LHP,
    )
    pitcher = _player_deviation(
        pitcher_splits, side,
        _LEAGUE_CELLS[(L, throws)], _LEAGUE_CELLS[(R, throws)],
        _LEAGUE_SHARE_VS_LHB,
    )
    cell = _LEAGUE_CELLS[(side, throws)]
    return Rates(
        batter.whiff + pitcher.whiff - (cell.whiff - LEAGUE_OVERALL.whiff),
        batter.bases + pitcher.bases - (cell.bases - LEAGUE_OVERALL.bases),
    )
