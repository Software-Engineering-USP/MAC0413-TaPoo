"""Preferências de notificação (issue #208; docs/decisoes.md, decisão 7).

Revisão: 0004
Anterior: 0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "preferencias_notificacao",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column(
            "canal",
            sa.Enum("EMAIL", name="canalnotificacao", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column("ativa", sa.Boolean(), nullable=False),
        sa.Column(
            "severidade_minima",
            sa.Enum(
                "NORMAL",
                "ATENCAO",
                "ALERTA",
                "EMERGENCIA",
                name="severidade",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("usuario_id", "canal", name="uq_preferencias_usuario_canal"),
    )


def downgrade() -> None:
    op.drop_table("preferencias_notificacao")
