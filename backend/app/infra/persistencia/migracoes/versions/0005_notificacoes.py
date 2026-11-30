"""Registro dos avisos entregues (issue #209).

Revisão: 0005
Anterior: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "notificacoes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("local_id", sa.Uuid(), nullable=False),
        sa.Column("alerta_id", sa.Uuid(), nullable=False),
        sa.Column(
            "canal",
            sa.Enum("EMAIL", name="canalnotificacao", native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column(
            "severidade",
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
        sa.Column("enviada_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["local_id"], ["locais_salvos.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["alerta_id"], ["alertas.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notificacoes_usuario_id", "notificacoes", ["usuario_id"])
    op.create_index("ix_notificacoes_alerta_id", "notificacoes", ["alerta_id"])
    op.create_index(
        "ix_notificacoes_local_canal_enviada",
        "notificacoes",
        ["local_id", "canal", "enviada_em"],
    )


def downgrade() -> None:
    op.drop_index("ix_notificacoes_local_canal_enviada", table_name="notificacoes")
    op.drop_index("ix_notificacoes_alerta_id", table_name="notificacoes")
    op.drop_index("ix_notificacoes_usuario_id", table_name="notificacoes")
    op.drop_table("notificacoes")
