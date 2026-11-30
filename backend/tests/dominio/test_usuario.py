from datetime import datetime

import pytest

from app.dominio.enums import StatusUsuario
from app.dominio.erros import DadoInvalido
from app.dominio.usuario import TAMANHO_MAXIMO_NOME, Usuario, normalizar_email


def test_usuario_novo_comeca_ativo_com_id_e_data_em_utc() -> None:
    usuario = Usuario("Ana", "ana@exemplo.com")
    assert usuario.ativo
    assert usuario.status is StatusUsuario.ATIVO
    assert usuario.criado_em.utcoffset().total_seconds() == 0
    assert Usuario("Ana", "outra@exemplo.com").id != usuario.id


def test_email_e_normalizado() -> None:
    assert Usuario("Ana", "  Ana.Silva@Exemplo.COM ").email == "ana.silva@exemplo.com"
    assert normalizar_email(" X@Y.Z ") == "x@y.z"


def test_nome_junta_espacos_repetidos() -> None:
    assert Usuario("  Ana   Maria  ", "ana@exemplo.com").nome == "Ana Maria"


@pytest.mark.parametrize("nome", ["", "   ", "a" * (TAMANHO_MAXIMO_NOME + 1)])
def test_nome_invalido(nome: str) -> None:
    with pytest.raises(DadoInvalido, match="nome"):
        Usuario(nome, "ana@exemplo.com")


@pytest.mark.parametrize(
    "email",
    [
        "",
        "ana",
        "ana@",
        "@exemplo.com",
        "ana@exemplo",
        "a na@exemplo.com",
        "ana@exemplo\t.com",
        "a@b@c.com",
        "ana@.com",
        "ana@exemplo.",
        "ana@exemplo..com",
    ],
)
def test_email_invalido(email: str) -> None:
    with pytest.raises(DadoInvalido, match="email"):
        Usuario("Ana", email)


def test_email_com_subdominio_e_mais_no_local_e_aceito() -> None:
    assert Usuario("Ana", "ana+tapoo@mail.exemplo.com.br").email == "ana+tapoo@mail.exemplo.com.br"


def test_validacao_de_email_e_rapida_mesmo_com_entrada_patologica() -> None:
    """A expressão regular antiga fazia backtracking em entradas como esta."""
    from time import perf_counter

    from app.dominio.usuario import formato_de_email_valido

    inicio = perf_counter()
    assert not formato_de_email_valido("a@" + "a" * 50_000 + "!")
    assert perf_counter() - inicio < 0.5


def test_email_longo_demais() -> None:
    with pytest.raises(DadoInvalido, match="email"):
        Usuario("Ana", "a" * 250 + "@exemplo.com")


def test_criado_em_precisa_ter_fuso() -> None:
    with pytest.raises(DadoInvalido, match="criado_em"):
        Usuario("Ana", "ana@exemplo.com", criado_em=datetime(2026, 1, 1))


def test_suspender_e_reativar() -> None:
    usuario = Usuario("Ana", "ana@exemplo.com")
    usuario.suspender()
    assert usuario.status is StatusUsuario.SUSPENSO
    assert not usuario.ativo
    usuario.reativar()
    assert usuario.ativo
