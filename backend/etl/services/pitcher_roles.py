"""Clasificación V1 de rol para pitchers publicados.

MLB expone con frecuencia ``P`` como posición primaria de cualquier lanzador.
El catálogo necesita distinguir abridores y relevistas sin afirmar que conoce
un cerrador: esa última clasificación requiere datos de salvamentos que V1 no
materializa. La señal disponible y auditable es ``starts / games``.
"""

from __future__ import annotations


STARTER_MIN_SHARE = 0.5


def classify_pitcher_role(
    position: str | None,
    *,
    games: int | None,
    starts: int | None,
) -> str:
    """Devuelve ``SP`` o ``RP`` para un pitcher genérico ``P``.

    Las posiciones específicas provenientes de una fuente futura se preservan.
    Si todavía no existe evidencia de apariciones, se conserva ``P`` para no
    inventar un rol. Un pitcher es abridor cuando al menos la mitad de sus
    apariciones observadas fueron aperturas; en cualquier otro caso es RP.
    """
    normalized = (position or "").upper()
    if normalized != "P":
        return normalized or "UT"

    observed_games = max(0, int(games or 0))
    observed_starts = max(0, int(starts or 0))
    if observed_games == 0:
        return "P"
    if observed_starts / observed_games >= STARTER_MIN_SHARE:
        return "SP"
    return "RP"
