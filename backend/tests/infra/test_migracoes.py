"""Migrações do Alembic (#201): esquema igual aos modelos e bancos anteriores às migrações."""

import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from app.infra.persistencia.modelos_orm import Base
from app.infra.persistencia.repositorios_sql import (
    DIRETORIO_MIGRACOES,
    REVISAO_BASE,
    BancoDeDados,
)

URL_POSTGRES = os.getenv("TEST_DATABASE_URL")
REVISAO_ATUAL = "0005"
TABELAS_NOVAS = {
    "usuarios",
    "localizacoes",
    "locais_salvos",
    "credenciais",
    "sessoes",
    "preferencias_notificacao",
    "notificacoes",
}


@pytest.fixture(
    params=[
        "sqlite",
        pytest.param(
            "postgres",
            marks=pytest.mark.skipif(not URL_POSTGRES, reason="TEST_DATABASE_URL não definida"),
        ),
    ]
)
def banco(request) -> Iterator[BancoDeDados]:
    banco = BancoDeDados("sqlite://" if request.param == "sqlite" else URL_POSTGRES)
    banco.apagar_tabelas()
    yield banco
    banco.apagar_tabelas()
    banco.engine.dispose()


def revisao_atual(banco: BancoDeDados) -> str | None:
    with banco.engine.connect() as conexao:
        return MigrationContext.configure(conexao).get_current_revision()


def tabelas(banco: BancoDeDados) -> set[str]:
    return set(inspect(banco.engine).get_table_names())


def diferencas(banco: BancoDeDados) -> list:
    with banco.engine.connect() as conexao:
        contexto = MigrationContext.configure(conexao, opts={"compare_type": True})
        return compare_metadata(contexto, Base.metadata)


def test_migracoes_criam_o_mesmo_esquema_dos_modelos(banco: BancoDeDados) -> None:
    banco.migrar()
    assert diferencas(banco) == []
    assert revisao_atual(banco) == REVISAO_ATUAL


def test_migrar_de_novo_nao_muda_nada(banco: BancoDeDados) -> None:
    banco.migrar()
    banco.migrar()
    assert revisao_atual(banco) == REVISAO_ATUAL
    assert diferencas(banco) == []


def test_banco_criado_por_create_all_e_adotado_sem_perder_dados(banco: BancoDeDados) -> None:
    """Bancos de produção anteriores às migrações: tabelas base sem `alembic_version`."""
    base = [Base.metadata.tables[t] for t in ("estacoes", "medicoes", "alertas", "fatores_alerta")]
    Base.metadata.create_all(banco.engine, tables=base)
    with banco.engine.begin() as conexao:
        conexao.execute(
            text(
                "INSERT INTO estacoes VALUES (1, 'Estação', 'FLUVIOMETRICA', -23.5, -46.6,"
                " 'SP', 'São Paulo', NULL, true, true, '2026-01-01 12:00:00+00:00')"
            )
        )

    banco.migrar()

    assert revisao_atual(banco) == REVISAO_ATUAL
    assert TABELAS_NOVAS <= tabelas(banco)
    with banco.engine.connect() as conexao:
        assert conexao.scalar(text("SELECT count(*) FROM estacoes")) == 1
    assert diferencas(banco) == []


def test_banco_antigo_sem_fatores_ganha_a_tabela_que_faltava(banco: BancoDeDados) -> None:
    """Antes de `fatores_alerta` existir, o `create_all` só criava as outras três."""
    base = [Base.metadata.tables[t] for t in ("estacoes", "medicoes", "alertas")]
    Base.metadata.create_all(banco.engine, tables=base)

    banco.migrar()

    assert "fatores_alerta" in tabelas(banco)
    assert diferencas(banco) == []


def test_downgrade_volta_ao_esquema_base(banco: BancoDeDados) -> None:
    banco.migrar()
    config = Config()
    config.set_main_option("script_location", str(DIRETORIO_MIGRACOES))
    with banco.engine.begin() as conexao:
        config.attributes["connection"] = conexao
        command.downgrade(config, REVISAO_BASE)
    assert revisao_atual(banco) == REVISAO_BASE
    assert not TABELAS_NOVAS & tabelas(banco)
    assert "estacoes" in tabelas(banco)
