from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.dependencias import Repositorios, criar_repositorios, executar_ciclo, montar_container
from app.aplicacao.erros import SessaoInvalida
from app.infra.fontes.fake import FonteFake
from app.infra.seguranca.argon2 import HasherArgon2
from app.main import create_app
from tests.api.conftest import AGORA

CONTA = {"nome": "Ana Souza", "email": "ana@exemplo.com", "senha": "senha-secreta"}
LOGIN = {"email": "ana@exemplo.com", "senha": "senha-secreta"}


@pytest.fixture
def repos() -> Repositorios:
    return criar_repositorios("memoria")


@pytest.fixture
def cliente(repos: Repositorios) -> Iterator[TestClient]:
    app = create_app(
        lambda: montar_container(
            FonteFake(AGORA),
            relogio=lambda: AGORA,
            repositorios=repos,
            hasher=HasherArgon2.rapido_para_testes(),
            duracao_da_sessao=timedelta(days=30),
        ),
        intervalo=lambda: None,
    )
    with TestClient(app) as c:
        yield c


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def cadastrar(cliente: TestClient, **extra) -> dict:
    resposta = cliente.post("/auth/cadastro", json={**CONTA, **extra})
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def test_cadastro_devolve_sessao_e_usuario(cliente: TestClient) -> None:
    corpo = cadastrar(cliente, email=" Ana@Exemplo.com ")
    assert corpo["tipo"] == "Bearer"
    assert corpo["token"]
    assert corpo["expira_em"] == "2026-02-09T12:00:00Z"
    assert corpo["usuario"]["email"] == "ana@exemplo.com"
    assert corpo["usuario"]["status"] == "ATIVO"
    assert "senha" not in str(corpo).lower()


def test_cadastro_repetido_da_409(cliente: TestClient) -> None:
    cadastrar(cliente)
    resposta = cliente.post("/auth/cadastro", json={**CONTA, "email": "ANA@exemplo.com"})
    assert resposta.status_code == 409
    assert "ana@exemplo.com" in resposta.json()["detail"]


@pytest.mark.parametrize(
    "mudanca",
    [{"senha": "curta"}, {"email": "sem-arroba"}, {"nome": "  "}, {"senha": "x" * 129}],
)
def test_cadastro_invalido_da_422(cliente: TestClient, mudanca: dict) -> None:
    resposta = cliente.post("/auth/cadastro", json={**CONTA, **mudanca})
    assert resposta.status_code == 422
    assert resposta.json()["detail"]


def test_login_e_me(cliente: TestClient) -> None:
    cadastrar(cliente)
    login = cliente.post("/auth/login", json=LOGIN)
    assert login.status_code == 200
    me = cliente.get("/auth/me", headers=bearer(login.json()["token"]))
    assert me.status_code == 200
    assert me.json()["email"] == "ana@exemplo.com"


@pytest.mark.parametrize(
    "credenciais",
    [{**LOGIN, "senha": "outra-senha"}, {**LOGIN, "email": "ninguem@exemplo.com"}],
)
def test_login_errado_da_401_com_a_mesma_mensagem(cliente: TestClient, credenciais) -> None:
    cadastrar(cliente)
    resposta = cliente.post("/auth/login", json=credenciais)
    assert resposta.status_code == 401
    assert resposta.json() == {"detail": "email ou senha incorretos"}
    assert resposta.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "cabecalhos",
    [{}, {"Authorization": "Bearer token-falso"}, {"Authorization": "Basic YTpi"}],
)
def test_me_sem_sessao_valida_da_401(cliente: TestClient, cabecalhos: dict) -> None:
    resposta = cliente.get("/auth/me", headers=cabecalhos)
    assert resposta.status_code == 401
    assert resposta.headers["www-authenticate"] == "Bearer"
    assert resposta.json()["detail"]


def test_logout_invalida_o_token_na_hora(cliente: TestClient) -> None:
    token = cadastrar(cliente)["token"]
    resposta = cliente.post("/auth/logout", headers=bearer(token))
    assert resposta.status_code == 204
    assert resposta.content == b""
    assert cliente.get("/auth/me", headers=bearer(token)).status_code == 401


def test_logout_sem_token_da_401(cliente: TestClient) -> None:
    assert cliente.post("/auth/logout").status_code == 401


def test_conta_suspensa_da_403(cliente: TestClient, repos: Repositorios) -> None:
    corpo = cadastrar(cliente)
    usuario = repos.usuarios.por_email("ana@exemplo.com")
    usuario.suspender()
    repos.usuarios.salvar(usuario)

    assert cliente.get("/auth/me", headers=bearer(corpo["token"])).status_code == 403
    resposta = cliente.post("/auth/login", json=LOGIN)
    assert resposta.status_code == 403
    assert resposta.json() == {"detail": "esta conta está suspensa"}


def test_rotas_publicas_continuam_sem_token(cliente: TestClient) -> None:
    assert cliente.get("/estacoes").status_code == 200
    assert cliente.get("/alertas").status_code == 200


def test_ciclo_de_coleta_apaga_sessoes_vencidas() -> None:
    agora = [AGORA]
    container = montar_container(
        FonteFake(AGORA),
        relogio=lambda: agora[0],
        hasher=HasherArgon2.rapido_para_testes(),
        duracao_da_sessao=timedelta(days=1),
    )
    aberta = container.autenticacao.cadastrar("Ana", "ana@exemplo.com", "senha-secreta")
    agora[0] = AGORA + timedelta(days=2)
    executar_ciclo(container)
    assert container.autenticacao.limpar_sessoes_expiradas() == 0
    with pytest.raises(SessaoInvalida):
        container.autenticacao.usuario_da_sessao(aberta.token)
