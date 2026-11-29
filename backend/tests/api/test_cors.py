from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.dependencias import montar_container
from app.infra.fontes.fake import FonteFake
from app.main import ORIGENS_CORS_PADRAO, create_app, origens_cors
from tests.api.conftest import AGORA

FRONT = "https://tapoo.example.org"


@pytest.fixture
def cliente_cors() -> Iterator[TestClient]:
    app = create_app(
        lambda: montar_container(FonteFake(AGORA), relogio=lambda: AGORA), origens=[FRONT]
    )
    with TestClient(app) as c:
        yield c


def test_origem_permitida_recebe_cabecalho(cliente_cors: TestClient) -> None:
    resposta = cliente_cors.get("/health", headers={"Origin": FRONT})
    assert resposta.headers["access-control-allow-origin"] == FRONT


def test_origem_desconhecida_nao_recebe_cabecalho(cliente_cors: TestClient) -> None:
    resposta = cliente_cors.get("/health", headers={"Origin": "https://outro.example.org"})
    assert resposta.status_code == 200  # CORS é aplicado pelo navegador, não pela API
    assert "access-control-allow-origin" not in resposta.headers


def test_preflight_libera_os_metodos_da_api(cliente_cors: TestClient) -> None:
    def preflight(metodo: str) -> int:
        cabecalhos = {"Origin": FRONT, "Access-Control-Request-Method": metodo}
        return cliente_cors.options("/auth/login", headers=cabecalhos).status_code

    for metodo in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        assert preflight(metodo) == 200
    assert preflight("TRACE") == 400


def test_preflight_libera_o_cabecalho_de_autorizacao(cliente_cors: TestClient) -> None:
    cabecalhos = {
        "Origin": FRONT,
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization, content-type",
    }
    resposta = cliente_cors.options("/auth/me", headers=cabecalhos)
    assert resposta.status_code == 200
    permitidos = resposta.headers["access-control-allow-headers"].lower()
    assert "authorization" in permitidos
    assert "content-type" in permitidos
    # Sem cookies: a sessão vai no cabeçalho, então a API não libera credenciais.
    assert "access-control-allow-credentials" not in resposta.headers


def test_origens_padrao_sem_variavel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CORS_ORIGENS", raising=False)
    assert origens_cors() == list(ORIGENS_CORS_PADRAO)


def test_origens_lidas_da_variavel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGENS", " https://a.example.org/ , ,https://b.example.org")
    assert origens_cors() == ["https://a.example.org", "https://b.example.org"]


def test_variavel_vazia_bloqueia_todas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGENS", "")
    assert origens_cors() == []
