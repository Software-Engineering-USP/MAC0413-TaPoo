"""Contrato dos repositórios de preferências de notificação (#208), em cada implementação."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.api.dependencias import Repositorios
from app.aplicacao.erros import UsuarioNaoEncontrado
from app.dominio.enums import CanalNotificacao, Severidade
from app.dominio.preferencia import PreferenciaDeNotificacao
from app.dominio.usuario import Usuario

T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)
EMAIL = CanalNotificacao.EMAIL


def novo_usuario(repos: Repositorios, email: str = "ana@exemplo.com") -> Usuario:
    usuario = Usuario("Ana", email, criado_em=T0)
    repos.usuarios.salvar(usuario)
    return usuario


def test_preferencia_ida_e_volta(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    original = PreferenciaDeNotificacao(ana.id, ativa=True, severidade_minima=Severidade.ATENCAO)
    repos.preferencias.salvar(original)
    assert repos.preferencias.do_canal(ana.id, EMAIL) == original
    assert repos.preferencias.do_usuario(ana.id) == [original]


def test_sem_preferencia_gravada(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    assert repos.preferencias.do_canal(ana.id, EMAIL) is None
    assert repos.preferencias.do_usuario(ana.id) == []


def test_mesmo_canal_atualiza_e_mantem_o_id(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    primeira = PreferenciaDeNotificacao(ana.id)
    repos.preferencias.salvar(primeira)
    repos.preferencias.salvar(PreferenciaDeNotificacao(ana.id, ativa=True))

    gravadas = repos.preferencias.do_usuario(ana.id)
    assert len(gravadas) == 1
    assert gravadas[0].ativa is True
    assert gravadas[0].id == primeira.id


def test_preferencias_isoladas_por_usuario(repos: Repositorios) -> None:
    ana, bia = novo_usuario(repos), novo_usuario(repos, "bia@exemplo.com")
    repos.preferencias.salvar(PreferenciaDeNotificacao(ana.id, ativa=True))
    assert repos.preferencias.do_usuario(bia.id) == []


def test_preferencia_de_usuario_inexistente_e_recusada(repos: Repositorios) -> None:
    sem_dono = PreferenciaDeNotificacao(uuid4())
    with pytest.raises(UsuarioNaoEncontrado):
        repos.preferencias.salvar(sem_dono)


def test_remover_usuario_remove_as_preferencias(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    repos.preferencias.salvar(PreferenciaDeNotificacao(ana.id, ativa=True))
    repos.usuarios.remover(ana.id)
    assert repos.preferencias.do_usuario(ana.id) == []
