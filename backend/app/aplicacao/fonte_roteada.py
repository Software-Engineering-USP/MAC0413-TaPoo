"""Leituras de cada estação buscadas na fonte do provedor dela (#242).

O inventário vem de uma fonte só (a ANA, que também lista as estações do Cemaden), mas
as leituras podem vir de fontes diferentes. Quem decide é `Estacao.provedor_leituras`,
gravado na sincronização (#241).
"""

from collections.abc import Mapping
from datetime import datetime, timedelta

from app.aplicacao.erros import EstacaoNaoEncontrada, LeiturasNaoIntegradas
from app.aplicacao.filtros import FiltroEstacoes
from app.aplicacao.portas import EstacaoRepositorio, FonteDadosHidrologicos
from app.dominio.alerta import RegraAlerta
from app.dominio.enums import OrigemDados, ProvedorLeituras
from app.dominio.estacao import Estacao
from app.dominio.medicao import Medicao
from app.dominio.periodo import Periodo


class FonteRoteada(FonteDadosHidrologicos):
    """Composite: o inventário vai para `inventario`; as leituras, para a fonte do provedor.

    - Estação com provedor registrado: a fonte registrada para ele busca as leituras.
    - Estação sem provedor (não telemétrica): segue para `inventario`, como antes.
    - Provedor sem fonte registrada: `LeiturasNaoIntegradas`, sem consultar ninguém.

    A estação é lida do repositório, onde a sincronização a gravou com o provedor.
    """

    def __init__(
        self,
        inventario: FonteDadosHidrologicos,
        leituras: Mapping[ProvedorLeituras, FonteDadosHidrologicos],
        estacoes: EstacaoRepositorio,
    ) -> None:
        self._inventario = inventario
        self._leituras = dict(leituras)
        self._estacoes = estacoes

    @property
    def carregar_na_inicializacao(self) -> bool:
        return self._inventario.carregar_na_inicializacao

    @property
    def origem_dados(self) -> OrigemDados:
        return self._inventario.origem_dados

    @property
    def provedores_de_leituras(self) -> frozenset[ProvedorLeituras]:
        return frozenset(self._leituras)

    def regras_iniciais(self) -> list[RegraAlerta]:
        return self._inventario.regras_iniciais()

    def listar_estacoes(self, filtro: FiltroEstacoes) -> list[Estacao]:
        return self._inventario.listar_estacoes(filtro)

    def buscar_estacao(self, codigo: int) -> Estacao | None:
        return self._inventario.buscar_estacao(codigo)

    def janela_maxima_da_coleta(self, codigo: int) -> timedelta | None:
        """A janela que a fonte das leituras da estação pede; sem fonte, nenhuma."""
        try:
            return self.fonte_das_leituras(codigo).janela_maxima_da_coleta(codigo)
        except (EstacaoNaoEncontrada, LeiturasNaoIntegradas):
            return None

    def buscar_medicoes(
        self, codigo: int, periodo: Periodo, alteradas_desde: datetime | None = None
    ) -> list[Medicao]:
        return self.fonte_das_leituras(codigo).buscar_medicoes(codigo, periodo, alteradas_desde)

    def fonte_das_leituras(self, codigo: int) -> FonteDadosHidrologicos:
        estacao = self._estacoes.por_codigo(codigo)
        if estacao is None:
            raise EstacaoNaoEncontrada(codigo)
        provedor = estacao.provedor_leituras
        if provedor is None:
            return self._inventario
        fonte = self._leituras.get(provedor)
        if fonte is None:
            raise LeiturasNaoIntegradas(codigo, provedor)
        return fonte
