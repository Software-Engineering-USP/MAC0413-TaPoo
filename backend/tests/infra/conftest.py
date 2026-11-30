"""Fixture `repos`: os contratos dos repositórios rodam contra cada implementação."""

import os
from collections.abc import Iterator

import pytest

from app.api.dependencias import Repositorios, criar_repositorios, repositorios_sql
from app.infra.persistencia.repositorios_sql import BancoDeDados

URL_POSTGRES = os.getenv("TEST_DATABASE_URL")

IMPLEMENTACOES = [
    "memoria",
    "sqlite",
    pytest.param(
        "postgres",
        marks=pytest.mark.skipif(not URL_POSTGRES, reason="TEST_DATABASE_URL não definida"),
    ),
]


@pytest.fixture(params=IMPLEMENTACOES)
def repos(request) -> Iterator[Repositorios]:
    if request.param == "memoria":
        yield criar_repositorios("memoria")
        return
    url = "sqlite://" if request.param == "sqlite" else URL_POSTGRES
    banco = BancoDeDados(url)
    banco.apagar_tabelas()  # cada teste começa com o banco vazio
    yield repositorios_sql(banco)
    banco.apagar_tabelas()
    banco.engine.dispose()
