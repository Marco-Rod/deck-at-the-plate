"""Ajuste del duelo: manos e historial directo (app/engine/matchup.py)."""

import pytest

from app.engine.matchup import (
    MAX_POWER_POINTS,
    MAX_WHIFF_POINTS,
    build_matchup_modifiers,
)
from app.engine.platoon import SplitLine, effective_batter_side


def _line(pa=300, whiff=0.25, hits=66, home_runs=9):
    return SplitLine(
        pa=pa, swings=1000, whiffs=round(1000 * whiff), hits=hits,
        home_runs=home_runs, walks=round(pa * 0.09), strikeouts=round(pa * 0.22),
    )


@pytest.mark.parametrize("bats,throws,side", [
    ("L", "L", "L"), ("R", "L", "R"), ("S", "L", "R"), ("S", "R", "L"),
    (None, "R", None), ("S", None, None),
])
def test_lado_efectivo(bats, throws, side):
    assert effective_batter_side(bats, throws) == side


def test_sin_manos_conocidas_no_hay_ajuste():
    assert build_matchup_modifiers(bats=None, throws="R") is None
    assert build_matchup_modifiers(bats="L", throws=None) is None


def test_sin_splits_aplica_la_ventaja_normal_de_la_liga():
    same = build_matchup_modifiers(bats="L", throws="L")
    opposite = build_matchup_modifiers(bats="L", throws="R")
    # Mano contraria: menos abanicados y mejor contacto.
    assert opposite["whiff_points"] < 0 < same["whiff_points"]
    assert same["power_points"] < 0 < opposite["power_points"]


def test_el_split_del_bateador_pesa_mas_con_mas_muestra():
    def against_lefty(pa):
        splits = {
            "L": _line(pa=pa, whiff=0.15, hits=round(pa * 0.30), home_runs=round(pa * 0.06)),
            "R": _line(pa=pa, whiff=0.30, hits=round(pa * 0.20), home_runs=round(pa * 0.02)),
        }
        return build_matchup_modifiers(bats="R", throws="L", batter_splits=splits)

    none = build_matchup_modifiers(bats="R", throws="L")
    small, large = against_lefty(50), against_lefty(400)
    assert none["power_points"] < small["power_points"] < large["power_points"]
    assert none["whiff_points"] > small["whiff_points"] > large["whiff_points"]


def test_el_split_del_pitcher_tambien_cuenta():
    # Este pitcher sufre contra zurdos y domina a los derechos.
    splits = {
        "L": _line(whiff=0.18, hits=90, home_runs=18),
        "R": _line(whiff=0.32, hits=50, home_runs=4),
    }
    lefty = build_matchup_modifiers(bats="L", throws="R", pitcher_splits=splits)
    righty = build_matchup_modifiers(bats="R", throws="R", pitcher_splits=splits)
    assert lefty["power_points"] > 0 > righty["power_points"]
    assert lefty["whiff_points"] < 0 < righty["whiff_points"]


def test_una_sola_mano_enfrentada_usa_la_brecha_de_la_liga():
    only_right = {"R": _line(whiff=0.50, hits=10, home_runs=0)}
    assert build_matchup_modifiers(bats="R", throws="R", batter_splits=only_right) == (
        build_matchup_modifiers(bats="R", throws="R")
    )


def test_los_topes_limitan_un_split_extremo():
    splits = {
        "L": SplitLine(5000, 1000, 0, 4000, 4000, 0, 0),
        "R": SplitLine(5000, 1000, 1000, 0, 0, 0, 0),
    }
    result = build_matchup_modifiers(
        bats="R", throws="L", batter_splits=splits, pitcher_splits=None
    )
    assert result["power_points"] == MAX_POWER_POINTS
    assert result["whiff_points"] == -MAX_WHIFF_POINTS


# --- Historial directo -------------------------------------------------------

def _history(pa, whiff=0.10, hits=0.40, home_runs=0.15):
    return SplitLine(
        pa=pa, swings=pa * 2, whiffs=round(pa * 2 * whiff), hits=round(pa * hits),
        home_runs=round(pa * home_runs), walks=round(pa * 0.1), strikeouts=round(pa * 0.1),
    )


def _duel(head_to_head=None, **kwargs):
    kwargs = {"bats": "R", "throws": "R", **kwargs}
    return build_matchup_modifiers(head_to_head=head_to_head, **kwargs)


def test_el_historial_pesa_mas_con_mas_turnos():
    none, small, large = _duel(), _duel(_history(10)), _duel(_history(60))
    assert none["power_points"] < small["power_points"] < large["power_points"]
    assert none["whiff_points"] > small["whiff_points"] > large["whiff_points"]
    assert (none["head_to_head_pa"], large["head_to_head_pa"]) == (0, 60)


def test_un_historial_igual_a_lo_esperado_no_cambia_nada():
    # Bateador y pitcher promedio, manos desconocidas: se espera la liga.
    history = SplitLine(pa=1000, swings=10000, whiffs=2508, hits=200,
                        home_runs=31, walks=90, strikeouts=260)
    result = _duel(history, bats=None, throws=None)
    assert result["whiff_points"] == pytest.approx(0, abs=0.01)
    assert result["power_points"] == pytest.approx(0, abs=0.3)
    assert result["batter_side"] is None


def test_dominar_a_un_gran_bateador_cuenta_mas_que_a_uno_debil():
    def bat(home_runs):
        return {h: _line(home_runs=home_runs, hits=80) for h in ("L", "R")}

    history = _history(40, hits=0.10, home_runs=0.0)
    effect = {
        hr: _duel(history, batter_splits=bat(hr))["power_points"]
        - _duel(batter_splits=bat(hr))["power_points"]
        for hr in (5, 30)
    }
    assert effect[30] < effect[5] < 0


def test_historial_de_puros_ponches_cuenta_en_el_abanicado():
    strikeouts = SplitLine(pa=5, swings=15, whiffs=12, hits=0, home_runs=0,
                           walks=0, strikeouts=5)
    result, base = _duel(strikeouts), _duel()
    assert result["whiff_points"] > base["whiff_points"]
    assert result["power_points"] == base["power_points"]
