from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.dependencias import montar_container
from app.aplicacao.filtros import FiltroEstacoes
from app.dominio.erros import FonteIndisponivel
from app.infra.fontes.fake import FonteFake
from app.main import create_app
from tests.api.conftest import AGORA
from tests.seguranca import hasher_rapido

CASA = {"rotulo": "Casa", "latitude": -23.55, "longitude": -46.63, "raio_km": 10}
LONGE = {"rotulo": "Sítio", "latitude": -10.0, "longitude": -55.0, "raio_km": 5}


@pytest.fixture
def cliente() -> Iterator[TestClient]:
    app = create_app(
        lambda: montar_container(
            FonteFake(AGORA),
            relogio=lambda: AGORA,
            hasher=hasher_rapido(),
            duracao_da_sessao=timedelta(days=30),
            limite_de_locais_por_usuario=3,
        ),
        intervalo=lambda: None,
    )
    with TestClient(app) as c:
        yield c


def entrar(cliente: TestClient, email: str = "ana@exemplo.com") -> dict[str, str]:
    conta = {"nome": "Ana", "email": email, "senha": "senha-secreta"}
    resposta = cliente.post("/auth/cadastro", json=conta)
    assert resposta.status_code == 201, resposta.text
    return {"Authorization": f"Bearer {resposta.json()['token']}"}


def criar(cliente: TestClient, token: dict, dados: dict = CASA) -> dict:
    resposta = cliente.post("/me/locais", json=dados, headers=token)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


@pytest.mark.parametrize(
    ("metodo", "caminho"),
    [
        ("GET", "/me/locais"),
        ("POST", "/me/locais"),
        ("GET", "/me/locais/00000000-0000-0000-0000-000000000001"),
        ("PATCH", "/me/locais/00000000-0000-0000-0000-000000000001"),
        ("DELETE", "/me/locais/00000000-0000-0000-0000-000000000001"),
        ("GET", "/me/notificacoes"),
        ("PUT", "/me/notificacoes/EMAIL"),
    ],
)
def test_rotas_exigem_sessao(cliente: TestClient, metodo: str, caminho: str) -> None:
    resposta = cliente.request(metodo, caminho, json={})
    assert resposta.status_code == 401
    assert resposta.headers["www-authenticate"] == "Bearer"


def test_criar_devolve_local_com_situacao(cliente: TestClient) -> None:
    token = entrar(cliente)
    local = criar(cliente, token, {**CASA, "nome_local": "Sé"})
    assert local["rotulo"] == "Casa"
    assert local["nome_local"] == "Sé"
    assert local["criado_em"] == "2026-01-10T12:00:00Z"
    assert local["situacao"]["severidade"] == "ALERTA"
    assert local["situacao"]["quantidade_estacoes"] == 2
    assert [e["codigo"] for e in local["situacao"]["estacoes"]] == [90000001, 90000006]
    assert local["situacao"]["estacoes"][0]["distancia_km"] == pytest.approx(3.34, abs=0.01)


def test_raio_padrao_e_local_sem_estacoes(cliente: TestClient) -> None:
    token = entrar(cliente)
    sem_raio = {k: v for k, v in LONGE.items() if k != "raio_km"}
    local = criar(cliente, token, sem_raio)
    assert local["raio_km"] == pytest.approx(10)
    assert local["situacao"] == {
        "severidade": None,
        "severidade_rotulo": None,
        "quantidade_estacoes": 0,
        "estacoes": [],
    }


def test_salvar_local_nao_falha_se_inventario_estiver_indisponivel() -> None:
    class FonteIndisponivelSemInventario(FonteFake):
        carregar_na_inicializacao = False

        def listar_estacoes(self, filtro: FiltroEstacoes):
            raise FonteIndisponivel("ANA indisponível")

    app = create_app(
        lambda: montar_container(
            FonteIndisponivelSemInventario(AGORA),
            relogio=lambda: AGORA,
            hasher=hasher_rapido(),
        ),
        intervalo=lambda: None,
    )
    with TestClient(app) as client:
        token = entrar(client)

        resposta = client.post("/me/locais", json=CASA, headers=token)

        assert resposta.status_code == 201
        assert resposta.json()["situacao"]["quantidade_estacoes"] == 0
        locais = client.get("/me/locais", headers=token)
        assert locais.status_code == 200
        assert [local["rotulo"] for local in locais.json()] == ["Casa"]


def test_listar_obter_atualizar_e_remover(cliente: TestClient) -> None:
    token = entrar(cliente)
    casa = criar(cliente, token)
    sitio = criar(cliente, token, LONGE)

    lista = cliente.get("/me/locais", headers=token).json()
    assert [x["id"] for x in lista] == [casa["id"], sitio["id"]]
    assert cliente.get(f"/me/locais/{casa['id']}", headers=token).json() == casa

    resposta = cliente.patch(
        f"/me/locais/{casa['id']}", json={"rotulo": "Lar", "raio_km": 2}, headers=token
    )
    assert resposta.status_code == 200
    atualizado = resposta.json()
    assert atualizado["rotulo"] == "Lar"
    assert atualizado["latitude"] == pytest.approx(CASA["latitude"])
    assert atualizado["situacao"]["quantidade_estacoes"] == 0  # a estação está a ~3,3 km

    removido = cliente.delete(f"/me/locais/{casa['id']}", headers=token)
    assert removido.status_code == 204
    assert cliente.get(f"/me/locais/{casa['id']}", headers=token).status_code == 404
    assert [x["id"] for x in cliente.get("/me/locais", headers=token).json()] == [sitio["id"]]


