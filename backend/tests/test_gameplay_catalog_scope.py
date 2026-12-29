import pytest

from app.models import PlayerCardModel, Team, User
from app.repositories.team_repository import find_cards_by_team
from app.services.pack_service import PackPoolError, PackService

from tests.fixtures import seed_versioned_cpu_roster

OTHER_TEAM_ID = "22f7f84e-0187-59ac-a2cd-f051fb56d359"


def test_find_cards_by_team_sin_catalogo_conserva_consulta_historica(db):
    seeded = seed_versioned_cpu_roster(db)

    cards = find_cards_by_team(db, seeded["team"].id)
    catalog_ids = {card.catalog_id for card in cards}

    assert catalog_ids == {
        seeded["retired_catalog"].id,
        seeded["active_catalog"].id,
    }


def test_find_cards_by_team_puede_limitarse_a_un_catalogo(db):
    seeded = seed_versioned_cpu_roster(db)

    cards = find_cards_by_team(
        db,
        seeded["team"].id,
        catalog_id=seeded["active_catalog"].id,
    )

    assert cards
    assert {card.catalog_id for card in cards} == {seeded["active_catalog"].id}
    retired_ids = {card.id for card in seeded["retired_cards"]}
    returned_ids = {card.id for card in cards}
    assert returned_ids.isdisjoint(retired_ids)


def test_starter_pack_solo_entrega_cartas_del_catalogo_activo(db, monkeypatch):
    """Ni las cartas retiradas ni las de un candidato entran al sobre inicial."""
    seeded = seed_versioned_cpu_roster(db)
    pools = {}

    def capture(team_cards, other_cards):
        pools.update(team=team_cards, other=other_cards)
        return list(team_cards)

    monkeypatch.setattr("app.services.pack_service.select_starter_cards", capture)
    other_team = Team(id=OTHER_TEAM_ID, abbreviation="OTH", name="Other", city="Other")
    user = User(username="starter", hashed_password="x")
    db.add_all([other_team, user])
    db.flush()
    for catalog in (seeded["retired_catalog"], seeded["active_catalog"]):
        db.add(PlayerCardModel(
            id=f"other-{catalog.status}", name="Other", position="C", overall=70,
            team_id=other_team.id, catalog_id=catalog.id,
            card_edition_id=catalog.card_edition_id,
        ))
    db.commit()

    cards = PackService.assign_starter_pack(
        db, user_id=user.id, team_id=seeded["team"].id
    )

    active_id = seeded["active_catalog"].id
    assert cards
    assert {card.catalog_id for card in pools["team"]} == {active_id}
    assert [card.id for card in pools["other"]] == ["other-ACTIVE"]


def test_starter_pack_sin_catalogo_activo_no_completa_el_onboarding(db):
    seeded = seed_versioned_cpu_roster(db)
    seeded["active_catalog"].status = "RETIRED"
    user = User(username="starter", hashed_password="x")
    db.add(user)
    db.commit()

    with pytest.raises(PackPoolError):
        PackService.assign_starter_pack(
            db, user_id=user.id, team_id=seeded["team"].id
        )
    db.rollback()

    assert not db.get(User, user.id).has_completed_onboarding
