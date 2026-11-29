from datetime import UTC, datetime, timedelta

import pytest

from app.dominio.alerta import (
    Alerta,
    AvaliacaoDeSituacao,
    AvaliadorAlertas,
    ContextoAvaliacao,
    FatorAvaliacao,
    RegraChuvaAcumulada,
    RegraChuvaPrevisao,
    RegraCotaReferencia,
)
from app.dominio.enums import Grandeza, Severidade, StatusAlerta
from app.dominio.erros import DadoInvalido
from app.dominio.geografia import Coordenada
from app.dominio.medicao import MedicaoChuva, MedicaoNivel, PrevisaoChuva, SerieTemporal

T0 = datetime(2026, 1, 1, tzinfo=UTC)
COD = 100


def serie_nivel(*valores: float) -> SerieTemporal:
    return SerieTemporal(
        COD,
        Grandeza.NIVEL,
        [MedicaoNivel(COD, T0 + timedelta(hours=i), v) for i, v in enumerate(valores)],
    )


def serie_chuva(mm_por_hora: float, horas: int) -> SerieTemporal:
    """Uma leitura por hora, terminando em T0 (a avaliação usa `agora=T0`)."""
    return SerieTemporal(
        COD,
        Grandeza.CHUVA,
        [MedicaoChuva(COD, T0 - timedelta(hours=h), mm_por_hora) for h in range(horas)],
    )


COTA = RegraCotaReferencia(COD, cota_atencao_cm=300, cota_alerta_cm=400, cota_inundacao_cm=500)
CHUVA = RegraChuvaAcumulada(COD, timedelta(hours=24), 30, 50, 80)


@pytest.mark.parametrize(
    "nivel, esperado",
    [
        (299, Severidade.NORMAL),
        (300, Severidade.ATENCAO),
        (450, Severidade.ALERTA),
        (500, Severidade.EMERGENCIA),
    ],
)
def test_regra_cota_usa_ultima_leitura(nivel: float, esperado: Severidade) -> None:
    assert COTA.avaliar(serie_nivel(600, nivel)) is esperado


@pytest.mark.parametrize(
    "mm_h, esperado",
    [
        (1, Severidade.NORMAL),
        (1.5, Severidade.ATENCAO),
        (3, Severidade.ALERTA),
        (4, Severidade.EMERGENCIA),
    ],
)
def test_regra_chuva_acumulada(mm_h: float, esperado: Severidade) -> None:
    assert CHUVA.avaliar(serie_chuva(mm_h, 24)) is esperado


def test_regra_rejeita_limites_fora_de_ordem() -> None:
    with pytest.raises(DadoInvalido):
        RegraCotaReferencia(COD, 500, 400, 300)


def test_regra_rejeita_serie_de_outra_grandeza() -> None:
    serie = serie_chuva(1, 1)
    with pytest.raises(DadoInvalido):
        COTA.avaliar(serie)


def test_descrever_cota_referencia_com_severidade_normal() -> None:
    descricao = COTA.descrever(Severidade.NORMAL, serie_nivel(250))

    assert descricao == "Rio abaixo da cota de atenção (250 cm, limite 300 cm)"


def test_descricao_de_chuva_informa_limite_da_severidade() -> None:
    descricao = CHUVA.descrever(Severidade.ALERTA, serie_chuva(3, 24))

    assert descricao == "Chuva acumulada de 72.0 mm em 24 h (limite de alerta: 50.0 mm)"


def test_alerta_nao_pode_ser_normal() -> None:
    with pytest.raises(DadoInvalido):
        Alerta(COD, Severidade.NORMAL, "x", T0)


def test_alerta_escalar_e_encerrar() -> None:
    alerta = Alerta(COD, Severidade.ATENCAO, "x", T0)
    with pytest.raises(ValueError):
        alerta.escalar(Severidade.ATENCAO, "y", None, ())
    alerta.escalar(Severidade.ALERTA, "y", None, ())
    assert alerta.severidade is Severidade.ALERTA
    alerta.encerrar(T0 + timedelta(hours=1))
    assert alerta.status is StatusAlerta.ENCERRADO
    with pytest.raises(ValueError):
        alerta.escalar(Severidade.EMERGENCIA, "z", None, ())
    depois = T0 + timedelta(hours=2)
    with pytest.raises(DadoInvalido):
        alerta.encerrar(depois)


