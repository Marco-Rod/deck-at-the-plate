"""Cartas tácticas del mazo predeterminado (t1 a t4).

Cada partida reparte estas cuatro cartas, pero ninguna migración ni el ETL las
creaba: en una base nueva la tabla quedaba vacía. Los datos van escritos aquí y
no importados de la aplicación para que la migración no cambie con el código.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0048"
down_revision: Union[str, None] = "0047"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


tactic_cards = sa.table(
    "tactic_cards",
    sa.column("id", sa.String),
    sa.column("name", sa.String),
    sa.column("category", sa.String),
    sa.column("target_role", sa.String),
    sa.column("effects", sa.JSON),
    sa.column("description", sa.String),
    sa.column("effect_schema_version", sa.Integer),
)


def _card(card_id: str, name: str, role: str, attribute: str, value: int, description: str) -> dict:
    return {
        "id": card_id,
        "name": name,
        "category": "BUFF",
        "target_role": role,
        "effects": [{"attribute": attribute, "modifier_type": "PERCENTAGE", "value": value}],
        "description": description,
        "effect_schema_version": 1,
    }


DEFAULT_CARDS = [
    _card("t1", "Trampa de Efecto", "PITCHER", "movimiento", 15, "+15% de movimiento durante este turno al bate."),
    _card("t2", "Paciencia en el Plato", "BATTER", "vision", 20, "+20% de visión al dejar pasar lanzamientos en este turno al bate."),
    _card("t3", "Batazo de Contacto", "BATTER", "contacto", 15, "+15% de contacto durante este turno al bate."),
    _card("t4", "Swing de Barril", "BATTER", "poder", 25, "+25% de poder durante este turno al bate."),
]


def upgrade() -> None:
    # Una base que ya tenga alguna de estas cartas conserva la suya.
    existing = set(op.get_bind().execute(sa.select(tactic_cards.c.id)).scalars())
    missing = [card for card in DEFAULT_CARDS if card["id"] not in existing]
    if missing:
        op.bulk_insert(tactic_cards, missing)


def downgrade() -> None:
    op.execute(
        tactic_cards.delete().where(tactic_cards.c.id.in_([card["id"] for card in DEFAULT_CARDS]))
    )
