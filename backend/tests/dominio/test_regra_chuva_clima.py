from datetime import UTC, datetime, timedelta

import pytest

from app.dominio.enums import Grandeza, Severidade, TipoRegraAlerta
from app.dominio.erros import DadoInvalido
from app.dominio.medicao import MedicaoChuva, SerieTemporal
from app.dominio.regra_chuva_clima import (
    JANELA_CHUVA_PELO_CLIMA,
    PISOS_CHUVA_PELO_CLIMA_MM,
    RegraChuvaPeloClima,
    limites_chuva_pelo_clima,
)

AGORA = datetime(2026, 12, 1, 18, tzinfo=UTC)


@pytest.mark.parametrize(
    ("normal_do_mes", "normal_anual", "esperado"),
    [
        # Clima úmido: os limites sobem com a normal (Belém, março).
        (506.0, 3308.0, (101.2, 177.1, 253.0)),
        # Curitiba, janeiro.
        (226.0, 1631.0, (45.2, 79.1, 113.0)),
        # Mês seco num lugar chuvoso: a base é a média mensal do ano (Manaus, agosto).
        (56.0, 2362.0, (39.4, 68.9, 98.4)),
        # Semiárido: os pisos seguram os limites (Petrolina, agosto).
        (2.0, 419.0, PISOS_CHUVA_PELO_CLIMA_MM),
        # Sem normal anual (algum mês sem dado), só a do mês conta.
        (300.0, None, (60.0, 105.0, 150.0)),
    ],
)
def test_limites_pelo_clima(
    normal_do_mes: float, normal_anual: float | None, esperado: tuple[float, float, float]
) -> None:
    assert limites_chuva_pelo_clima(normal_do_mes, normal_anual) == esperado


@pytest.mark.parametrize(("normal_do_mes", "normal_anual"), [(-1.0, 100.0), (10.0, -1.0)])
def test_limites_rejeitam_normal_negativa(normal_do_mes: float, normal_anual: float) -> None:
    with pytest.raises(DadoInvalido, match="negativa"):
        limites_chuva_pelo_clima(normal_do_mes, normal_anual)


def regra(normal_do_mes: float = 231.3, normal_anual: float | None = 1656.0, mes: int = 12):
    return RegraChuvaPeloClima(
        1,
        referencia="SAO PAULO(MIR.de SANTANA) (SP)",
        mes=mes,
        normal_do_mes_mm=normal_do_mes,
        normal_anual_mm=normal_anual,
    )


def test_regra_e_de_chuva_acumulada_em_24_horas() -> None:
    r = regra()
    assert r.grandeza is Grandeza.CHUVA
    assert r.janela == JANELA_CHUVA_PELO_CLIMA == timedelta(hours=24)
    assert (r.limite_moderado_mm, r.limite_alto_mm, r.limite_extremo_mm) == (46.3, 81.0, 115.7)


def test_limites_dizem_de_onde_vieram() -> None:
    limites = regra().limites()
    assert limites.tipo is TipoRegraAlerta.CHUVA_ACUMULADA
    assert limites.janela_horas == 24
    assert (limites.atencao, limites.alerta, limites.emergencia) == (46.3, 81.0, 115.7)
    assert limites.descricao == (
        "Limites genéricos de chuva em 24 h, pelo clima local "
        "(normal de dezembro do INMET em SAO PAULO(MIR.de SANTANA) (SP))"
    )


@pytest.mark.parametrize(
    ("chuva_24h", "severidade"),
    [
        (20.0, Severidade.NORMAL),
        (50.0, Severidade.ATENCAO),
        (90.0, Severidade.ALERTA),
        (120.0, Severidade.EMERGENCIA),
    ],
)
def test_classifica_a_chuva_das_ultimas_24_horas(chuva_24h: float, severidade: Severidade) -> None:
    serie = SerieTemporal(
        1,
        Grandeza.CHUVA,
        [
            # Chuva de 30 h atrás fica fora da janela de 24 h.
            MedicaoChuva(1, AGORA - timedelta(hours=30), 500.0),
            MedicaoChuva(1, AGORA - timedelta(hours=2), chuva_24h / 2),
            MedicaoChuva(1, AGORA, chuva_24h / 2),
        ],
    )
    assert regra().avaliar(serie) is severidade


@pytest.mark.parametrize("mes", [0, 13])
def test_rejeita_mes_invalido(mes: int) -> None:
    with pytest.raises(DadoInvalido, match="mês"):
        regra(mes=mes)
