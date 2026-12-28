"""created_at / updated_at en game_sessions (continuidad de partida, P4).

Para ofrecer al jugador su partida pendiente hay que saber cuál jugó por última
vez. ``game_sessions`` no guardaba ninguna fecha y su ``id`` es aleatorio, así
que no existía un orden fiable.

Las columnas son NULLABLE y SIN backfill: no se conoce la fecha real de las
partidas anteriores. Siguen siendo recuperables, pero se ordenan después de
cualquier partida con fecha, y reciben ``updated_at`` en su próxima jugada.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0045"
down_revision: Union[str, None] = "0044"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "game_sessions",
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "game_sessions",
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("game_sessions", "updated_at")
    op.drop_column("game_sessions", "created_at")
