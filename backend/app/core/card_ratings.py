"""Ponderaciones de los atributos de pitcheo, compartidas por el ETL y el motor."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Mapping

PITCHING_OVERALL_WEIGHTS: Mapping[str, Decimal] = {
    "velocity": Decimal("0.20"),
    "control": Decimal("0.30"),
    "movement": Decimal("0.25"),
    "stuff": Decimal("0.25"),
}


def pitching_overall(card: object) -> int:
    """Overall de la carta como lanzador.

    El ``overall`` de una carta de dos vías es el de su mejor rol y puede venir
    del bateo, así que para elegir pitcher se recalcula sólo con su pitcheo. En
    las demás cartas de pitcher el ``overall`` ya es el de pitcheo.
    """
    if not getattr(card, "is_two_way", False):
        return card.overall
    score = sum(
        getattr(card, name) * weight
        for name, weight in PITCHING_OVERALL_WEIGHTS.items()
    )
    return int(score.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
