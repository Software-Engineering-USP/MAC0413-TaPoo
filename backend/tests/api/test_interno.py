"""`POST /interno/ciclo`, chamado por um cron externo (#209), e o ciclo com avisos."""

import logging
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.dependencias import criar_repositorios, executar_ciclo, montar_container
from app.api.routers import interno
from app.aplicacao.portas import CanalDeNotificacao
from app.dominio.enums import CanalNotificacao, Severidade
from app.dominio.local_salvo import Localizacao, LocalSalvo
from app.dominio.notificacao import Aviso
from app.dominio.preferencia import PreferenciaDeNotificacao
from app.dominio.usuario import Usuario
from app.infra.fontes.fake import CODIGO_ESTACAO_TIETE, FonteFake
from app.main import create_app

AGORA = datetime(2026, 1, 10, 12, tzinfo=UTC)
TOKEN = "t" * 40


class FonteSemCarga(FonteFake):
    """Sem carga inicial: o primeiro ciclo é o pedido pela rota."""

    carregar_na_inicializacao = False


class CanalFalso(CanalDeNotificacao):
    def __init__(self) -> None:
        self.enviados: list[Aviso] = []

    @property
    def canal(self) -> CanalNotificacao:
        return CanalNotificacao.EMAIL

    def enviar(self, aviso: Aviso) -> None:
        self.enviados.append(aviso)


def _app(token: str | None):
    def fabrica():
        container = montar_container(FonteSemCarga(AGORA), relogio=lambda: AGORA)
        container.sincronizar.executar()
        return container

    return create_app(fabrica, intervalo=lambda: None, token_ciclo=lambda: token)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(_app(TOKEN)) as c:
        yield c


def test_sem_token_configurado_a_rota_nao_existe() -> None:
    with TestClient(_app(None)) as client:
        resposta = client.post("/interno/ciclo", headers={"Authorization": f"Bearer {TOKEN}"})
    assert resposta.status_code == 404


@pytest.mark.parametrize("cabecalho", [{}, {"Authorization": "Bearer errado"}])
def test_token_ausente_ou_errado_responde_401(client: TestClient, cabecalho: dict) -> None:
    resposta = client.post("/interno/ciclo", headers=cabecalho)
    assert resposta.status_code == 401
    assert resposta.headers["WWW-Authenticate"] == "Bearer"
    assert client.get("/alertas").json() == []


def test_token_certo_agenda_o_ciclo(client: TestClient) -> None:
    resposta = client.post("/interno/ciclo", headers={"Authorization": f"Bearer {TOKEN}"})

    assert resposta.status_code == 202
    assert resposta.json() == {"ciclo": "agendado"}
    # O TestClient roda as tarefas de fundo antes de devolver a resposta.
    assert CODIGO_ESTACAO_TIETE in {a["codigo_estacao"] for a in client.get("/alertas").json()}


def test_ciclo_em_andamento_nao_agenda_outro(client: TestClient) -> None:
    container = client.app.state.container
    with container.trava_do_ciclo:
        resposta = client.post("/interno/ciclo", headers={"Authorization": f"Bearer {TOKEN}"})
        assert executar_ciclo(container, esperar=False) is None
    assert resposta.json() == {"ciclo": "em_andamento"}
    assert client.get("/alertas").json() == []


def test_ciclo_que_perde_a_corrida_so_vai_para_o_log(client: TestClient, caplog) -> None:
    container = client.app.state.container
    with caplog.at_level(logging.INFO), container.trava_do_ciclo:
        interno._rodar_ciclo(container)
    assert "outro ciclo está rodando" in caplog.text


def test_falha_no_ciclo_vai_para_o_log(client: TestClient, monkeypatch, caplog) -> None:
    container = client.app.state.container

    def quebrar() -> int:
        raise RuntimeError("banco fora do ar")

    monkeypatch.setattr(container.coletar, "executar_todas", quebrar)
    resposta = client.post("/interno/ciclo", headers={"Authorization": f"Bearer {TOKEN}"})

    assert resposta.status_code == 202
    assert "Falha no ciclo" in caplog.text
    assert not container.trava_do_ciclo.locked()


def test_ciclo_avisa_quem_tem_local_perto_da_estacao_em_alerta() -> None:
    fonte = FonteSemCarga(AGORA)
    repos = criar_repositorios("memoria", regras=fonte.regras_iniciais())
    canal = CanalFalso()
    container = montar_container(fonte, relogio=lambda: AGORA, repositorios=repos, canais=[canal])
    container.sincronizar.executar()
    tiete = container.consulta.estacao(CODIGO_ESTACAO_TIETE)
    ana = Usuario("Ana", "ana@exemplo.com", criado_em=AGORA - timedelta(days=1))
    repos.usuarios.salvar(ana)
    repos.preferencias.salvar(
        PreferenciaDeNotificacao(ana.id, ativa=True, severidade_minima=Severidade.ATENCAO)
    )
    repos.locais.salvar(LocalSalvo(ana.id, "Casa", Localizacao(tiete.coordenada), raio_km=5))

    executar_ciclo(container)
    executar_ciclo(container)  # o mesmo alerta não é avisado de novo

    assert [a.estacao.codigo for a in canal.enviados] == [CODIGO_ESTACAO_TIETE]
    assert len(repos.notificacoes.do_usuario(ana.id)) == 1
