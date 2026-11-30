"""Contrato dos repositórios de credenciais e sessões (#202), em cada implementação."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import event

from app.api.dependencias import Repositorios
from app.aplicacao.erros import EmailJaCadastrado, UsuarioNaoEncontrado
from app.dominio.sessao import Sessao
from app.dominio.usuario import Usuario
from app.infra.persistencia.modelos_orm import CredencialModelo
from app.infra.persistencia.repositorios_sql import CredencialRepositorioSql

T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)


def novo_usuario(repos: Repositorios, email: str = "ana@exemplo.com") -> Usuario:
    usuario = Usuario("Ana", email, criado_em=T0)
    repos.usuarios.salvar(usuario)
    return usuario


def sessao(usuario: Usuario, token_hash: str = "h1", dias: int = 1) -> Sessao:
    return Sessao(usuario.id, token_hash, T0, T0 + timedelta(days=dias))


# --- Credenciais ------------------------------------------------------------------


def test_credencial_ida_e_volta_e_troca(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    assert repos.credenciais.hash_da_senha(ana.id) is None
    repos.credenciais.salvar(ana.id, "hash-1")
    repos.credenciais.salvar(ana.id, "hash-2")
    assert repos.credenciais.hash_da_senha(ana.id) == "hash-2"


def test_credencial_de_usuario_inexistente_e_recusada(repos: Repositorios) -> None:
    inexistente = uuid4()
    with pytest.raises(UsuarioNaoEncontrado):
        repos.credenciais.salvar(inexistente, "hash")


def test_remover_usuario_remove_a_credencial(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    repos.credenciais.salvar(ana.id, "hash")
    repos.usuarios.remover(ana.id)
    assert repos.credenciais.hash_da_senha(ana.id) is None


def test_cadastrar_grava_usuario_e_credencial(repos: Repositorios) -> None:
    ana = Usuario("Ana", "ana@exemplo.com", criado_em=T0)
    repos.credenciais.cadastrar(ana, "hash")
    assert repos.usuarios.por_email("ana@exemplo.com") == ana
    assert repos.credenciais.hash_da_senha(ana.id) == "hash"


def test_cadastrar_email_repetido_nao_grava_nada(repos: Repositorios) -> None:
    ana = Usuario("Ana", "ana@exemplo.com", criado_em=T0)
    repos.credenciais.cadastrar(ana, "hash-da-ana")
    outra = Usuario("Outra", "ANA@exemplo.com", criado_em=T0)

    with pytest.raises(EmailJaCadastrado):
        repos.credenciais.cadastrar(outra, "hash-da-outra")

    assert repos.usuarios.por_id(outra.id) is None
    assert repos.credenciais.hash_da_senha(outra.id) is None
    assert repos.credenciais.hash_da_senha(ana.id) == "hash-da-ana"


def test_cadastrar_desfaz_o_usuario_se_a_credencial_falha(repos: Repositorios) -> None:
    """Revisão do #213: uma falha ao gravar a credencial não pode deixar a conta sem senha."""
    if not isinstance(repos.credenciais, CredencialRepositorioSql):
        pytest.skip("só o SQL grava em etapas que podem falhar separadamente")

    def falhar(*_args) -> None:
        raise RuntimeError("falha ao gravar a credencial")

    ana = Usuario("Ana", "ana@exemplo.com", criado_em=T0)
    event.listen(CredencialModelo, "before_insert", falhar)
    try:
        with pytest.raises(RuntimeError):
            repos.credenciais.cadastrar(ana, "hash")
    finally:
        event.remove(CredencialModelo, "before_insert", falhar)

    assert repos.usuarios.por_email("ana@exemplo.com") is None
    repos.credenciais.cadastrar(ana, "hash")  # o email continua livre
    assert repos.credenciais.hash_da_senha(ana.id) == "hash"


# --- Sessões ----------------------------------------------------------------------


def test_sessao_ida_e_volta_pelo_hash(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    original = sessao(ana)
    repos.sessoes.salvar(original)
    assert repos.sessoes.por_token_hash("h1") == original
    assert repos.sessoes.por_token_hash("outro") is None


def test_sessao_de_usuario_inexistente_e_recusada(repos: Repositorios) -> None:
    sem_dono = Sessao(uuid4(), "h", T0, T0 + timedelta(days=1))
    with pytest.raises(UsuarioNaoEncontrado):
        repos.sessoes.salvar(sem_dono)


def test_remover_sessao(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    fica, sai = sessao(ana, "fica"), sessao(ana, "sai")
    repos.sessoes.salvar(fica)
    repos.sessoes.salvar(sai)
    assert repos.sessoes.remover(sai.id) is True
    assert repos.sessoes.remover(sai.id) is False
    assert repos.sessoes.por_token_hash("sai") is None
    assert repos.sessoes.por_token_hash("fica") == fica


def test_remover_sessoes_do_usuario_nao_mexe_nas_de_outro(repos: Repositorios) -> None:
    ana, bia = novo_usuario(repos), novo_usuario(repos, "bia@exemplo.com")
    repos.sessoes.salvar(sessao(ana, "a1"))
    repos.sessoes.salvar(sessao(ana, "a2"))
    repos.sessoes.salvar(sessao(bia, "b1"))
    assert repos.sessoes.remover_do_usuario(ana.id) == 2
    assert repos.sessoes.por_token_hash("a1") is None
    assert repos.sessoes.por_token_hash("b1") is not None


def test_remover_expiradas(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    repos.sessoes.salvar(sessao(ana, "curta", dias=1))
    repos.sessoes.salvar(sessao(ana, "longa", dias=10))
    assert repos.sessoes.remover_expiradas(T0 + timedelta(days=1)) == 1
    assert repos.sessoes.por_token_hash("curta") is None
    assert repos.sessoes.por_token_hash("longa") is not None


def test_remover_usuario_encerra_as_sessoes(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    repos.sessoes.salvar(sessao(ana))
    repos.usuarios.remover(ana.id)
    assert repos.sessoes.por_token_hash("h1") is None