def test_escalar_substitui_mensagem_e_fatores() -> None:
    fator_inicial = FatorAvaliacao("nível elevado", Severidade.ATENCAO, COD, None)
    fator_novo = FatorAvaliacao("chuva intensa", Severidade.ALERTA, COD, None)
    alerta = Alerta(COD, Severidade.ATENCAO, "nível elevado", T0, fatores=(fator_inicial,))

    alerta.escalar(Severidade.ALERTA, "chuva intensa", None, (fator_novo,))

    assert alerta.mensagem == "chuva intensa"
    assert alerta.fatores == (fator_novo,)


def test_avaliador_cria_alerta_com_pior_severidade() -> None:
    avaliador = AvaliadorAlertas([COTA, CHUVA])
    series = {Grandeza.NIVEL: serie_nivel(320), Grandeza.CHUVA: serie_chuva(3, 24)}
    alerta = avaliador.avaliar(series, None, T0)
    assert alerta is not None
    assert alerta.severidade is Severidade.ALERTA
    assert "Chuva acumulada" in alerta.mensagem
    assert alerta.medicao_gatilho.grandeza() is Grandeza.CHUVA


def test_avaliacao_agrega_fatores_e_compoe_mensagem() -> None:
    avaliador = AvaliadorAlertas([COTA, CHUVA])
    series = {Grandeza.NIVEL: serie_nivel(450), Grandeza.CHUVA: serie_chuva(3, 24)}

    resultado = avaliador.avaliar_regras(series, agora=T0)

    assert resultado.severidade is Severidade.ALERTA
    assert len(resultado.fatores) == 2
    assert "Rio acima da cota de alerta" in resultado.mensagem
    assert "Chuva acumulada de 72.0 mm em 24 h" in resultado.mensagem
    assert resultado.mensagem.count(";") == 1


def test_avaliacao_vazia_e_normal_sem_fatores() -> None:
    resultado = AvaliacaoDeSituacao()

    assert resultado.severidade is Severidade.NORMAL
    assert resultado.fatores == ()
    assert resultado.mensagem == ""
    assert resultado.fator_mais_grave is None


def test_avaliacao_seleciona_fator_mais_grave() -> None:
    fator_atencao = FatorAvaliacao("nível elevado", Severidade.ATENCAO, COD, None)
    fator_emergencia = FatorAvaliacao("chuva extrema", Severidade.EMERGENCIA, COD, None)

    resultado = AvaliacaoDeSituacao((fator_atencao, fator_emergencia))

    assert resultado.severidade is Severidade.EMERGENCIA
    assert resultado.fator_mais_grave is fator_emergencia
    assert resultado.fatores == (fator_emergencia, fator_atencao)


def test_avaliacao_preserva_ordem_dos_fatores_em_empate() -> None:
    primeiro = FatorAvaliacao("primeiro", Severidade.ALERTA, COD, None)
    segundo = FatorAvaliacao("segundo", Severidade.ALERTA, COD, None)

    resultado = AvaliacaoDeSituacao((primeiro, segundo))

    assert resultado.fator_mais_grave is primeiro
    assert resultado.fatores == (primeiro, segundo)


def test_alerta_inclui_mensagem_de_todos_os_fatores_acionados() -> None:
    avaliador = AvaliadorAlertas([COTA, CHUVA])
    series = {Grandeza.NIVEL: serie_nivel(450), Grandeza.CHUVA: serie_chuva(3, 24)}

    alerta = avaliador.avaliar(series, None, T0)

    assert alerta is not None
    assert alerta.severidade is Severidade.ALERTA
    assert "Rio acima da cota de alerta" in alerta.mensagem
    assert "Chuva acumulada de 72.0 mm em 24 h" in alerta.mensagem
    assert alerta.medicao_gatilho is series[Grandeza.NIVEL].ultimo()
    assert len(alerta.fatores) == 2
    assert {fator.severidade for fator in alerta.fatores} == {Severidade.ALERTA}


def test_avaliador_sem_alerta_quando_normal() -> None:
    assert AvaliadorAlertas([COTA]).avaliar({Grandeza.NIVEL: serie_nivel(100)}, None, T0) is None


