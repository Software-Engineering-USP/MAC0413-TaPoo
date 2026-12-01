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
REVISAO_ATUAL = "0006"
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


def config_alembic() -> Config:
    config = Config()
    config.set_main_option("script_location", str(DIRETORIO_MIGRACOES))
    return config


def criar_banco_legado(banco: BancoDeDados, *, sem: tuple[str, ...] = ()) -> None:
    """Banco anterior às migrações: o esquema da revisão base, sem `alembic_version`.

    Montado pela própria revisão base, e não pelos modelos atuais, porque as colunas
    que migrações posteriores acrescentam às tabelas base não existiam nesses bancos.
    """
    config = config_alembic()
    with banco.engine.begin() as conexao:
        config.attributes["connection"] = conexao
        command.upgrade(config, REVISAO_BASE)
        for tabela in (*sem, "alembic_version"):
            conexao.exec_driver_sql(f"DROP TABLE {tabela}")


def test_banco_criado_por_create_all_e_adotado_sem_perder_dados(banco: BancoDeDados) -> None:
    """Bancos de produção anteriores às migrações: tabelas base sem `alembic_version`."""
    criar_banco_legado(banco)
    with banco.engine.begin() as conexao:
        conexao.execute(
            text(
                "INSERT INTO estacoes VALUES (1, 'Estação', 'FLUVIOMETRICA', -23.5, -46.6,"
                " 'SP', 'São Paulo', NULL, true, true, '2026-01-01 12:00:00+00:00'),"
                " (2, 'Convencional', 'PLUVIOMETRICA', -23.5, -46.6,"
                " 'SP', 'São Paulo', NULL, true, false, '2026-01-01 12:00:00+00:00')"
            )
        )

    banco.migrar()

    assert revisao_atual(banco) == REVISAO_ATUAL
    assert TABELAS_NOVAS <= tabelas(banco)
    with banco.engine.connect() as conexao:
        provedores = conexao.execute(
            text("SELECT codigo, provedor_leituras FROM estacoes ORDER BY codigo")
        ).all()
    # As estações já gravadas eram da ANA; só as telemétricas têm leituras a buscar.
    assert [tuple(linha) for linha in provedores] == [(1, "ANA"), (2, None)]
    assert diferencas(banco) == []


def test_banco_antigo_sem_fatores_ganha_a_tabela_que_faltava(banco: BancoDeDados) -> None:
    """Antes de `fatores_alerta` existir, o `create_all` só criava as outras três."""
    criar_banco_legado(banco, sem=("fatores_alerta",))

    banco.migrar()

    assert "fatores_alerta" in tabelas(banco)
    assert diferencas(banco) == []


def test_downgrade_volta_ao_esquema_base(banco: BancoDeDados) -> None:
    banco.migrar()
    config = config_alembic()
    with banco.engine.begin() as conexao:
        config.attributes["connection"] = conexao
        command.downgrade(config, REVISAO_BASE)
    assert revisao_atual(banco) == REVISAO_BASE
    assert not TABELAS_NOVAS & tabelas(banco)
    assert "estacoes" in tabelas(banco)
