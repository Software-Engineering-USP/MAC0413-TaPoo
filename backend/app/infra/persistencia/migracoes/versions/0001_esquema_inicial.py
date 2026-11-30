"""Esquema inicial: estações, medições e alertas.

É o esquema que `create_all` criava antes das migrações. Bancos que já tinham essas tabelas
são marcados nesta revisão sem recriar nada (`BancoDeDados.migrar`).

Revisão: 0001
Anterior: nenhuma
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(*valores: str, nome: str) -> sa.Enum:
    return sa.Enum(*valores, name=nome, native_enum=False, length=20)


def _data_hora() -> sa.DateTime:
    return sa.DateTime(timezone=True)


GRANDEZA = ("CHUVA", "NIVEL", "VAZAO")
ORIGEM = ("TELEMETRICA", "CONVENCIONAL", "SATELITE")
SEVERIDADE = ("NORMAL", "ATENCAO", "ALERTA", "EMERGENCIA")
CODIGO_ESTACAO = "estacoes.codigo"


def upgrade() -> None:
    op.create_table(
        "estacoes",
        sa.Column("codigo", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("nome", sa.String(length=200), nullable=False),
        sa.Column(
            "tipo", _enum("FLUVIOMETRICA", "PLUVIOMETRICA", nome="tipoestacao"), nullable=False
        ),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("uf", sa.String(length=2), nullable=False),
        sa.Column("municipio", sa.String(length=200), nullable=False),
        sa.Column("rio", sa.String(length=200), nullable=True),
        sa.Column("operando", sa.Boolean(), nullable=False),
        sa.Column("telemetrica", sa.Boolean(), nullable=False),
        sa.Column("atualizado_em", _data_hora(), nullable=False),
        sa.PrimaryKeyConstraint("codigo"),
    )
    op.create_index("ix_estacoes_uf", "estacoes", ["uf"])

    op.create_table(
        "medicoes",
        sa.Column("codigo_estacao", sa.Integer(), nullable=False),
        sa.Column("grandeza", _enum(*GRANDEZA, nome="grandeza"), nullable=False),
        sa.Column("data_hora_utc", _data_hora(), nullable=False),
        sa.Column("origem", _enum(*ORIGEM, nome="origemdado"), nullable=False),
        sa.Column("valor", sa.Float(), nullable=False),
        sa.Column(
            "consistencia", _enum("BRUTO", "CONSISTIDO", nome="nivelconsistencia"), nullable=False
        ),
        sa.Column("status_fonte", sa.String(length=50), nullable=True),
        sa.Column("atualizado_na_fonte_em", _data_hora(), nullable=True),
        sa.ForeignKeyConstraint(["codigo_estacao"], [CODIGO_ESTACAO], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("codigo_estacao", "grandeza", "data_hora_utc", "origem"),
    )

    op.create_table(
        "alertas",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("codigo_estacao", sa.Integer(), nullable=False),
        sa.Column("severidade", _enum(*SEVERIDADE, nome="severidade"), nullable=False),
        sa.Column("mensagem", sa.Text(), nullable=False),
        sa.Column("emitido_em", _data_hora(), nullable=False),
        sa.Column("status", _enum("ATIVO", "ENCERRADO", nome="statusalerta"), nullable=False),
        sa.Column("encerrado_em", _data_hora(), nullable=True),
        sa.Column("gatilho_grandeza", _enum(*GRANDEZA, nome="grandeza"), nullable=True),
        sa.Column("gatilho_data_hora_utc", _data_hora(), nullable=True),
        sa.Column("gatilho_origem", _enum(*ORIGEM, nome="origemdado"), nullable=True),
        sa.ForeignKeyConstraint(["codigo_estacao"], [CODIGO_ESTACAO], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_alertas_estacao_status", "alertas", ["codigo_estacao", "status"])

    op.create_table(
        "fatores_alerta",
        sa.Column("alerta_id", sa.Uuid(), nullable=False),
        sa.Column("posicao", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("descricao", sa.Text(), nullable=False),
        sa.Column("severidade", _enum(*SEVERIDADE, nome="severidade"), nullable=False),
        sa.Column("codigo_estacao", sa.Integer(), nullable=False),
        sa.Column("gatilho_grandeza", _enum(*GRANDEZA, nome="grandeza"), nullable=True),
        sa.Column("gatilho_data_hora_utc", _data_hora(), nullable=True),
        sa.Column("gatilho_origem", _enum(*ORIGEM, nome="origemdado"), nullable=True),
        sa.ForeignKeyConstraint(["alerta_id"], ["alertas.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["codigo_estacao"], [CODIGO_ESTACAO], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("alerta_id", "posicao"),
    )


def downgrade() -> None:
    op.drop_table("fatores_alerta")
    op.drop_index("ix_alertas_estacao_status", table_name="alertas")
    op.drop_table("alertas")
    op.drop_table("medicoes")
    op.drop_index("ix_estacoes_uf", table_name="estacoes")
    op.drop_table("estacoes")
