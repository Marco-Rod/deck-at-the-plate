"""Las cartas que reparte cada partida existen y tienen efecto en el motor."""

import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.engine.tactic_resolver import accumulate_tactic_effects, new_default_tactic_modifiers
from app.models import TacticCard
from app.services.game_session_service import DEFAULT_TACTICS_DECK

_PATH = Path(__file__).resolve().parent.parent / "alembic/versions/0048_default_tactic_cards.py"
_spec = importlib.util.spec_from_file_location("migration_0048", _PATH)
migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(migration)


def test_la_migracion_crea_el_mazo_predeterminado_con_efecto_real():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        TacticCard.__table__.create(conn)
        conn.execute(
            TacticCard.__table__.insert().values(
                id="t2", name="Propia", category="BUFF", target_role="BATTER", effects=[]
            )
        )
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
        cards = {row.id: row for row in conn.execute(sa.select(TacticCard.__table__))}

    assert set(DEFAULT_TACTICS_DECK) <= set(cards)
    assert cards["t2"].name == "Propia"
    for card in migration.DEFAULT_CARDS:
        mods = accumulate_tactic_effects(
            card["effects"], is_pitcher_tactic=card["target_role"] == "PITCHER"
        )
        assert mods != new_default_tactic_modifiers(), card["id"]
