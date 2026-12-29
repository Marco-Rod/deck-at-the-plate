"""Ajuste por zurdos y derechos (app/engine/platoon.py)."""

import pytest

from app.engine.platoon import (
    MAX_POWER_POINTS,
    MAX_WHIFF_POINTS,
    SplitLine,
    effective_batter_side,
    platoon_modifiers,
)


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
    assert platoon_modifiers(bats=None, throws="R") is None
    assert platoon_modifiers(bats="L", throws=None) is None


def test_sin_splits_aplica_la_ventaja_normal_de_la_liga():
    same = platoon_modifiers(bats="L", throws="L")
    opposite = platoon_modifiers(bats="L", throws="R")
    # Mano contraria: menos abanicados y mejor contacto.
    assert opposite["whiff_points"] < 0 < same["whiff_points"]
    assert same["power_points"] < 0 < opposite["power_points"]


def test_el_split_del_bateador_pesa_mas_con_mas_muestra():
    def against_lefty(pa):
        splits = {
            "L": _line(pa=pa, whiff=0.15, hits=round(pa * 0.30), home_runs=round(pa * 0.06)),
            "R": _line(pa=pa, whiff=0.30, hits=round(pa * 0.20), home_runs=round(pa * 0.02)),
        }
        return platoon_modifiers(bats="R", throws="L", batter_splits=splits)

    none = platoon_modifiers(bats="R", throws="L")
    small, large = against_lefty(50), against_lefty(400)
    assert none["power_points"] < small["power_points"] < large["power_points"]
    assert none["whiff_points"] > small["whiff_points"] > large["whiff_points"]


def test_el_split_del_pitcher_tambien_cuenta():
    # Este pitcher sufre contra zurdos y domina a los derechos.
    splits = {
        "L": _line(whiff=0.18, hits=90, home_runs=18),
        "R": _line(whiff=0.32, hits=50, home_runs=4),
    }
    lefty = platoon_modifiers(bats="L", throws="R", pitcher_splits=splits)
    righty = platoon_modifiers(bats="R", throws="R", pitcher_splits=splits)
    assert lefty["power_points"] > 0 > righty["power_points"]
    assert lefty["whiff_points"] < 0 < righty["whiff_points"]


def test_una_sola_mano_enfrentada_usa_la_brecha_de_la_liga():
    only_right = {"R": _line(whiff=0.50, hits=10, home_runs=0)}
    assert platoon_modifiers(bats="R", throws="R", batter_splits=only_right) == (
        platoon_modifiers(bats="R", throws="R")
    )


def test_los_topes_limitan_un_split_extremo():
    splits = {
        "L": SplitLine(5000, 1000, 0, 4000, 4000, 0, 0),
        "R": SplitLine(5000, 1000, 1000, 0, 0, 0, 0),
    }
    result = platoon_modifiers(
        bats="R", throws="L", batter_splits=splits, pitcher_splits=None
    )
    assert result["power_points"] == MAX_POWER_POINTS
    assert result["whiff_points"] == -MAX_WHIFF_POINTS
