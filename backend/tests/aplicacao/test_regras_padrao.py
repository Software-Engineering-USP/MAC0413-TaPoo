"""Regra genérica de chuva para estações sem regra de chuva própria."""

from datetime import UTC, datetime, timedelta

from app.aplicacao.monitoramento import MonitorarEstacoes
from app.aplicacao.portas import NormaisClimatologicas
from app.aplicacao.regras_padrao import RegrasComPadraoDeChuva
from app.dominio.alerta import RegraChuvaAcumulada, RegraCotaReferencia
from app.dominio.enums import ProvedorLeituras, Severidade, TipoEstacao
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.medicao import MedicaoChuva
from app.dominio.municipio import Municipio
from app.dominio.normal_climatologica import NormalClimatologica
from app.dominio.regra_chuva_clima import RegraChuvaPeloClima
from app.infra.memoria.repositorios import (
    AlertaRepositorioMemoria,
    EstacaoRepositorioMemoria,
    MedicaoRepositorioMemoria,
    RegraRepositorioMemoria,
)

# 1º de dezembro, 15h em Brasília.
AGORA = datetime(2026, 12, 1, 18, tzinfo=UTC)
SAO_PAULO = Coordenada(-23.56, -46.70)


def estacao(codigo: int, **kw) -> Estacao:
    dados = {
        "tipo": TipoEstacao.PLUVIOMETRICA,
        "provedor_leituras": ProvedorLeituras.CEMADEN,
    } | kw
    return Estacao(
        codigo, f"E{codigo}", coordenada=SAO_PAULO, municipio=Municipio("SP", "SP"), **dados
    )


PLUVIOMETRO = estacao(1)
CONVENCIONAL = estacao(2, telemetrica=False)
# Fluviométrica convencional: não mede chuva.
FLUVIOMETRO = estacao(3, tipo=TipoEstacao.FLUVIOMETRICA, telemetrica=False)
COM_REGRA_DE_CHUVA = estacao(4)
COM_REGRA_DE_COTA = estacao(5, tipo=TipoEstacao.FLUVIOMETRICA)
COM_REGRA_INATIVA = estacao(6)

MIRANTE = NormalClimatologica(
    83781,
    "SAO PAULO(MIR.de SANTANA)",
    "SP",
    Coordenada(-23.50, -46.62),
    (288.2, 246.8, 214.4, 85.8, 70.4, 55.6, 45.5, 32.3, 82.8, 127.5, 144.7, 231.3),
)


class Normais(NormaisClimatologicas):
    def __init__(self, *normais: NormalClimatologica) -> None:
        self._normais = list(normais)
        self.consultas = 0

    def todas(self) -> list[NormalClimatologica]:
        self.consultas += 1
        return list(self._normais)


def montar(normais=None, relogio=lambda: AGORA):
    estacoes = EstacaoRepositorioMemoria()
    estacoes.salvar_varias(
        [
            PLUVIOMETRO,
            CONVENCIONAL,
            FLUVIOMETRO,
            COM_REGRA_DE_CHUVA,
            COM_REGRA_DE_COTA,
            COM_REGRA_INATIVA,
        ]
    )
    cadastradas = RegraRepositorioMemoria(
        [
            RegraChuvaAcumulada(4, timedelta(hours=1), 10, 20, 30),
            RegraCotaReferencia(5, 100, 200, 300),
            RegraChuvaAcumulada(6, timedelta(hours=1), 10, 20, 30, ativa=False),
        ]
    )
    normais = normais or Normais(MIRANTE)
    regras = RegrasComPadraoDeChuva(cadastradas, estacoes, normais, relogio=relogio)
    return regras, estacoes, normais


def test_pluviometro_telemetrico_sem_regra_ganha_a_generica() -> None:
    regras, _, _ = montar()
    [regra] = regras.da_estacao(1)

    assert isinstance(regra, RegraChuvaPeloClima)
    assert regra.codigo_estacao == 1
    assert regra.mes == 12
    assert regra.referencia == "SAO PAULO(MIR.de SANTANA) (SP)"
    assert (regra.limite_moderado_mm, regra.limite_alto_mm, regra.limite_extremo_mm) == (
        46.3,
        81.0,
        115.7,
    )


def test_regra_de_chuva_cadastrada_prevalece() -> None:
    regras, _, _ = montar()
    [regra] = regras.da_estacao(4)
    assert type(regra) is RegraChuvaAcumulada


def test_regra_de_cota_nao_impede_a_de_chuva() -> None:
    """A fluviométrica telemétrica mede chuva; a cota cadastrada não cobre isso."""
    regras, _, _ = montar()
    tipos = [type(regra) for regra in regras.da_estacao(5)]
    assert tipos == [RegraCotaReferencia, RegraChuvaPeloClima]


def test_regra_de_chuva_inativa_nao_impede_a_generica() -> None:
    regras, _, _ = montar()
    tipos = [type(regra) for regra in regras.da_estacao(6)]
    assert tipos == [RegraChuvaAcumulada, RegraChuvaPeloClima]


def test_sem_leituras_recentes_ou_sem_chuva_nao_ha_generica() -> None:
    regras, _, _ = montar()
    assert regras.da_estacao(2) == []  # convencional: sem leituras recentes
    assert regras.da_estacao(3) == []  # fluviométrica convencional: não mede chuva


def test_sem_normal_do_mes_nao_ha_generica() -> None:
    sem_dezembro = NormalClimatologica(1, "X", "SP", SAO_PAULO, (100.0,) * 11 + (None,))
    regras, _, _ = montar(Normais(sem_dezembro))
    assert regras.da_estacao(1) == []


def test_estacao_ainda_nao_sincronizada_ganha_a_regra_quando_chegar() -> None:
    regras, estacoes, _ = montar()
    assert regras.da_estacao(99) == []

    estacoes.salvar_varias([estacao(99)])
    assert [type(r) for r in regras.da_estacao(99)] == [RegraChuvaPeloClima]


def test_regra_fica_guardada_ate_o_mes_virar() -> None:
    agora = [AGORA]
    regras, _, normais = montar(relogio=lambda: agora[0])

    primeira = regras.da_estacao(1)[0]
    assert regras.da_estacao(1)[0] is primeira
    assert normais.consultas == 1

    # 1º de janeiro, 0h30 em Brasília: novo mês, nova normal.
    agora[0] = datetime(2027, 1, 1, 3, 30, tzinfo=UTC)
    janeiro = regras.da_estacao(1)[0]
    assert janeiro.mes == 1
    assert janeiro.limite_moderado_mm == 57.6  # 20% de 288,2 mm
    assert normais.consultas == 2


def test_monitoramento_abre_alerta_pela_regra_generica() -> None:
    regras, _, _ = montar()
    medicoes = MedicaoRepositorioMemoria()
    medicoes.salvar_varias(
        [
            MedicaoChuva(1, AGORA - timedelta(hours=3), 40.0),
            MedicaoChuva(1, AGORA - timedelta(hours=1), 50.0),
        ]
    )
    alertas = AlertaRepositorioMemoria()
    monitorar = MonitorarEstacoes(medicoes, regras, alertas, relogio=lambda: AGORA)

    alerta = monitorar.executar(1)

    # 90 mm em 24 h, entre o limite de alerta (81,0) e o de emergência (115,7).
    assert alerta is not None
    assert alerta.severidade is Severidade.ALERTA
    assert "90.0 mm em 24 h" in alerta.mensagem
    assert alertas.ativo_da_estacao(1) is alerta
