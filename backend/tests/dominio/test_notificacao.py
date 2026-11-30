"""MudancaDeAlerta, Aviso, Notificacao e LimiteDeAvisos (#209)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.dominio.alerta import Alerta
from app.dominio.enums import CanalNotificacao, Severidade, TipoEstacao, TipoMudancaAlerta
from app.dominio.erros import DadoInvalido
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.local_salvo import Localizacao, LocalSalvo
from app.dominio.municipio import Municipio
from app.dominio.notificacao import Aviso, LimiteDeAvisos, MudancaDeAlerta, Notificacao
from app.dominio.usuario import Usuario

T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)
ALERTA = Severidade.ALERTA


def alerta(severidade: Severidade = ALERTA) -> Alerta:
    return Alerta(1, severidade, "nível alto", emitido_em=T0)


def mudanca(severidade: Severidade = ALERTA, alerta_id=None) -> MudancaDeAlerta:
    return MudancaDeAlerta(
        TipoMudancaAlerta.ABERTO, alerta_id or uuid4(), 1, severidade, "nível alto", T0
    )


def notificacao(severidade: Severidade, alerta_id, enviada_em: datetime) -> Notificacao:
    return Notificacao(uuid4(), uuid4(), alerta_id, CanalNotificacao.EMAIL, severidade, enviada_em)


def test_mudanca_de_alerta_novo() -> None:
    novo = alerta()
    m = MudancaDeAlerta.entre(None, novo, T0)
    assert m is not None
    assert (m.tipo, m.alerta_id, m.severidade, m.severidade_anterior) == (
        TipoMudancaAlerta.ABERTO,
        novo.id,
        ALERTA,
        None,
    )
    assert m.merece_aviso


def test_mudanca_de_alerta_agravado() -> None:
    m = MudancaDeAlerta.entre(Severidade.ATENCAO, alerta(Severidade.EMERGENCIA), T0)
    assert m is not None
    assert m.tipo is TipoMudancaAlerta.AGRAVADO
    assert m.severidade_anterior is Severidade.ATENCAO
    assert m.merece_aviso


def test_mudanca_so_da_explicacao_nao_e_evento() -> None:
    assert MudancaDeAlerta.entre(ALERTA, alerta(), T0) is None


def test_encerramento_e_evento_mas_nao_aviso() -> None:
    encerrado = alerta()
    encerrado.encerrar(T0 + timedelta(hours=1))
    m = MudancaDeAlerta.entre(ALERTA, encerrado, T0 + timedelta(hours=1))
    assert m is not None
    assert m.tipo is TipoMudancaAlerta.ENCERRADO
    assert not m.merece_aviso


def test_mudanca_e_um_retrato_do_alerta() -> None:
    original = alerta(Severidade.ATENCAO)
    m = MudancaDeAlerta.entre(None, original, T0)
    original.escalar(Severidade.EMERGENCIA, "subiu", None, ())
    assert m is not None
    assert m.severidade is Severidade.ATENCAO


def test_mudanca_exige_utc() -> None:
    alerta_id, sem_fuso = uuid4(), datetime(2026, 1, 1, 12)
    with pytest.raises(DadoInvalido):
        MudancaDeAlerta(TipoMudancaAlerta.ABERTO, alerta_id, 1, ALERTA, "x", sem_fuso)


def test_notificacao_exige_utc() -> None:
    ids, sem_fuso = (uuid4(), uuid4(), uuid4()), datetime(2026, 1, 1, 12)
    with pytest.raises(DadoInvalido):
        Notificacao(*ids, CanalNotificacao.EMAIL, ALERTA, sem_fuso)


def test_aviso_precisa_de_locais_do_destinatario() -> None:
    ana = Usuario("Ana", "ana@exemplo.com", criado_em=T0)
    estacao = Estacao(
        1, "Rio", TipoEstacao.FLUVIOMETRICA, Coordenada(-23.5, -46.6), Municipio("São Paulo", "SP")
    )
    de_outra = LocalSalvo(uuid4(), "Casa", Localizacao(Coordenada(-23.5, -46.6)))
    da_ana = LocalSalvo(ana.id, "Casa", Localizacao(Coordenada(-23.5, -46.6)))
    m = mudanca()
    with pytest.raises(DadoInvalido, match="ao menos um local"):
        Aviso(ana, m, estacao, ())
    with pytest.raises(DadoInvalido, match="do destinatário"):
        Aviso(ana, m, estacao, (de_outra,))
    assert Aviso(ana, m, estacao, [da_ana]).locais == (da_ana,)


def test_limite_sem_aviso_anterior_permite() -> None:
    assert LimiteDeAvisos().permite(None, mudanca(), T0)


def test_limite_nunca_repete_o_mesmo_alerta_com_a_mesma_severidade() -> None:
    m = mudanca()
    ultima = notificacao(ALERTA, m.alerta_id, T0 - timedelta(days=3))
    assert not LimiteDeAvisos(timedelta(hours=6)).permite(ultima, m, T0)


def test_limite_permite_severidade_maior_dentro_do_intervalo() -> None:
    m = mudanca(Severidade.EMERGENCIA)
    ultima = notificacao(ALERTA, m.alerta_id, T0 - timedelta(minutes=5))
    assert LimiteDeAvisos(timedelta(hours=6)).permite(ultima, m, T0)


@pytest.mark.parametrize(
    ("ha", "permite"),
    [(timedelta(hours=5, minutes=59), False), (timedelta(hours=6), True)],
)
def test_limite_de_outro_alerta_depende_do_intervalo(ha: timedelta, permite: bool) -> None:
    ultima = notificacao(ALERTA, uuid4(), T0 - ha)
    assert LimiteDeAvisos(timedelta(hours=6)).permite(ultima, mudanca(), T0) is permite


def test_limite_nao_aceita_intervalo_negativo() -> None:
    negativo = timedelta(hours=-1)
    with pytest.raises(DadoInvalido):
        LimiteDeAvisos(negativo)
