"""Fonte de dados de exemplo, no lugar da ANA enquanto o adaptador real não existe.

Implementa a mesma porta (`FonteDadosHidrologicos`) que `FonteAna`. As estações
são FICTÍCIAS (códigos 9000000x), posicionadas em cidades reais só para o mapa fazer
sentido. As séries são horárias e determinísticas, terminando em `agora`, e foram
montadas para cobrir cenários de alerta:

- 90000001 (SP, fluviométrica): rio subindo até a faixa de ALERTA;
- 90000002 (SP, pluviométrica): chuva fraca, NORMAL;
- 90000003 (MG, fluviométrica): rio estável, NORMAL;
- 90000004 (RJ, pluviométrica): chuva forte nas últimas 24 h, EMERGENCIA;
- 90000005 (MG, pluviométrica convencional): não telemétrica, sem coleta automática.

As demais (90000006 a 90000020, em `ESTACOES_EXTRAS`) espalham o mapa por mais
estados e cobrem todas as faixas: cada fluviométrica tem nível estável dentro de uma
faixa da cota 300/400/500 cm, e cada pluviométrica uma chuva constante nas últimas
24 h dentro de uma faixa do limite 30/50/80 mm.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from math import sin

from app.aplicacao.filtros import FiltroEstacoes
from app.aplicacao.portas import FonteDadosHidrologicos
from app.dominio.alerta import (
    RegraAlerta,
    RegraChuvaAcumulada,
    RegraChuvaPrevisao,
    RegraCotaReferencia,
)
from app.dominio.enums import OrigemDados, TipoEstacao
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.medicao import Medicao, MedicaoChuva, MedicaoNivel, MedicaoVazao
from app.dominio.municipio import Municipio
from app.dominio.periodo import Periodo
from app.dominio.tempo import agora_utc, exigir_utc

HISTORICO = timedelta(days=7)

CODIGO_ESTACAO_TIETE = 90000001
CODIGO_ESTACAO_CAMPINAS = 90000002
CODIGO_ESTACAO_VELHAS = 90000003
CODIGO_ESTACAO_PETROPOLIS = 90000004
CODIGO_ESTACAO_OURO_PRETO = 90000005

# Estações extras: (código, nome, tipo, lat, lon, uf, município, rio, severidade esperada).
# A severidade escolhe o perfil das medições; as regras de alerta são as de sempre.
ESTACOES_EXTRAS = (
    (
        90000006,
        "Rio Pinheiros - Butantã (exemplo)",
        "F",
        -23.565,
        -46.705,
        "SP",
        "São Paulo",
        "Rio Pinheiros",
        "ATENCAO",
    ),
    (
        90000007,
        "Ribeirão Jaguaré (exemplo)",
        "F",
        -23.556,
        -46.742,
        "SP",
        "Osasco",
        "Ribeirão Jaguaré",
        "EMERGENCIA",
    ),
    (90000008, "Santos (exemplo)", "P", -23.96, -46.33, "SP", "Santos", None, "ATENCAO"),
    (
        90000009,
        "Ribeirão Preto (exemplo)",
        "P",
        -21.18,
        -47.81,
        "SP",
        "Ribeirão Preto",
        None,
        "NORMAL",
    ),
    (
        90000010,
        "Paraíba do Sul - São José dos Campos (exemplo)",
        "F",
        -23.18,
        -45.88,
        "SP",
        "São José dos Campos",
        "Rio Paraíba do Sul",
        "NORMAL",
    ),
    (
        90000011,
        "Jacarepaguá - Rio de Janeiro (exemplo)",
        "P",
        -22.96,
        -43.37,
        "RJ",
        "Rio de Janeiro",
        None,
        "ALERTA",
    ),
    (
        90000012,
        "Nova Friburgo (exemplo)",
        "P",
        -22.28,
        -42.53,
        "RJ",
        "Nova Friburgo",
        None,
        "ATENCAO",
    ),
    (
        90000013,
        "Rio Paraibuna - Juiz de Fora (exemplo)",
        "F",
        -21.76,
        -43.35,
        "MG",
        "Juiz de Fora",
        "Rio Paraibuna",
        "ALERTA",
    ),
    (
        90000014,
        "Lago Guaíba - Porto Alegre (exemplo)",
        "F",
        -30.03,
        -51.23,
        "RS",
        "Porto Alegre",
        "Lago Guaíba",
        "EMERGENCIA",
    ),
    (
        90000015,
        "Caxias do Sul (exemplo)",
        "P",
        -29.17,
        -51.18,
        "RS",
        "Caxias do Sul",
        None,
        "NORMAL",
    ),
    (
        90000016,
        "Rio Itajaí-Açu - Blumenau (exemplo)",
        "F",
        -26.92,
        -49.07,
        "SC",
        "Blumenau",
        "Rio Itajaí-Açu",
        "ALERTA",
    ),
    (
        90000017,
        "Rio Capibaribe - Recife (exemplo)",
        "F",
        -8.05,
        -34.90,
        "PE",
        "Recife",
        "Rio Capibaribe",
        "ATENCAO",
    ),
    (90000018, "Salvador (exemplo)", "P", -12.97, -38.50, "BA", "Salvador", None, "NORMAL"),
    (
        90000019,
        "Rio Negro - Manaus (exemplo)",
        "F",
        -3.14,
        -60.02,
        "AM",
        "Manaus",
        "Rio Negro",
        "ATENCAO",
    ),
    (90000020, "Curitiba (exemplo)", "P", -25.43, -49.27, "PR", "Curitiba", None, "NORMAL"),
)

CODIGOS_ESTACOES_SIMULADAS = (
    CODIGO_ESTACAO_TIETE,
    CODIGO_ESTACAO_CAMPINAS,
    CODIGO_ESTACAO_VELHAS,
    CODIGO_ESTACAO_PETROPOLIS,
    CODIGO_ESTACAO_OURO_PRETO,
    *(extra[0] for extra in ESTACOES_EXTRAS),
)

# Perfis: função de "horas antes de agora" -> valor.
Perfil = Callable[[float], float]


def _rio_subindo(h: float) -> float:
    return max(250.0, 440.0 - 4.0 * h)  # cm; chega a 440 cm agora


def _rio_estavel(h: float) -> float:
    return 150.0 + 5.0 * sin(h / 6)


def _chuva_fraca(h: float) -> float:
    return round(max(0.0, 0.6 * sin(h / 3)), 1)


def _chuva_forte_recente(h: float) -> float:
    return 4.0 if h < 24 else 0.2  # 96 mm nas últimas 24 h


def _sem_chuva(h: float) -> float:
    return 0.0


def _nivel_estavel_em(base_cm: float) -> Perfil:
    return lambda h: base_cm + 4.0 * sin(h / 5)


def _chuva_constante(mm_por_hora: float) -> Perfil:
    return lambda h: mm_por_hora if h < 24 else 0.0


# Valores no meio de cada faixa das regras extras (cota 300/400/500 cm, chuva 30/50/80 mm).
NIVEL_POR_SEVERIDADE = {"NORMAL": 200.0, "ATENCAO": 340.0, "ALERTA": 440.0, "EMERGENCIA": 540.0}
CHUVA_POR_SEVERIDADE = {"NORMAL": 0.3, "ATENCAO": 1.6, "ALERTA": 2.6, "EMERGENCIA": 4.0}


def _vazao_de(nivel: Perfil) -> Perfil:
    return lambda h: round(0.002 * nivel(h) ** 1.5, 1)  # curva-chave fictícia


def _estacoes_e_perfis() -> list[tuple[Estacao, dict[type[Medicao], Perfil]]]:
    def estacao(codigo, nome, tipo, lat, lon, uf, municipio, rio=None, telemetrica=True):
        return Estacao(
            codigo,
            nome,
            tipo,
            Coordenada(lat, lon),
            Municipio(municipio, uf),
            rio=rio,
            telemetrica=telemetrica,
        )

    fluvio, pluvio = TipoEstacao.FLUVIOMETRICA, TipoEstacao.PLUVIOMETRICA
    return [
        (
            estacao(
                CODIGO_ESTACAO_TIETE,
                "Rio Tietê - São Paulo (exemplo)",
                fluvio,
                -23.52,
                -46.63,
                "SP",
                "São Paulo",
                rio="Rio Tietê",
            ),
            {
                MedicaoNivel: _rio_subindo,
                MedicaoVazao: _vazao_de(_rio_subindo),
                MedicaoChuva: _chuva_fraca,
            },
        ),
        (
            estacao(
                CODIGO_ESTACAO_CAMPINAS,
                "Campinas (exemplo)",
                pluvio,
                -22.91,
                -47.06,
                "SP",
                "Campinas",
            ),
            {MedicaoChuva: _chuva_fraca},
        ),
        (
            estacao(
                CODIGO_ESTACAO_VELHAS,
                "Rio das Velhas - Belo Horizonte (exemplo)",
                fluvio,
                -19.92,
                -43.94,
                "MG",
                "Belo Horizonte",
                rio="Rio das Velhas",
            ),
            {
                MedicaoNivel: _rio_estavel,
                MedicaoVazao: _vazao_de(_rio_estavel),
                MedicaoChuva: _sem_chuva,
            },
        ),
        (
            estacao(
                CODIGO_ESTACAO_PETROPOLIS,
                "Petrópolis (exemplo)",
                pluvio,
                -22.51,
                -43.18,
                "RJ",
                "Petrópolis",
            ),
            {MedicaoChuva: _chuva_forte_recente},
        ),
        (
            estacao(
                CODIGO_ESTACAO_OURO_PRETO,
                "Ouro Preto (exemplo)",
                pluvio,
                -20.39,
                -43.50,
                "MG",
                "Ouro Preto",
                telemetrica=False,
            ),
            {MedicaoChuva: _sem_chuva},
        ),
        *(_extra(*dados, estacao) for dados in ESTACOES_EXTRAS),
    ]


def _extra(codigo, nome, tipo, lat, lon, uf, municipio, rio, severidade, estacao):
    if tipo == "F":
        nivel = _nivel_estavel_em(NIVEL_POR_SEVERIDADE[severidade])
        e = estacao(codigo, nome, TipoEstacao.FLUVIOMETRICA, lat, lon, uf, municipio, rio=rio)
        return e, {MedicaoNivel: nivel, MedicaoVazao: _vazao_de(nivel), MedicaoChuva: _chuva_fraca}
    e = estacao(codigo, nome, TipoEstacao.PLUVIOMETRICA, lat, lon, uf, municipio)
    return e, {MedicaoChuva: _chuva_constante(CHUVA_POR_SEVERIDADE[severidade])}


def regras_de_exemplo() -> list[RegraAlerta]:
    """Cotas e limites fictícios; no TaPoo real são configurados por estação."""
    chuva_24h = {
        "janela": timedelta(hours=24),
        "limite_moderado_mm": 30,
        "limite_alto_mm": 50,
        "limite_extremo_mm": 80,
    }
    return [
        RegraCotaReferencia(
            CODIGO_ESTACAO_TIETE, cota_atencao_cm=300, cota_alerta_cm=400, cota_inundacao_cm=500
        ),
        RegraChuvaAcumulada(CODIGO_ESTACAO_CAMPINAS, **chuva_24h),
        RegraCotaReferencia(
            CODIGO_ESTACAO_VELHAS, cota_atencao_cm=250, cota_alerta_cm=320, cota_inundacao_cm=400
        ),
        RegraChuvaAcumulada(CODIGO_ESTACAO_PETROPOLIS, **chuva_24h),
        RegraChuvaPrevisao(
            CODIGO_ESTACAO_PETROPOLIS,
            Coordenada(-22.51, -43.18),
            janela=timedelta(hours=24),
            limite_moderado_mm=30,
            limite_alto_mm=50,
            limite_extremo_mm=80,
        ),
        *(_regra_extra(codigo, tipo) for codigo, _, tipo, *_ in ESTACOES_EXTRAS),
    ]


def _regra_extra(codigo: int, tipo: str) -> RegraAlerta:
    if tipo == "F":
        return RegraCotaReferencia(
            codigo, cota_atencao_cm=300, cota_alerta_cm=400, cota_inundacao_cm=500
        )
    return RegraChuvaAcumulada(
        codigo,
        janela=timedelta(hours=24),
        limite_moderado_mm=30,
        limite_alto_mm=50,
        limite_extremo_mm=80,
    )


class FonteFake(FonteDadosHidrologicos):
    def __init__(self, agora: datetime | None = None) -> None:
        agora = exigir_utc(agora or agora_utc())
        self._agora = agora.replace(minute=0, second=0, microsecond=0)
        self._dados = _estacoes_e_perfis()

    @property
    def origem_dados(self) -> OrigemDados:
        return OrigemDados.SIMULADO

    def regras_iniciais(self) -> list[RegraAlerta]:
        return regras_de_exemplo()

    def listar_estacoes(self, filtro: FiltroEstacoes) -> list[Estacao]:
        return [estacao for estacao, _ in self._dados if filtro.aceita(estacao)]

    def buscar_estacao(self, codigo: int) -> Estacao | None:
        return next((estacao for estacao, _ in self._dados if estacao.codigo == codigo), None)

    def buscar_medicoes(
        self, codigo: int, periodo: Periodo, alteradas_desde: datetime | None = None
    ) -> list[Medicao]:
        perfis = next((p for e, p in self._dados if e.codigo == codigo), None)
        if perfis is None:
            return []
        medicoes: list[Medicao] = []
        for instante in self._horas(periodo):
            if alteradas_desde is not None and instante <= alteradas_desde:
                continue
            horas_atras = (self._agora - instante) / timedelta(hours=1)
            for classe, perfil in perfis.items():
                medicoes.append(
                    classe(codigo, instante, perfil(horas_atras), atualizado_na_fonte_em=instante)
                )
        return medicoes

    def _horas(self, periodo: Periodo) -> list[datetime]:
        inicio = max(periodo.inicio, self._agora - HISTORICO)
        fim = min(periodo.fim, self._agora)
        atual = inicio.replace(minute=0, second=0, microsecond=0)
        if atual < inicio:
            atual += timedelta(hours=1)
        horas = []
        while atual <= fim:
            horas.append(atual)
            atual += timedelta(hours=1)
        return horas
