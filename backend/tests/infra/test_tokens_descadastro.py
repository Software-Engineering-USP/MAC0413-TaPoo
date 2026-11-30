import base64
from uuid import uuid4

import pytest

from app.aplicacao.erros import TokenInvalido
from app.dominio.enums import CanalNotificacao
from app.infra.seguranca.tokens import TokensDeDescadastroHmac

SEGREDO = "s" * 40
EMAIL = CanalNotificacao.EMAIL


def test_token_identifica_o_dono_e_o_canal() -> None:
    tokens = TokensDeDescadastroHmac(SEGREDO)
    usuario_id = uuid4()
    token = tokens.gerar(usuario_id, EMAIL)

    assert tokens.ler(token) == (usuario_id, EMAIL)
    # Cabe numa URL sem escapar nada.
    assert set(token) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.")


def test_token_de_outro_segredo_nao_vale() -> None:
    token = TokensDeDescadastroHmac("o" * 40).gerar(uuid4(), EMAIL)
    tokens = TokensDeDescadastroHmac(SEGREDO)
    with pytest.raises(TokenInvalido):
        tokens.ler(token)


def test_trocar_o_dono_invalida_a_assinatura() -> None:
    tokens = TokensDeDescadastroHmac(SEGREDO)
    _, assinatura = tokens.gerar(uuid4(), EMAIL).split(".")
    outro = base64.urlsafe_b64encode(f"{uuid4().hex}.EMAIL".encode()).rstrip(b"=").decode()
    adulterado = f"{outro}.{assinatura}"
    with pytest.raises(TokenInvalido):
        tokens.ler(adulterado)


@pytest.mark.parametrize("token", ["", "abc", "a.b.c", "!!!.???", "YWJj.YWJj"])
def test_tokens_malformados_sao_invalidos(token: str) -> None:
    tokens = TokensDeDescadastroHmac(SEGREDO)
    with pytest.raises(TokenInvalido):
        tokens.ler(token)


def test_dados_assinados_mas_sem_sentido_sao_invalidos() -> None:
    """Mesmo com a assinatura certa, um canal desconhecido não é aceito."""
    tokens = TokensDeDescadastroHmac(SEGREDO)
    dados = f"{uuid4().hex}.POMBO".encode()
    assinatura = tokens._assinar(dados)

    def b64(valor: bytes) -> str:
        return base64.urlsafe_b64encode(valor).rstrip(b"=").decode()

    token = f"{b64(dados)}.{b64(assinatura)}"
    with pytest.raises(TokenInvalido):
        tokens.ler(token)


def test_segredo_vazio_e_recusado() -> None:
    with pytest.raises(ValueError, match="segredo"):
        TokensDeDescadastroHmac("")
