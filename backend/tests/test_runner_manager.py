"""
Tests de caracterización de app.engine.runner_manager
========================================================
Congelan el comportamiento actual de advance_runners() (avance de corredores
y anotación) implementado con cadenas if/elif por evento.
"""

import random

import pytest

from app.engine.runner_manager import advance_runners


EMPTY = {"1b": None, "2b": None, "3b": None}


def _loaded():
    return {"1b": "P1", "2b": "P2", "3b": "P3"}


# ---------------------------------------------------------------------------
# WALK
# ---------------------------------------------------------------------------

def test_walk_empty_bases_puts_batter_on_first():
    runners, runs, event = advance_runners(EMPTY, "WALK", "BATTER")
    assert runners == {"1b": "BATTER", "2b": None, "3b": None}
    assert runs == 0
    assert event == "WALK"


def test_walk_with_bases_loaded_forces_one_run():
    runners, runs, event = advance_runners(_loaded(), "WALK", "BATTER")
    assert runners == {"1b": "BATTER", "2b": "P1", "3b": "P2"}
    assert runs == 1  # P3 anota por avance forzado


# ---------------------------------------------------------------------------
# HITS
# ---------------------------------------------------------------------------

def test_single_advances_and_scores_from_third(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.99)  # nadie toma base extra
    runners, runs, event = advance_runners(_loaded(), "HIT_1B", "BATTER")
    assert runners == {"1b": "BATTER", "2b": "P1", "3b": "P2"}
    assert runs == 1  # solo P3 anota
    assert event == "HIT_1B"


def test_double_scores_two_and_puts_batter_on_second(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.99)  # P1 se queda en tercera
    runners, runs, event = advance_runners(_loaded(), "HIT_2B", "BATTER")
    assert runners == {"1b": None, "2b": "BATTER", "3b": "P1"}
    assert runs == 2


def test_single_runner_on_second_can_score_and_first_reaches_third(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.0)
    runners, runs, _ = advance_runners(_loaded(), "HIT_1B", "BATTER")
    assert runners == {"1b": "BATTER", "2b": None, "3b": "P1"}
    assert runs == 2


def test_single_runner_on_first_stops_at_second_if_third_is_taken(monkeypatch):
    draws = iter([0.99, 0.0])  # P2 no anota: P1 no puede llegar a tercera
    monkeypatch.setattr(random, "random", lambda: next(draws))
    runners, runs, _ = advance_runners(
        {"1b": "P1", "2b": "P2", "3b": None}, "HIT_1B", "BATTER"
    )
    assert runners == {"1b": "BATTER", "2b": "P1", "3b": "P2"}
    assert runs == 0


def test_single_scores_from_second_more_often_with_two_outs(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.6)
    on_second = {"1b": None, "2b": "P2", "3b": None}
    assert advance_runners(on_second, "HIT_1B", "BATTER", outs_before=0)[1] == 0
    assert advance_runners(on_second, "HIT_1B", "BATTER", outs_before=2)[1] == 1


def test_double_can_score_runner_from_first(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.0)
    runners, runs, _ = advance_runners(_loaded(), "HIT_2B", "BATTER")
    assert runners == {"1b": None, "2b": "BATTER", "3b": None}
    assert runs == 3


def test_loaded_bases_double_play_is_not_automatic(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.45)  # 0.41 con más corredores
    assert advance_runners(_loaded(), "OUT_GROUND", "BATTER")[2] == "FORCE_OUT"


def test_triple_scores_three_and_puts_batter_on_third():
    runners, runs, event = advance_runners(_loaded(), "HIT_3B", "BATTER")
    assert runners == {"1b": None, "2b": None, "3b": "BATTER"}
    assert runs == 3


def test_home_run_clears_base_with_loaded_bases():
    runners, runs, event = advance_runners(_loaded(), "HOME_RUN", "BATTER")
    assert runners == EMPTY
    assert runs == 4


def test_home_run_with_no_runners_scores_one():
    runners, runs, event = advance_runners(EMPTY, "HOME_RUN", "BATTER")
    assert runners == EMPTY
    assert runs == 1


# ---------------------------------------------------------------------------
# Outs en juego
# ---------------------------------------------------------------------------

def test_ground_out_with_runner_on_first_is_double_play(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.1)  # 0.1 < 0.46 → DP
    runners, runs, event = advance_runners({"1b": "P1", "2b": None, "3b": None}, "OUT_GROUND", "BATTER")
    assert event == "DOUBLE_PLAY"
    assert runners == EMPTY  # P1 out en 2B, bateador out en 1B
    assert runs == 0


def test_double_play_with_loaded_bases_runs_third(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.1)
    runners, runs, event = advance_runners(_loaded(), "OUT_GROUND", "BATTER")
    assert event == "DOUBLE_PLAY"
    assert runners == {"1b": None, "2b": None, "3b": "P2"}  # P2 avanza a 3B
    assert runs == 1  # P3 anota por fuerza


def test_ground_out_without_double_play_forces_runner_to_second(monkeypatch):
    # Solo corredor en 1B (dp_chance 0.46); 0.9 → sin DP ni forzado
    monkeypatch.setattr(random, "random", lambda: 0.9)
    runners, runs, event = advance_runners({"1b": "P1", "2b": None, "3b": None}, "OUT_GROUND", "BATTER")
    assert event == "OUT_GROUND"
    assert runners == {"1b": None, "2b": "P1", "3b": None}
    assert runs == 0


