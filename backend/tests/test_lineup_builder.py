"""Reglas del lineup automático para el DH y el puesto de pitcher."""

import pytest

from app.core.card_ratings import pitching_overall
from app.engine.lineup_builder import FIELD_SLOT_ORDER, build_optimal_lineup

from app.models import PlayerCardModel

from tests.fixtures import make_card


@pytest.mark.parametrize(("is_two_way", "expected_dh"), [(True, "twp"), (False, "bench")])
def test_twp_ocupa_el_dh_solo_si_es_de_dos_vias(is_two_way, expected_dh):
    cards = [make_card(id=slot, position=slot) for slot in FIELD_SLOT_ORDER]
    cards.append(make_card(id="bench", position="1B", overall=60))
    cards.append(
        make_card(id="twp", position="TWP", overall=95, is_two_way=is_two_way)
    )

    slots = build_optimal_lineup(cards)

    assert slots["P"] == "twp"
    assert slots["DH"] == expected_dh


TWO_WAY_SLUGGER = dict(
    position="TWP", is_two_way=True, overall=95,
    velocity=70, control=72, movement=68, stuff=71,
)


def test_overall_de_pitcheo_ignora_el_bateo_en_dos_vias():
    assert pitching_overall(make_card(**TWO_WAY_SLUGGER)) == 70
    assert pitching_overall(make_card(position="SP", overall=81)) == 81


def test_el_puesto_de_pitcher_se_decide_solo_por_el_pitcheo():
    """Un gran bateador de dos vías no desplaza a un mejor lanzador."""
    cards = [make_card(id=slot, position=slot) for slot in FIELD_SLOT_ORDER]
    cards.append(make_card(id="ace", position="SP", overall=80))
    cards.append(make_card(id="twp", **TWO_WAY_SLUGGER))

    slots = build_optimal_lineup(cards)

    assert slots["P"] == "ace"
    assert slots["DH"] == "twp"


def test_la_carta_expone_su_overall_de_pitcheo():
    card = PlayerCardModel(**TWO_WAY_SLUGGER)
    assert card.pitching_overall == 70
    assert PlayerCardModel(position="C", overall=90).pitching_overall is None
