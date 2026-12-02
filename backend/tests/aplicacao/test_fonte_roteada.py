"""Leituras de cada estação buscadas na fonte do provedor dela (#242)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.aplicacao.erros import EstacaoNaoEncontrada, LeiturasNaoIntegradas
from app.aplicacao.filtros import FiltroEstacoes
from app.aplicacao.fonte_roteada import FonteRoteada
from app.dominio.enums import OrigemDados, ProvedorLeituras, TipoEstacao
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.medicao import MedicaoChuva
from app.dominio.municipio import Municipio
from app.dominio.periodo import Periodo
from app.infra.memoria.repositorios import EstacaoRepositorioMemoria
from tests.aplicacao.fakes import FonteStub

T0 = datetime(2026, 1, 10, 12, tzinfo=UTC)
PERIODO = Periodo(T0 - timedelta(hours=1), T0)


def estacao(codigo: int, **kw) -> Estacao:
    return Estacao(
        codigo,
        f"E{codigo}",
        TipoEstacao.PLUVIOMETRICA,
        Coordenada(0, 0),
        Municipio("X", "SP"),
        **kw,
    )


ANA = estacao(1)
CEMADEN = estacao(2, provedor_leituras=ProvedorLeituras.CEMADEN)
CONVENCIONAL = estacao(3, telemetrica=False)


def fonte_com_leitura() -> FonteStub:
    medicoes = [MedicaoChuva(codigo, T0, 1.0) for codigo in (1, 2, 3)]
    return FonteStub([ANA, CEMADEN, CONVENCIONAL], medicoes)


def roteada(leituras_extras=None) -> tuple[FonteRoteada, FonteStub]:
    inventario = fonte_com_leitura()
    estacoes = EstacaoRepositorioMemoria()
    estacoes.salvar_varias([ANA, CEMADEN, CONVENCIONAL])
    leituras = {ProvedorLeituras.ANA: inventario, **(leituras_extras or {})}
    return FonteRoteada(inventario, leituras, estacoes), inventario


def test_inventario_e_propriedades_vem_da_fonte_principal() -> None:
    fonte, inventario = roteada()

    assert fonte.listar_estacoes(FiltroEstacoes()) == inventario.estacoes
    assert fonte.buscar_estacao(2) == CEMADEN
    assert fonte.origem_dados is OrigemDados.REAL
    assert fonte.carregar_na_inicializacao is True
    assert fonte.regras_iniciais() == []
    assert fonte.provedores_de_leituras == {ProvedorLeituras.ANA}


def test_estacao_da_ana_busca_na_fonte_da_ana() -> None:
    fonte, inventario = roteada()

    assert [m.codigo_estacao for m in fonte.buscar_medicoes(1, PERIODO)] == [1]
    assert [codigo for codigo, *_ in inventario.chamadas] == [1]


def test_provedor_sem_fonte_registrada_nao_consulta_ninguem() -> None:
    fonte, inventario = roteada()

    with pytest.raises(LeiturasNaoIntegradas, match="estação 2 vêm do CEMADEN") as erro:
        fonte.buscar_medicoes(2, PERIODO)

    assert erro.value.provedor is ProvedorLeituras.CEMADEN
    assert inventario.chamadas == []


def test_provedor_registrado_busca_na_propria_fonte() -> None:
    cemaden = FonteStub([], [MedicaoChuva(2, T0, 7.0)])
    fonte, inventario = roteada({ProvedorLeituras.CEMADEN: cemaden})

    assert [m.valor for m in fonte.buscar_medicoes(2, PERIODO)] == [7.0]
    assert [codigo for codigo, *_ in cemaden.chamadas] == [2]
    assert inventario.chamadas == []
    assert fonte.provedores_de_leituras == {ProvedorLeituras.ANA, ProvedorLeituras.CEMADEN}


def test_estacao_sem_provedor_segue_para_a_fonte_principal() -> None:
    """Não telemétrica: comportamento de antes do roteamento (a fonte simulada depende dele)."""
    fonte, inventario = roteada()

    assert [m.codigo_estacao for m in fonte.buscar_medicoes(3, PERIODO)] == [3]
    assert [codigo for codigo, *_ in inventario.chamadas] == [3]


def test_estacao_desconhecida() -> None:
    fonte, _ = roteada()

    with pytest.raises(EstacaoNaoEncontrada):
        fonte.buscar_medicoes(99, PERIODO)


class FonteComJanela(FonteStub):
    def janela_maxima_da_coleta(self, codigo: int) -> timedelta | None:
        return timedelta(hours=5)


def test_janela_da_coleta_vem_da_fonte_das_leituras_da_estacao() -> None:
    fonte, _ = roteada({ProvedorLeituras.CEMADEN: FonteComJanela([], [])})

    assert fonte.janela_maxima_da_coleta(2) == timedelta(hours=5)
    # A fonte da ANA não pede janela; a estação convencional segue para o inventário.
    assert fonte.janela_maxima_da_coleta(1) is None
    assert fonte.janela_maxima_da_coleta(3) is None


def test_sem_fonte_ou_estacao_nao_ha_janela_da_coleta() -> None:
    fonte, _ = roteada()

    assert fonte.janela_maxima_da_coleta(2) is None  # Cemaden sem fonte registrada
    assert fonte.janela_maxima_da_coleta(99) is None  # estação desconhecida
