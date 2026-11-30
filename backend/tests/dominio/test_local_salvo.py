from datetime import datetime
from uuid import uuid4

import pytest

from app.dominio.erros import DadoInvalido
from app.dominio.geografia import Coordenada
from app.dominio.local_salvo import (
    RAIO_MAXIMO_KM,
    RAIO_PADRAO_KM,
    TAMANHO_MAXIMO_NOME_LOCAL,
    TAMANHO_MAXIMO_ROTULO,
    Localizacao,
    LocalSalvo,
)

USP = Coordenada(-23.5613, -46.7303)


def local(**kw) -> LocalSalvo:
    kw.setdefault("localizacao", Localizacao(USP, "Cidade Universitária"))
    return LocalSalvo(kw.pop("usuario_id", uuid4()), kw.pop("rotulo", "USP"), **kw)


def test_localizacao_expoe_latitude_e_longitude() -> None:
    localizacao = Localizacao(USP)
    assert (localizacao.latitude, localizacao.longitude) == (-23.5613, -46.7303)
    assert localizacao.nome_local is None


@pytest.mark.parametrize("nome", ["", "  ", "x" * (TAMANHO_MAXIMO_NOME_LOCAL + 1)])
def test_nome_da_localizacao_invalido(nome: str) -> None:
    with pytest.raises(DadoInvalido, match="nome do local"):
        Localizacao(USP, nome)


def test_local_usa_raio_padrao() -> None:
    assert local().raio_km == RAIO_PADRAO_KM


def test_rotulo_junta_espacos_repetidos() -> None:
    assert local(rotulo="  Casa   da vó ").rotulo == "Casa da vó"


@pytest.mark.parametrize("rotulo", ["", "   ", "x" * (TAMANHO_MAXIMO_ROTULO + 1)])
def test_rotulo_invalido(rotulo: str) -> None:
    with pytest.raises(DadoInvalido, match="rótulo"):
        local(rotulo=rotulo)


@pytest.mark.parametrize("raio", [0, -1, RAIO_MAXIMO_KM + 0.1, float("nan"), float("inf")])
def test_raio_invalido(raio: float) -> None:
    with pytest.raises(DadoInvalido, match="raio"):
        local(raio_km=raio)


def test_raio_no_limite_e_aceito() -> None:
    assert local(raio_km=RAIO_MAXIMO_KM).raio_km == RAIO_MAXIMO_KM


def test_criado_em_precisa_ter_fuso() -> None:
    with pytest.raises(DadoInvalido, match="criado_em"):
        local(criado_em=datetime(2026, 1, 1))


def test_renomear_alterar_raio_e_mover_validam() -> None:
    salvo = local()
    salvo.renomear(" Trabalho ")
    salvo.alterar_raio(5)
    nova = Localizacao(Coordenada(-23.55, -46.63))
    salvo.mover(nova)
    assert (salvo.rotulo, salvo.raio_km, salvo.localizacao) == ("Trabalho", 5.0, nova)
    with pytest.raises(DadoInvalido):
        salvo.renomear("")
    with pytest.raises(DadoInvalido):
        salvo.alterar_raio(0)


def test_contem_pontos_dentro_do_raio() -> None:
    salvo = local(raio_km=2)
    assert salvo.contem(USP)
    assert salvo.contem(Coordenada(-23.5613 + 0.017, -46.7303))  # ~1,9 km ao norte
    assert not salvo.contem(Coordenada(-23.5613 + 0.019, -46.7303))  # ~2,1 km
