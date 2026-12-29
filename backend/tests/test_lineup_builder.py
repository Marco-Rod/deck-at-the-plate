"""El DH sólo admite cartas con atributos de bateo."""

import pytest

from app.engine.lineup_builder import FIELD_SLOT_ORDER, build_optimal_lineup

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
