"""Ambiente do Alembic.

`BancoDeDados.migrar()` passa a conexão em `config.attributes["connection"]`. Pela linha
de comando (`uv run alembic ...`, a partir de `backend/`), a URL vem de `DATABASE_URL`,
como na aplicação.
"""

from alembic import context
from sqlalchemy.engine import Connection

from app.configuracao import url_banco
from app.infra.persistencia.modelos_orm import Base
from app.infra.persistencia.repositorios_sql import criar_engine

alvo = Base.metadata


def _rodar(conexao: Connection) -> None:
    context.configure(
        connection=conexao,
        target_metadata=alvo,
        # O SQLite não altera colunas no lugar: o Alembic recria a tabela ("batch").
        render_as_batch=conexao.dialect.name == "sqlite",
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _online() -> None:
    conexao = context.config.attributes.get("connection")
    if conexao is not None:
        _rodar(conexao)
        return
    engine = criar_engine(url_banco())
    try:
        with engine.connect() as conexao:
            _rodar(conexao)
    finally:
        engine.dispose()


if context.is_offline_mode():
    context.configure(url=url_banco(), target_metadata=alvo, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    _online()
