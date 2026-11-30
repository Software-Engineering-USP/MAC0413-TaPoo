"""Contas de usuário e locais salvos (docs/class-diagrams.md, diagrama 2; issue #201).

Revisão: 0002
Anterior: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "usuarios",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("nome", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum("ATIVO", "SUSPENSO", name="statususuario", native_enum=False, length=20),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_usuarios_email"),
    )

    op.create_table(
        "localizacoes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("nome_local", sa.String(length=200), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "locais_salvos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("localizacao_id", sa.Uuid(), nullable=False),
        sa.Column("rotulo", sa.String(length=40), nullable=False),
        sa.Column("raio_km", sa.Float(), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["localizacao_id"], ["localizacoes.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_locais_salvos_localizacao_id", "locais_salvos", ["localizacao_id"])
    op.create_index("ix_locais_salvos_usuario_criado", "locais_salvos", ["usuario_id", "criado_em"])


def downgrade() -> None:
    op.drop_index("ix_locais_salvos_usuario_criado", table_name="locais_salvos")
    op.drop_index("ix_locais_salvos_localizacao_id", table_name="locais_salvos")
    op.drop_table("locais_salvos")
    op.drop_table("localizacoes")
    op.drop_table("usuarios")