def test_patch_com_nome_local_nulo_apaga_o_nome(cliente: TestClient) -> None:
    token = entrar(cliente)
    casa = criar(cliente, token, {**CASA, "nome_local": "Sé"})
    sem_nome = cliente.patch(f"/me/locais/{casa['id']}", json={"nome_local": None}, headers=token)
    assert sem_nome.json()["nome_local"] is None
    renomeado = cliente.patch(f"/me/locais/{casa['id']}", json={"rotulo": "X"}, headers=token)
    assert renomeado.json()["nome_local"] is None


def test_outra_conta_nao_ve_nem_altera(cliente: TestClient) -> None:
    ana = entrar(cliente)
    bia = entrar(cliente, "bia@exemplo.com")
    casa = criar(cliente, ana)
    caminho = f"/me/locais/{casa['id']}"

    assert cliente.get("/me/locais", headers=bia).json() == []
    assert cliente.get(caminho, headers=bia).status_code == 404
    assert cliente.patch(caminho, json={"rotulo": "Meu"}, headers=bia).status_code == 404
    assert cliente.delete(caminho, headers=bia).status_code == 404
    assert cliente.get(caminho, headers=ana).json()["rotulo"] == "Casa"


@pytest.mark.parametrize(
    "dados",
    [
        {**CASA, "raio_km": 0},
        {**CASA, "raio_km": 51},
        {**CASA, "latitude": 91},
        {**CASA, "rotulo": ""},
        {**CASA, "rotulo": "x" * 41},
        {**CASA, "rotulo": "   "},
        {k: v for k, v in CASA.items() if k != "latitude"},
    ],
)
def test_criar_invalido_da_422(cliente: TestClient, dados: dict) -> None:
    token = entrar(cliente)
    resposta = cliente.post("/me/locais", json=dados, headers=token)
    assert resposta.status_code == 422
    assert resposta.json()["detail"]


def test_patch_com_so_latitude_da_422(cliente: TestClient) -> None:
    token = entrar(cliente)
    casa = criar(cliente, token)
    resposta = cliente.patch(f"/me/locais/{casa['id']}", json={"latitude": -22.9}, headers=token)
    assert resposta.status_code == 422
    assert "juntas" in resposta.json()["detail"]


def test_id_mal_formado_da_422(cliente: TestClient) -> None:
    token = entrar(cliente)
    assert cliente.get("/me/locais/nao-e-uuid", headers=token).status_code == 422


def test_limite_de_locais_da_422(cliente: TestClient) -> None:
    token = entrar(cliente)
    for _ in range(3):
        criar(cliente, token)
    resposta = cliente.post("/me/locais", json=CASA, headers=token)
    assert resposta.status_code == 422
    assert resposta.json() == {"detail": "cada conta pode ter no máximo 3 locais salvos"}


def test_preferencias_de_notificacao(cliente: TestClient) -> None:
    token = entrar(cliente)
    inicial = cliente.get("/me/notificacoes", headers=token).json()
    assert inicial == [
        {
            "canal": "EMAIL",
            "ativa": False,
            "severidade_minima": "ALERTA",
            "severidade_minima_rotulo": "Alerta",
        }
    ]

    corpo = {"ativa": True, "severidade_minima": "ATENCAO"}
    resposta = cliente.put("/me/notificacoes/EMAIL", json=corpo, headers=token)
    assert resposta.status_code == 200
    assert resposta.json()["severidade_minima_rotulo"] == "Atenção"
    [email] = cliente.get("/me/notificacoes", headers=token).json()
    assert email["ativa"] is True


def test_preferencias_isoladas_por_conta(cliente: TestClient) -> None:
    ana = entrar(cliente)
    bia = entrar(cliente, "bia@exemplo.com")
    cliente.put("/me/notificacoes/EMAIL", json={"ativa": True}, headers=ana)
    [email] = cliente.get("/me/notificacoes", headers=bia).json()
    assert email["ativa"] is False


@pytest.mark.parametrize(
    ("caminho", "corpo"),
    [
        ("/me/notificacoes/EMAIL", {"ativa": True, "severidade_minima": "NORMAL"}),
        ("/me/notificacoes/EMAIL", {"ativa": True, "severidade_minima": "QUALQUER"}),
        ("/me/notificacoes/SMS", {"ativa": True}),
        ("/me/notificacoes/EMAIL", {}),
    ],
)
def test_preferencia_invalida_da_422(cliente: TestClient, caminho: str, corpo: dict) -> None:
    token = entrar(cliente)
    assert cliente.put(caminho, json=corpo, headers=token).status_code == 422
