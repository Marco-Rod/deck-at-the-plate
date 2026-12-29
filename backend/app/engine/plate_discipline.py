"""Disciplina en el plato por cuenta: strike cantado y decisión de swing.

Las dos tablas son frecuencias reales de MLB 2026 (Statcast, 714,483
lanzamientos). La clave es ``(bolas, strikes)`` antes del lanzamiento.

- ``CALLED_STRIKE_BY_COUNT``: de los lanzamientos que el bateador deja pasar,
  cuántos se cantan strike. En 3-0 el pitcher tiene que entrar en la zona; en
  0-2 casi siempre tira fuera.
- ``SWING_RATE_BY_COUNT``: cuántos lanzamientos tira el bateador. La usa la CPU.

El bateador de MLB ve venir la pelota y el del juego no, así que dejar pasar
todo con esas tablas daría boleto en 8 de cada 10 turnos. Para que no convenga,
el pitcher lee al rival: compara cuenta por cuenta cuánto deja pasar su equipo
contra lo normal en MLB y, si es de más, ataca la zona (``pitcher_read_adjustment``).
Tirar siempre en unas cuentas no compensa dejar pasar siempre en otras.

Módulo puro: sin RNG, sin base de datos.
"""
from typing import Any

CALLED_STRIKE_BY_COUNT: dict[tuple[int, int], float] = {
    (0, 0): 0.432, (0, 1): 0.211, (0, 2): 0.077,
    (1, 0): 0.401, (1, 1): 0.236, (1, 2): 0.093,
    (2, 0): 0.462, (2, 1): 0.297, (2, 2): 0.132,
    (3, 0): 0.629, (3, 1): 0.382, (3, 2): 0.205,
}

SWING_RATE_BY_COUNT: dict[tuple[int, int], float] = {
    (0, 0): 0.322, (0, 1): 0.493, (0, 2): 0.511,
    (1, 0): 0.427, (1, 1): 0.547, (1, 2): 0.575,
    (2, 0): 0.397, (2, 1): 0.573, (2, 2): 0.642,
    (3, 0): 0.073, (3, 1): 0.514, (3, 2): 0.700,
}

# Parte de los lanzamientos que un equipo puede dejar pasar de más sin que el
# pitcher reaccione: cubre las rachas normales de un equipo que juega como MLB.
READ_TOLERANCE = 0.10
READ_WEIGHT = 3.0
# Lanzamientos que amortiguan la lectura al inicio del partido.
READ_PRIOR_PITCHES = 20

# Lectura vacía: lanzamientos vistos y, por cuenta, cuántos dejó pasar de más.
_EMPTY_READ: dict[str, Any] = {"pitches": 0, "extra_takes": {}}


def pitcher_read_adjustment(read: dict[str, Any]) -> float:
    """Aumento del strike cantado contra un equipo que deja pasar de más."""
    extra = sum(max(0.0, value) for value in read["extra_takes"].values())
    excess = extra / (read["pitches"] + READ_PRIOR_PITCHES)
    return READ_WEIGHT * max(0.0, excess - READ_TOLERANCE)


def called_strike_base(
    balls: int, strikes: int, read: dict[str, Any] = _EMPTY_READ
) -> float:
    """Probabilidad de strike cantado para cartas neutras en esta cuenta."""
    return CALLED_STRIKE_BY_COUNT[_clamp_count(balls, strikes)] + pitcher_read_adjustment(read)


def swing_rate(balls: int, strikes: int) -> float:
    """Frecuencia de swing de MLB en esta cuenta."""
    return SWING_RATE_BY_COUNT[_clamp_count(balls, strikes)]


def get_take_read(state: dict[str, Any], side: str) -> dict[str, Any]:
    """Lo que el rival ha visto de este equipo en el partido."""
    return (state.get("take_read") or {}).get(side) or _EMPTY_READ


def record_take_read(
    state: dict[str, Any], side: str, balls: int, strikes: int, took: bool
) -> None:
    """Suma el lanzamiento a la lectura que el rival tiene del equipo."""
    read = get_take_read(state, side)
    count = f"{balls}-{strikes}"
    expected = 1.0 - swing_rate(balls, strikes)
    extra = read["extra_takes"].get(count, 0.0) + (1.0 if took else 0.0) - expected
    state["take_read"] = {
        **(state.get("take_read") or {}),
        side: {
            "pitches": read["pitches"] + 1,
            "extra_takes": {**read["extra_takes"], count: round(extra, 3)},
        },
    }


def _clamp_count(balls: int, strikes: int) -> tuple[int, int]:
    return max(0, min(3, balls)), max(0, min(2, strikes))
