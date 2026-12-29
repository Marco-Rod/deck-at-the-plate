"""Marcador y corredores en raw_pitch_events; turnos bajo presión por bateador.

Los eventos ya cargados quedan con estas columnas en NULL. Se completan al
volver a ingerir la ventana: el hash del payload cambia y el upsert los
actualiza. Mientras tanto, Clutch usa el valor neutral.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0047"
down_revision: Union[str, None] = "0046"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_RAW_COLUMNS = (
    ("bat_score", sa.SmallInteger()),
    ("fld_score", sa.SmallInteger()),
    ("on_1b", sa.Integer()),
    ("on_2b", sa.Integer()),
    ("on_3b", sa.Integer()),
)


def upgrade() -> None:
    for name, type_ in _RAW_COLUMNS:
        op.add_column("raw_pitch_events", sa.Column(name, type_, nullable=True))
    for prefix in ("pressure", "regular"):
        op.add_column(
            "batter_season_stats",
            sa.Column(f"{prefix}_pa", sa.Integer(), nullable=False, server_default="0"),
        )
        op.add_column(
            "batter_season_stats",
            sa.Column(f"{prefix}_woba", sa.Numeric(6, 5), nullable=True),
        )


def downgrade() -> None:
    for prefix in ("regular", "pressure"):
        op.drop_column("batter_season_stats", f"{prefix}_woba")
        op.drop_column("batter_season_stats", f"{prefix}_pa")
    for name, _type in reversed(_RAW_COLUMNS):
        op.drop_column("raw_pitch_events", name)
