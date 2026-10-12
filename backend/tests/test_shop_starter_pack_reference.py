"""El reclamo del sobre acepta la referencia UUID entregada por el PWA."""

from types import SimpleNamespace

from app.routers.shop import claim_starter_pack


TEAM_ID = "22f7f84e-0187-59ac-a2cd-f051fb56d359"


def test_starter_pack_compares_uuid_resolved_against_base_team(monkeypatch):
    captured: dict[str, str] = {}
    monkeypatch.setattr(
        "app.routers.shop.get_user_by_id",
        lambda *_args: SimpleNamespace(has_completed_onboarding=False),
    )
    monkeypatch.setattr(
        "app.routers.shop.get_user_team",
        lambda *_args: SimpleNamespace(base_team_id=TEAM_ID),
    )
    monkeypatch.setattr(
        "app.routers.shop.get_team_by_id",
        lambda *_args: SimpleNamespace(id=TEAM_ID, abbreviation="DLR"),
    )
    monkeypatch.setattr(
        "app.routers.shop.resolve_team_to_uuid",
        lambda *_args: TEAM_ID,
    )
    monkeypatch.setattr(
        "app.routers.shop.PackService.assign_starter_pack",
        lambda _db, *, user_id, team_id: captured.update(
            user_id=user_id, team_id=team_id
        ) or [],
    )

    result = claim_starter_pack(
        team_id=TEAM_ID.upper(), db=object(), user_id="user-1"
    )

    assert captured == {"user_id": "user-1", "team_id": TEAM_ID}
    assert result["cards_claimed"] == 0