def test_fly_out_keeps_runners_in_place(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.99)  # nadie intenta avanzar
    runners, runs, event = advance_runners(_loaded(), "OUT_FLY", "BATTER")
    assert runners == _loaded()
    assert runs == 0
    assert event == "OUT_FLY"


def test_unknown_event_keeps_runners_in_place():
    runners, runs, event = advance_runners(_loaded(), "STRIKEOUT", "BATTER")
    assert runners == _loaded()
    assert runs == 0
    assert event == "STRIKEOUT"


def test_ground_out_with_two_outs_is_never_double_play(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.0)
    for bases in ({"1b": "P1", "2b": None, "3b": None}, _loaded()):
        runners, runs, event = advance_runners(bases, "OUT_GROUND", "BATTER", outs_before=2)
        assert event == "OUT_GROUND"
        assert runners == bases
        assert runs == 0


def test_ground_out_with_one_out_can_be_double_play(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.0)
    _, _, event = advance_runners(_loaded(), "OUT_GROUND", "BATTER", outs_before=1)
    assert event == "DOUBLE_PLAY"


def test_sacrifice_bunt_advances_everyone_and_scores_from_third():
    runners, runs, event = advance_runners(
        _loaded(), "OUT_GROUND", "BATTER", sacrifice_bunt=True
    )
    assert event == "OUT_GROUND"
    assert runners == {"1b": None, "2b": "P1", "3b": "P2"}
    assert runs == 1


# ---------------------------------------------------------------------------
# Elevado de sacrificio y avance en roletazo
# ---------------------------------------------------------------------------

def _draws(monkeypatch, *values):
    """Sorteos en orden; pedir uno de más hace fallar la prueba."""
    sequence = iter(values)
    monkeypatch.setattr(random, "random", lambda: next(sequence))


def test_fly_out_can_score_runner_from_third(monkeypatch):
    _draws(monkeypatch, 0.0, 0.99)  # anota 3B; 2B se queda
    runners, runs, event = advance_runners(_loaded(), "OUT_FLY", "BATTER", outs_before=1)
    assert event == "SACRIFICE_FLY"
    assert runs == 1
    assert runners == {"1b": "P1", "2b": "P2", "3b": None}


def test_sacrifice_fly_can_move_runner_from_second(monkeypatch):
    _draws(monkeypatch, 0.0, 0.0)
    runners, runs, _ = advance_runners(_loaded(), "OUT_FLY", "BATTER")
    assert runs == 1
    assert runners == {"1b": "P1", "2b": None, "3b": "P2"}


@pytest.mark.parametrize("event", ["OUT_FLY", "OUT_GROUND"])
def test_two_outs_never_advance_or_score(monkeypatch, event):
    _draws(monkeypatch)
    bases = {"1b": None, "2b": "P2", "3b": "P3"}
    runners, runs, final = advance_runners(bases, event, "BATTER", outs_before=2)
    assert (runners, runs, final) == (bases, 0, event)


def test_fly_out_without_runner_on_third_is_not_a_sacrifice(monkeypatch):
    _draws(monkeypatch)
    bases = {"1b": "P1", "2b": "P2", "3b": None}
    assert advance_runners(bases, "OUT_FLY", "BATTER") == (bases, 0, "OUT_FLY")


@pytest.mark.parametrize(
    ("bases", "draws", "expected", "runs"),
    [
        # 2B avanza o se queda
        ((None, "P2", None), (0.0,), (None, None, "P2"), 0),
        ((None, "P2", None), (0.99,), (None, "P2", None), 0),
        # 3B anota o se queda
        ((None, None, "P3"), (0.0,), (None, None, None), 1),
        ((None, None, "P3"), (0.99,), (None, None, "P3"), 0),
        # 2B sólo avanza si 3B dejó libre la base
        ((None, "P2", "P3"), (0.0, 0.0), (None, None, "P2"), 1),
        ((None, "P2", "P3"), (0.99,), (None, "P2", "P3"), 0),
        # Sin doble play ni out forzado (dos primeros sorteos), 1B va obligado
        # y empuja a 2B
        (("P1", "P2", None), (0.99, 0.99), (None, "P1", "P2"), 0),
        (("P1", None, "P3"), (0.99, 0.99, 0.0), (None, "P1", None), 1),
        (("P1", None, "P3"), (0.99, 0.99, 0.99), (None, "P1", "P3"), 0),
    ],
)
def test_ground_out_advances_runners(monkeypatch, bases, draws, expected, runs):
    _draws(monkeypatch, *draws)
    keys = ("1b", "2b", "3b")
    result = advance_runners(dict(zip(keys, bases)), "OUT_GROUND", "BATTER", outs_before=1)
    assert result == (dict(zip(keys, expected)), runs, "OUT_GROUND")


@pytest.mark.parametrize(
    ("bases", "expected", "runs"),
    [
        (("P1", None, None), ("BATTER", None, None), 0),
        (("P1", "P2", None), ("BATTER", None, "P2"), 0),
        (("P1", None, "P3"), ("BATTER", None, None), 1),
    ],
)
def test_force_out_at_second_leaves_batter_on_first(monkeypatch, bases, expected, runs):
    _draws(monkeypatch, 0.99, 0.0)  # sin doble play; out forzado
    keys = ("1b", "2b", "3b")
    result = advance_runners(dict(zip(keys, bases)), "OUT_GROUND", "BATTER", outs_before=1)
    assert result == (dict(zip(keys, expected)), runs, "FORCE_OUT")
