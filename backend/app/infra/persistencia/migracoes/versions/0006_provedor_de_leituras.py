"""Provedor das leituras e código adicional da estação (issue #241).

Revisão: 0006
Anterior: 0005

As estações já gravadas eram todas tratadas como da ANA: as telemétricas recebem `ANA`
e as demais ficam sem provedor. As do Cemaden são corrigidas na próxima sincronização
do inventário, que regrava a estação inteira.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("estacoes") as tabela:
        tabela.add_column(
            sa.Column(
                "provedor_leituras",
                sa.Enum("ANA", "CEMADEN", name="provedorleituras", native_enum=False, length=20),
                nullable=True,
            )
        )
        tabela.add_column(sa.Column("codigo_adicional", sa.String(length=50), nullable=True))
    estacoes = sa.table(
        "estacoes",
        sa.column("telemetrica", sa.Boolean()),
        sa.column("provedor_leituras", sa.String()),
    )
    op.execute(
        estacoes.update().where(estacoes.c.telemetrica.is_(True)).values(provedor_leituras="ANA")
    )


def downgrade() -> None:
    with op.batch_alter_table("estacoes") as tabela:
        tabela.drop_column("codigo_adicional")
        tabela.drop_column("provedor_leituras")
