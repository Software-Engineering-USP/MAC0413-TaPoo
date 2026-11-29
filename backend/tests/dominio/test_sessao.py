from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.dominio.erros import DadoInvalido
from app.dominio.sessao import (
    TAMANHO_MAXIMO_SENHA,
    TAMANHO_MINIMO_SENHA,
    Sessao,
    exigir_senha_valida,
)

T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)


def test_senha_valida_volta_igual() -> None:
    assert exigir_senha_valida(" com espaços ") == " com espaços "


@pytest.mark.parametrize(
    ("senha", "trecho"),
    [
        ("", "vazia"),
        (" " * 10, "vazia"),
        ("a" * (TAMANHO_MINIMO_SENHA - 1), "pelo menos"),
        ("a" * (TAMANHO_MAXIMO_SENHA + 1), "passa de"),
    ],
)
def test_senha_invalida(senha: str, trecho: str) -> None:
    with pytest.raises(DadoInvalido, match=trecho):
        exigir_senha_valida(senha)


def test_sessao_expira_no_instante_de_expiracao() -> None:
    sessao = Sessao(uuid4(), "abc", T0, T0 + timedelta(days=1))
    assert not sessao.expirada(T0)
    assert not sessao.expirada(T0 + timedelta(hours=23, minutes=59))
    assert sessao.expirada(T0 + timedelta(days=1))


def test_sessao_precisa_expirar_depois_de_criada() -> None:
    with pytest.raises(DadoInvalido, match="expirar depois"):
        Sessao(uuid4(), "abc", T0, T0)


def test_sessao_exige_hash_e_datas_com_fuso() -> None:
    with pytest.raises(DadoInvalido, match="hash"):
        Sessao(uuid4(), "", T0, T0 + timedelta(days=1))
    with pytest.raises(DadoInvalido, match="criada_em"):
        Sessao(uuid4(), "abc", datetime(2026, 1, 1), T0 + timedelta(days=1))
    with pytest.raises(DadoInvalido, match="agora"):
        Sessao(uuid4(), "abc", T0, T0 + timedelta(days=1)).expirada(datetime(2026, 1, 2))
