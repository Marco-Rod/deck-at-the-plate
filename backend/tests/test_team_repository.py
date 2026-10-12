"""Contratos de referencias públicas para franquicias GAME."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Team
from app.repositories.team_repository import get_team_by_ref, resolve_team_to_uuid


TEAM_ID = "22f7f84e-0187-59ac-a2cd-f051fb56d359"


def test_resolve_team_reference_accepts_uppercase_uuid_from_pwa():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    try:
        team = Team(
            id=TEAM_ID,
            abbreviation="AXO",
            name="Axolotes",
            city="México",
            is_cpu=True,
        )
        db.add(team)
        db.commit()

        assert resolve_team_to_uuid(db, TEAM_ID.upper()) == TEAM_ID
        assert get_team_by_ref(db, TEAM_ID.upper()).id == TEAM_ID
        assert resolve_team_to_uuid(db, "axo") == TEAM_ID
    finally:
        db.close()
        engine.dispose()