def test_avaliador_escala_mas_nao_rebaixa() -> None:
    avaliador = AvaliadorAlertas([COTA])
    ativo = Alerta(COD, Severidade.ALERTA, "x", T0)
    resultado = avaliador.avaliar({Grandeza.NIVEL: serie_nivel(350)}, ativo, T0)
    assert resultado is ativo
    assert ativo.severidade is Severidade.ALERTA
    assert "Rio acima da cota de atenção" in ativo.mensagem
    resultado = avaliador.avaliar({Grandeza.NIVEL: serie_nivel(550)}, ativo, T0)
    assert resultado is ativo
    assert ativo.severidade is Severidade.EMERGENCIA


def test_avaliador_atualiza_fatores_sem_escalar_severidade() -> None:
    avaliador = AvaliadorAlertas([COTA, CHUVA])
    serie_nivel_alerta = serie_nivel(450)
    ativo = avaliador.avaliar({Grandeza.NIVEL: serie_nivel_alerta}, None, T0)
    assert ativo is not None

    series_com_chuva = {
        Grandeza.NIVEL: serie_nivel_alerta,
        Grandeza.CHUVA: serie_chuva(1.5, 24),
    }
    resultado = avaliador.avaliar(series_com_chuva, ativo, T0)

    assert resultado is ativo
    assert ativo.severidade is Severidade.ALERTA
    assert len(ativo.fatores) == 2
    assert "Chuva acumulada de 36.0 mm" in ativo.mensagem


def test_avaliador_atualiza_descricao_quando_o_valor_muda() -> None:
    avaliador = AvaliadorAlertas([COTA])
    ativo = avaliador.avaliar({Grandeza.NIVEL: serie_nivel(450)}, None, T0)
    assert ativo is not None
    assert "450 cm" in ativo.mensagem

    resultado = avaliador.avaliar(
        {Grandeza.NIVEL: serie_nivel(460)},
        ativo,
        T0 + timedelta(hours=1),
    )

    assert resultado is ativo
    assert ativo.severidade is Severidade.ALERTA
    assert "460 cm" in ativo.mensagem


def test_avaliador_remove_fator_normalizado_sem_rebaixar_alerta() -> None:
    avaliador = AvaliadorAlertas([COTA, CHUVA])
    series_nivel_e_chuva = {
        Grandeza.NIVEL: serie_nivel(450),
        Grandeza.CHUVA: serie_chuva(3, 24),
    }
    ativo = avaliador.avaliar(series_nivel_e_chuva, None, T0)
    assert ativo is not None
    assert len(ativo.fatores) == 2

    resultado = avaliador.avaliar(
        {Grandeza.NIVEL: serie_nivel(250), Grandeza.CHUVA: serie_chuva(3, 24)},
        ativo,
        T0 + timedelta(hours=1),
    )

    assert resultado is ativo
    assert ativo.severidade is Severidade.ALERTA
    assert len(ativo.fatores) == 1
    assert "Rio acima da cota" not in ativo.mensagem
    assert "Chuva acumulada" in ativo.mensagem


def test_avaliador_encerra_quando_normaliza() -> None:
    ativo = Alerta(COD, Severidade.ALERTA, "x", T0)
    fim = T0 + timedelta(hours=3)
    resultado = AvaliadorAlertas([COTA]).avaliar({Grandeza.NIVEL: serie_nivel(100)}, ativo, fim)
    assert resultado is ativo
    assert ativo.status is StatusAlerta.ENCERRADO
    assert ativo.encerrado_em == fim


def test_avaliador_ignora_regras_inativas() -> None:
    inativa = RegraCotaReferencia(COD, 1, 2, 3, ativa=False)
    assert AvaliadorAlertas([inativa]).avaliar({Grandeza.NIVEL: serie_nivel(10)}, None, T0) is None


def test_regra_chuva_previsao_usa_proximas_24_h_sem_serie_observada() -> None:
    regra = RegraChuvaPrevisao(COD, Coordenada(-23, -46), timedelta(hours=24), 30, 60, 90)
    previsoes = [PrevisaoChuva(T0 - timedelta(hours=1), 1000)] + [
        PrevisaoChuva(T0 + timedelta(hours=i), 50 if i < 24 else 0) for i in range(168)
    ]

    alerta = AvaliadorAlertas([regra]).avaliar({}, None, T0, previsoes)
    contexto = ContextoAvaliacao({}, T0, tuple(previsoes))

    assert alerta is not None
    assert alerta.severidade is Severidade.EMERGENCIA
    assert alerta.medicao_gatilho is None
    assert regra.descrever(alerta.severidade, contexto) == "Chuva prevista de 1200.0 mm em 24 h"


