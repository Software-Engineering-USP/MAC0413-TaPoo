from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.dominio.alerta import Alerta
from app.dominio.enums import Severidade, TipoEstacao
from app.dominio.erros import DadoInvalido
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.local_salvo import Localizacao, LocalSalvo
from app.dominio.municipio import Municipio
from app.dominio.situacao import SituacaoEstacao, SituacaoLocal

AGORA = datetime(2026, 1, 10, 12, tzinfo=UTC)
CENTRO = Coordenada(-23.55, -46.63)
LOCAL = LocalSalvo(uuid4(), "Casa", Localizacao(CENTRO), raio_km=10)


def situacao(codigo: int, coordenada: Coordenada = CENTRO, severidade=None) -> SituacaoEstacao:
    estacao = Estacao(
        codigo,
        f"Estação {codigo}",
        TipoEstacao.PLUVIOMETRICA,
        coordenada,
        Municipio("São Paulo", "SP"),
    )
    alerta = Alerta(codigo, severidade, "mensagem", emitido_em=AGORA) if severidade else None
    return SituacaoEstacao(estacao, alerta)


def test_sem_estacoes_nao_tem_severidade() -> None:
    assert SituacaoLocal(LOCAL).severidade is None


def test_sem_alertas_no_raio_esta_normal() -> None:
    assert SituacaoLocal(LOCAL, (situacao(1),)).severidade is Severidade.NORMAL


def test_assume_a_pior_e_ordena_por_gravidade() -> None:
    resultado = SituacaoLocal(
        LOCAL,
        (
            situacao(1, severidade=Severidade.ATENCAO),
            situacao(2),
            situacao(3, severidade=Severidade.EMERGENCIA),
        ),
    )
    assert resultado.severidade is Severidade.EMERGENCIA
    assert [s.estacao.codigo for s in resultado.estacoes] == [3, 1, 2]


def test_estacao_fora_do_raio_e_rejeitada() -> None:
    longe = (situacao(1, Coordenada(-22.9, -43.2)),)
    with pytest.raises(DadoInvalido, match="fora do raio"):
        SituacaoLocal(LOCAL, longe)
