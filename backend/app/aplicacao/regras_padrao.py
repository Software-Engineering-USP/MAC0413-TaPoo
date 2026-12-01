"""Regra genérica de chuva para estações sem regra de chuva própria.

Decorator sobre `RegraRepositorio`: devolve as regras cadastradas e, quando a estação
telemétrica mede chuva e não tem regra de chuva acumulada, acrescenta uma
`RegraChuvaPeloClima`. O monitoramento e a consulta não sabem da diferença: para eles,
a estação simplesmente tem mais uma regra.
"""

from collections.abc import Callable
from datetime import datetime
from threading import Lock

from app.aplicacao.chuva_mensal import FUSO_MES
from app.aplicacao.portas import EstacaoRepositorio, NormaisClimatologicas, RegraRepositorio
from app.dominio.alerta import RegraAlerta, RegraChuvaAcumulada
from app.dominio.enums import Grandeza
from app.dominio.estacao import Estacao
from app.dominio.normal_climatologica import mais_proxima
from app.dominio.regra_chuva_clima import RegraChuvaPeloClima
from app.dominio.tempo import agora_utc


class RegrasComPadraoDeChuva(RegraRepositorio):
    """Regras cadastradas e, se faltar regra de chuva, a genérica pelo clima local.

    - Só estação telemétrica que mede chuva: sem leituras recentes, não há o que avaliar.
    - Uma regra de chuva acumulada cadastrada, ativa, prevalece: a genérica não entra.
    - O mês é o do calendário brasileiro, como na chuva do mês. A regra de cada estação
      fica guardada até o mês virar, porque procurar a normal mais próxima percorre
      todas as estações do INMET.
    """

    def __init__(
        self,
        regras: RegraRepositorio,
        estacoes: EstacaoRepositorio,
        normais: NormaisClimatologicas,
        *,
        relogio: Callable[[], datetime] = agora_utc,
    ) -> None:
        self._regras = regras
        self._estacoes = estacoes
        self._normais = normais
        self._relogio = relogio
        self._geradas: dict[tuple[int, int], RegraChuvaPeloClima | None] = {}
        self._lock = Lock()

    def da_estacao(self, codigo: int) -> list[RegraAlerta]:
        regras = self._regras.da_estacao(codigo)
        if any(isinstance(regra, RegraChuvaAcumulada) and regra.ativa for regra in regras):
            return regras
        padrao = self.padrao_da_estacao(codigo)
        return [*regras, padrao] if padrao is not None else regras

    def padrao_da_estacao(self, codigo: int) -> RegraChuvaPeloClima | None:
        estacao = self._estacoes.por_codigo(codigo)
        if estacao is None:
            # Ainda não sincronizada: não guarda nada, para tentar de novo depois.
            return None
        mes = self._relogio().astimezone(FUSO_MES).month
        with self._lock:
            chave = (codigo, mes)
            if chave not in self._geradas:
                self._geradas[chave] = self._gerar(estacao, mes)
            return self._geradas[chave]

    def _gerar(self, estacao: Estacao, mes: int) -> RegraChuvaPeloClima | None:
        if not estacao.telemetrica or not estacao.mede(Grandeza.CHUVA):
            return None
        encontrada = mais_proxima(self._normais.todas(), estacao.coordenada, mes)
        if encontrada is None:
            return None
        normal, _ = encontrada
        normal_do_mes = normal.chuva_do_mes(mes)
        if normal_do_mes is None:
            return None
        return RegraChuvaPeloClima(
            estacao.codigo,
            referencia=f"{normal.nome} ({normal.uf})",
            mes=mes,
            normal_do_mes_mm=normal_do_mes,
            normal_anual_mm=normal.chuva_anual_mm,
        )