# Cota sem nível de inundação publicado

COTA_SEM_INUNDACAO = RegraCotaReferencia(COD, cota_atencao_cm=1250, cota_alerta_cm=1350)


@pytest.mark.parametrize(
    "nivel, esperado",
    [
        (1249, Severidade.NORMAL),
        (1250, Severidade.ATENCAO),
        (1350, Severidade.ALERTA),
        (9999, Severidade.ALERTA),
    ],
)
def test_cota_sem_inundacao_chega_no_maximo_a_alerta(nivel: float, esperado: Severidade) -> None:
    assert COTA_SEM_INUNDACAO.avaliar(serie_nivel(nivel)) is esperado


def test_cota_sem_inundacao_descreve_e_expoe_limite_nulo() -> None:
    serie = serie_nivel(1400)

    assert COTA_SEM_INUNDACAO.descrever(Severidade.ALERTA, serie) == (
        "Rio acima da cota de alerta (1400 cm, limite 1350 cm)"
    )
    limites = COTA_SEM_INUNDACAO.limites()
    assert (limites.atencao, limites.alerta, limites.emergencia) == (1250, 1350, None)


def test_cota_sem_inundacao_ainda_exige_ordem_crescente() -> None:
    with pytest.raises(DadoInvalido):
        RegraCotaReferencia(COD, cota_atencao_cm=1350, cota_alerta_cm=1250)


# Leituras antigas e falta de dados (#188, #189)

AGORA = T0 + timedelta(days=3)


def _serie_chuva_ate(fim: datetime, mm_por_hora: float, horas: int) -> SerieTemporal:
    return SerieTemporal(
        COD,
        Grandeza.CHUVA,
        [MedicaoChuva(COD, fim - timedelta(hours=h), mm_por_hora) for h in range(horas)][::-1],
    )


def _serie_nivel_em(instante: datetime, valor: float) -> SerieTemporal:
    return SerieTemporal(COD, Grandeza.NIVEL, [MedicaoNivel(COD, instante, valor)])


def test_chuva_que_parou_de_ser_transmitida_ha_dias_nao_gera_alerta() -> None:
    # 96 mm em 24 h, mas a última leitura tem 60 h: não descreve a situação de agora.
    serie = _serie_chuva_ate(AGORA - timedelta(hours=60), 4.0, 24)

    assert AvaliadorAlertas([CHUVA]).avaliar({Grandeza.CHUVA: serie}, None, AGORA) is None
    contexto = ContextoAvaliacao({Grandeza.CHUVA: serie}, AGORA)
    assert not CHUVA.possui_dados(contexto)


def test_chuva_acumulada_conta_a_janela_que_termina_agora() -> None:
    # 24 leituras de 4 mm terminando há 3 h: só 21 delas caem nas últimas 24 h.
    serie = _serie_chuva_ate(AGORA - timedelta(hours=3), 4.0, 24)
    contexto = ContextoAvaliacao({Grandeza.CHUVA: serie}, AGORA)

    assert CHUVA.avaliar(contexto) is Severidade.EMERGENCIA
    assert "84.0 mm" in CHUVA.descrever(Severidade.EMERGENCIA, contexto)


def test_cota_com_leitura_antiga_fica_sem_dados() -> None:
    antiga = _serie_nivel_em(AGORA - COTA.validade_leitura - timedelta(minutes=1), 520)
    recente = _serie_nivel_em(AGORA - timedelta(hours=1), 520)

    assert not COTA.possui_dados(ContextoAvaliacao({Grandeza.NIVEL: antiga}, AGORA))
    assert COTA.avaliar(ContextoAvaliacao({Grandeza.NIVEL: recente}, AGORA)) is (
        Severidade.EMERGENCIA
    )


def test_leitura_posterior_ao_relogio_do_servidor_continua_valendo() -> None:
    serie = _serie_nivel_em(AGORA + timedelta(hours=2), 450)

    assert COTA.avaliar(ContextoAvaliacao({Grandeza.NIVEL: serie}, AGORA)) is Severidade.ALERTA


