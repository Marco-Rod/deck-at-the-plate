"""Disciplina en el plato: tablas por cuenta y lectura del pitcher."""
import random

from app.engine.plate_discipline import (
    CALLED_STRIKE_BY_COUNT,
    SWING_RATE_BY_COUNT,
    called_strike_base,
    get_take_read,
    pitcher_read_adjustment,
    record_take_read,
)


def test_las_tablas_cubren_las_doce_cuentas():
    counts = {(b, s) for b in range(4) for s in range(3)}
    assert set(CALLED_STRIKE_BY_COUNT) == counts == set(SWING_RATE_BY_COUNT)


def _state_after(policy, turns: int, seed: int = 11):
    """Turnos con cartas neutras y sólo dejar pasar o fallar el swing."""
    random.seed(seed)
    state, walks = {}, 0
    for _ in range(turns):
        balls = strikes = 0
        while balls < 4 and strikes < 3:
            took = policy(balls, strikes)
            base = called_strike_base(balls, strikes, get_take_read(state, "home"))
            record_take_read(state, "home", balls, strikes, took)
            if not took or random.random() < min(0.85, base):
                strikes += 1
            else:
                balls += 1
        walks += balls == 4
    return state, walks / turns


def test_un_equipo_que_juega_como_mlb_no_recibe_castigo():
    state, _ = _state_after(
        lambda b, s: random.random() >= SWING_RATE_BY_COUNT[b, s], 300
    )
    read = get_take_read(state, "home")
    assert pitcher_read_adjustment(read) == 0
    assert called_strike_base(3, 0, read) == CALLED_STRIKE_BY_COUNT[3, 0]


def test_nunca_tirar_no_es_una_estrategia_ganadora():
    # Sin la lectura del pitcher, daba boleto en 8 de cada 10 turnos.
    _, walk_rate = _state_after(lambda b, s: True, 400)
    assert walk_rate < 0.15


def test_tirar_en_una_cuenta_no_tapa_dejar_pasar_en_otra():
    # Tira siempre al primer lanzamiento y luego deja pasar todo.
    state, _ = _state_after(lambda b, s: (b, s) != (0, 0), 200)
    assert pitcher_read_adjustment(get_take_read(state, "home")) > 0.2


def test_la_lectura_es_por_equipo():
    state = {}
    record_take_read(state, "home", 0, 0, True)
    record_take_read(state, "home", 0, 0, False)
    record_take_read(state, "away", 0, 2, True)
    assert get_take_read(state, "home")["pitches"] == 2
    assert get_take_read(state, "away")["extra_takes"] == {"0-2": 0.511}
