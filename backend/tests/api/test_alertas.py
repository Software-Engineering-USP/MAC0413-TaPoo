from fastapi.testclient import TestClient


def test_alertas_ativos_ordenados_por_severidade(client: TestClient) -> None:
    corpo = client.get("/alertas").json()
    assert [(a["codigo_estacao"], a["severidade"]) for a in corpo][:4] == [
        (90000004, "EMERGENCIA"),
        (90000007, "EMERGENCIA"),
        (90000014, "EMERGENCIA"),
        (90000001, "ALERTA"),
    ]
    ordem = ["EMERGENCIA", "ALERTA", "ATENCAO"]
    indices = [ordem.index(a["severidade"]) for a in corpo]
    assert indices == sorted(indices)
    assert len(corpo) == 12
    assert all(a["status"] == "ATIVO" and a["encerrado_em"] is None for a in corpo)
    assert "Chuva acumulada" in corpo[0]["mensagem"]


def test_alertas_filtrados_pela_uf_da_estacao(client: TestClient) -> None:
    corpo = client.get("/alertas", params={"uf": "SP"}).json()
    assert [(a["codigo_estacao"], a["severidade"]) for a in corpo] == [
        (90000007, "EMERGENCIA"),
        (90000001, "ALERTA"),
        (90000006, "ATENCAO"),
        (90000008, "ATENCAO"),
    ]
    assert (
        client.get("/alertas", params={"uf": "rj"}).json()
        == client.get("/alertas", params={"uf": "RJ"}).json()
    )
    assert client.get("/alertas", params={"uf": "TO"}).json() == []


def test_alertas_validam_a_uf(client: TestClient) -> None:
    assert client.get("/alertas", params={"uf": "S"}).status_code == 422
    assert client.get("/alertas", params={"uf": "SPX"}).status_code == 422


def test_alertas_trazem_rotulo_da_severidade(client: TestClient) -> None:
    rotulos = [a["severidade_rotulo"] for a in client.get("/alertas").json()]
    assert set(rotulos) == {"Emergência", "Alerta", "Atenção"}
    assert rotulos[0] == "Emergência"
    assert rotulos[-1] == "Atenção"


def test_historico_de_alertas_da_estacao(client: TestClient) -> None:
    corpo = client.get("/estacoes/90000004/alertas").json()
    assert [(a["severidade"], a["status"]) for a in corpo] == [("EMERGENCIA", "ATIVO")]
    assert client.get("/estacoes/90000003/alertas").json() == []


def test_historico_de_alertas_valida_limite_e_estacao(client: TestClient) -> None:
    assert client.get("/estacoes/90000004/alertas?limite=0").status_code == 422
    assert client.get("/estacoes/90000004/alertas?limite=501").status_code == 422
    assert client.get("/estacoes/99999999/alertas").status_code == 404


def test_alertas_expoem_fatores_da_explicacao(client: TestClient) -> None:
    alertas = client.get("/alertas").json()
    alerta = next(a for a in alertas if a["codigo_estacao"] == 90000001)
    fatores_esperados = [
        {
            "descricao": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
            "severidade": "ALERTA",
            "severidade_rotulo": "Alerta",
        }
    ]

    assert alerta["fatores"] == fatores_esperados
    assert alerta["fatores"][0]["descricao"] in alerta["mensagem"]
    estacao = client.get("/estacoes/90000001").json()
    assert estacao["alerta"]["fatores"] == fatores_esperados
