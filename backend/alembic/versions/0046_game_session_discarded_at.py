"""discarded_at en game_sessions: descartar una partida pendiente.

La fila no se borra porque la telemetría de jugadas y lanzamientos la
referencia. Es una columna y no una clave de ``state_data`` porque cada jugada
reescribe ese JSON completo y podría deshacer el descarte.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0046"
down_revision: Union[str, None] = "0045"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "game_sessions",
        sa.Column("discarded_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("game_sessions", "discarded_at")
