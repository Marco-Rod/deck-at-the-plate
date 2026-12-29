"""Ponderaciones del overall por rol, compartidas por el ETL y el motor.

El ``overall`` de una carta de dos vías es el de su mejor rol. Para elegir
pitcher o bateador designado se recalcula sólo con los atributos de ese puesto;
en las demás cartas el ``overall`` ya corresponde a su único rol.
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Mapping

PITCHING_OVERALL_WEIGHTS: Mapping[str, Decimal] = {
    "velocity": Decimal("0.20"),
    "control": Decimal("0.30"),
    "movement": Decimal("0.25"),
    "stuff": Decimal("0.25"),
}
BATTING_OVERALL_WEIGHTS: Mapping[str, Decimal] = {
    "contact": Decimal("0.30"),
    "power": Decimal("0.30"),
    "vision": Decimal("0.25"),
    "clutch": Decimal("0.15"),
}


def _role_overall(card: object, weights: Mapping[str, Decimal]) -> int:
    if not getattr(card, "is_two_way", False):
        return card.overall
    score = sum(getattr(card, name) * weight for name, weight in weights.items())
    return int(score.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def pitching_overall(card: object) -> int:
    """Overall de la carta como lanzador."""
    return _role_overall(card, PITCHING_OVERALL_WEIGHTS)


def batting_overall(card: object) -> int:
    """Overall de la carta como bateador."""
    return _role_overall(card, BATTING_OVERALL_WEIGHTS)