def test_leitura_no_limite_da_tolerancia_de_relogio_continua_valendo() -> None:
    serie = _serie_nivel_em(AGORA + COTA.tolerancia_relogio, 450)

    assert COTA.avaliar(ContextoAvaliacao({Grandeza.NIVEL: serie}, AGORA)) is Severidade.ALERTA


def test_leitura_alem_da_tolerancia_de_relogio_e_ignorada() -> None:
    adiantada = MedicaoNivel(COD, AGORA + COTA.tolerancia_relogio + timedelta(minutes=1), 520)
    so_adiantada = SerieTemporal(COD, Grandeza.NIVEL, [adiantada])
    com_atual = SerieTemporal(
        COD, Grandeza.NIVEL, [MedicaoNivel(COD, AGORA - timedelta(hours=1), 100), adiantada]
    )

    assert not COTA.possui_dados(ContextoAvaliacao({Grandeza.NIVEL: so_adiantada}, AGORA))
    contexto = ContextoAvaliacao({Grandeza.NIVEL: com_atual}, AGORA)
    assert COTA.avaliar(contexto) is Severidade.NORMAL
    assert COTA.medicao_gatilho(contexto).valor == 100


def test_chuva_adiantada_alem_da_tolerancia_nao_entra_no_acumulado() -> None:
    serie = _serie_chuva_ate(AGORA, 1.0, 24)
    serie.adicionar(MedicaoChuva(COD, AGORA + timedelta(hours=10), 100.0))

    assert CHUVA.avaliar(ContextoAvaliacao({Grandeza.CHUVA: serie}, AGORA)) is Severidade.NORMAL


def test_estacao_que_para_de_transmitir_mantem_o_alerta_ativo() -> None:
    ativo = Alerta(COD, Severidade.EMERGENCIA, "Rio acima da cota", emitido_em=AGORA)
    sem_leitura = {Grandeza.NIVEL: SerieTemporal(COD, Grandeza.NIVEL, [])}
    leitura_antiga = {Grandeza.NIVEL: _serie_nivel_em(AGORA - timedelta(hours=12), 520)}

    for series in (sem_leitura, leitura_antiga):
        assert AvaliadorAlertas([COTA]).avaliar(series, ativo, AGORA + timedelta(hours=1)) is None
        assert ativo.ativo


def test_alerta_so_encerra_quando_todas_as_regras_observadas_tem_dados() -> None:
    ativo = Alerta(COD, Severidade.ALERTA, "Rio acima da cota", emitido_em=AGORA)
    nivel_normal = _serie_nivel_em(AGORA, 100)
    sem_chuva = SerieTemporal(COD, Grandeza.CHUVA, [])
    avaliador = AvaliadorAlertas([COTA, CHUVA])

    resultado = avaliador.avaliar_regras(
        {Grandeza.NIVEL: nivel_normal, Grandeza.CHUVA: sem_chuva}, agora=AGORA
    )
    assert resultado.severidade is Severidade.NORMAL
    assert resultado.regras_sem_dados == 1
    assert (
        avaliador.avaliar({Grandeza.NIVEL: nivel_normal, Grandeza.CHUVA: sem_chuva}, ativo, AGORA)
        is None
    )

    chuva_fraca = _serie_chuva_ate(AGORA, 0.1, 24)
    encerrado = avaliador.avaliar(
        {Grandeza.NIVEL: nivel_normal, Grandeza.CHUVA: chuva_fraca}, ativo, AGORA
    )
    assert encerrado is ativo
    assert ativo.status is StatusAlerta.ENCERRADO


def test_falta_de_previsao_nao_impede_o_encerramento() -> None:
    previsao = RegraChuvaPrevisao(COD, Coordenada(-23.5, -46.6), timedelta(hours=24), 30, 50, 80)
    ativo = Alerta(COD, Severidade.ATENCAO, "Rio acima da cota", emitido_em=AGORA)

    encerrado = AvaliadorAlertas([COTA, previsao]).avaliar(
        {Grandeza.NIVEL: _serie_nivel_em(AGORA, 100)}, ativo, AGORA, previsoes_chuva=None
    )

    assert encerrado is ativo
    assert ativo.status is StatusAlerta.ENCERRADO
