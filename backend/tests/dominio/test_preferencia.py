from uuid import uuid4

import pytest

from app.dominio.enums import CanalNotificacao, Severidade
from app.dominio.erros import DadoInvalido
from app.dominio.preferencia import SEVERIDADE_MINIMA_PADRAO, PreferenciaDeNotificacao


def test_preferencia_nova_comeca_desligada_por_email() -> None:
    preferencia = PreferenciaDeNotificacao(uuid4())
    assert preferencia.canal is CanalNotificacao.EMAIL
    assert preferencia.ativa is False
    assert preferencia.severidade_minima is SEVERIDADE_MINIMA_PADRAO


def test_severidade_minima_normal_e_recusada() -> None:
    dono = uuid4()
    with pytest.raises(DadoInvalido, match="acima de NORMAL"):
        PreferenciaDeNotificacao(dono, severidade_minima=Severidade.NORMAL)


def test_configurar_valida_antes_de_mudar() -> None:
    preferencia = PreferenciaDeNotificacao(uuid4())
    with pytest.raises(DadoInvalido):
        preferencia.configurar(ativa=True, severidade_minima=Severidade.NORMAL)
    assert preferencia.ativa is False


@pytest.mark.parametrize(
    ("severidade", "esperado"),
    [
        (Severidade.NORMAL, False),
        (Severidade.ATENCAO, False),
        (Severidade.ALERTA, True),
        (Severidade.EMERGENCIA, True),
    ],
)
def test_avisa_a_partir_da_severidade_minima(severidade: Severidade, esperado: bool) -> None:
    preferencia = PreferenciaDeNotificacao(uuid4())
    preferencia.configurar(ativa=True, severidade_minima=Severidade.ALERTA)
    assert preferencia.avisa(severidade) is esperado


def test_desligada_nao_avisa() -> None:
    preferencia = PreferenciaDeNotificacao(uuid4(), severidade_minima=Severidade.ATENCAO)
    assert preferencia.avisa(Severidade.EMERGENCIA) is False
