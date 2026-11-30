from uuid import uuid4

import pytest

from app.aplicacao.erros import TokenInvalido
from app.aplicacao.preferencias import Descadastrar
from app.dominio.enums import CanalNotificacao, Severidade
from app.dominio.preferencia import PreferenciaDeNotificacao
from app.dominio.usuario import Usuario
from app.infra.memoria.repositorios import (
    PreferenciaRepositorioMemoria,
    UsuarioRepositorioMemoria,
)
from app.infra.seguranca.tokens import TokensDeDescadastroHmac

EMAIL = CanalNotificacao.EMAIL


@pytest.fixture
def cenario():
    usuarios = UsuarioRepositorioMemoria()
    preferencias = PreferenciaRepositorioMemoria(usuarios)
    ana = Usuario("Ana", "ana@exemplo.com")
    usuarios.salvar(ana)
    preferencias.salvar(
        PreferenciaDeNotificacao(ana.id, ativa=True, severidade_minima=Severidade.ATENCAO)
    )
    tokens = TokensDeDescadastroHmac("s" * 40)
    return ana, preferencias, tokens, Descadastrar(preferencias, tokens)


def test_conferir_nao_muda_nada(cenario) -> None:
    ana, preferencias, tokens, descadastrar = cenario
    assert descadastrar.conferir(tokens.gerar(ana.id, EMAIL)) is EMAIL
    assert preferencias.do_canal(ana.id, EMAIL).ativa


def test_executar_desliga_e_mantem_a_severidade(cenario) -> None:
    ana, preferencias, tokens, descadastrar = cenario
    token = tokens.gerar(ana.id, EMAIL)

    assert descadastrar.executar(token) is EMAIL
    assert descadastrar.executar(token) is EMAIL  # repetir o link não faz mal

    preferencia = preferencias.do_canal(ana.id, EMAIL)
    assert not preferencia.ativa
    assert preferencia.severidade_minima is Severidade.ATENCAO


def test_sem_preferencia_gravada_nao_cria_nada(cenario) -> None:
    _, preferencias, tokens, descadastrar = cenario
    outro = uuid4()
    descadastrar.executar(tokens.gerar(outro, EMAIL))
    assert preferencias.do_canal(outro, EMAIL) is None


def test_token_invalido(cenario) -> None:
    *_, descadastrar = cenario
    with pytest.raises(TokenInvalido):
        descadastrar.conferir("nao-e-token")
    with pytest.raises(TokenInvalido):
        descadastrar.executar("nao-e-token")
