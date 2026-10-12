"""Contratos de respuesta para repertorios de cartas V1."""

from app.schemas.cards import PlayerCardSchema
from app.schemas.shop import StarterPackResponseSchema
from app.schemas.user import UserInventoryResponseSchema


V1_PITCHER_CARD = {
    "id": "card-1",
    "team_id": "team-1",
    "team_primary_color": "#123456",
    "team_secondary_color": "#abcdef",
    "name": "Pitcher V1",
    "number": "35",
    "position": "SP",
    "overall": 80,
    "rarity": "COMMON",
    "is_two_way": False,
    "bat_side": "S",
    "throw_hand": "R",
    "power": 30,
    "contact": 30,
    "velocity": 88,
    "control": 76,
    "movement": 81,
    "repertoire": [
        {
            "pitch_type": "SLIDER",
            "source_pitch_type": "ST",
            "pitch_family": "BREAKING",
            "usage": 0.38,
            "pitch_count": 434,
        }
    ],
}


def test_player_card_schema_accepts_v1_repertoire_without_per_pitch_attributes():
    card = PlayerCardSchema.model_validate(V1_PITCHER_CARD)

    assert card.repertoire is not None
    assert card.repertoire[0].pitch_type == "SLIDER"
    assert card.repertoire[0].velocity is None
    assert card.repertoire[0].control is None
    assert card.repertoire[0].movement is None
    assert card.team_primary_color == "#123456"
    assert card.team_secondary_color == "#abcdef"
    assert card.bat_side == "S"
    assert card.throw_hand == "R"


def test_starter_pack_response_accepts_v1_repertoire():
    response = StarterPackResponseSchema.model_validate(
        {
            "message": "ok",
            "user_id": "user-1",
            "cards_claimed": 1,
            "cards": [V1_PITCHER_CARD],
        }
    )

    assert response.cards[0].repertoire[0].pitch_type == "SLIDER"


def test_inventory_response_accepts_v1_repertoire():
    response = UserInventoryResponseSchema.model_validate(
        {
            "user_id": "user-1",
            "total_cards": 1,
            "inventory": [
                {
                    "inventory_id": "inventory-1",
                    "acquired_at": "2026-10-12T00:00:00Z",
                    "card": V1_PITCHER_CARD,
                }
            ],
        }
    )

    assert response.inventory[0].card.repertoire[0].movement is None
