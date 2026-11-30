"""Canal provisório de avisos (#209): escreve no log sem dados pessoais."""

import logging
from datetime import UTC, datetime
from uuid import uuid4

from app.dominio.enums import CanalNotificacao, Severidade, TipoEstacao, TipoMudancaAlerta
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.local_salvo import Localizacao, LocalSalvo
from app.dominio.municipio import Municipio
from app.dominio.notificacao import Aviso, MudancaDeAlerta
from app.dominio.usuario import Usuario
from app.infra.notificacao.log import CanalDeLog

T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)


def test_canal_de_log_registra_o_aviso_sem_email(caplog) -> None:
    ana = Usuario("Ana", "ana@exemplo.com", criado_em=T0)
    onde = Coordenada(-23.5, -46.6)
    aviso = Aviso(
        ana,
        MudancaDeAlerta(TipoMudancaAlerta.ABERTO, uuid4(), 7, Severidade.ALERTA, "x", T0),
        Estacao(7, "Rio", TipoEstacao.FLUVIOMETRICA, onde, Municipio("São Paulo", "SP")),
        (LocalSalvo(ana.id, "Casa", Localizacao(onde)),),
    )
    canal = CanalDeLog()

    with caplog.at_level(logging.INFO):
        canal.enviar(aviso)

    assert canal.canal is CanalNotificacao.EMAIL
    assert str(ana.id) in caplog.text
    assert "estação 7" in caplog.text
    assert "ana@exemplo.com" not in caplog.text
