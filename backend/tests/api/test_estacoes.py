import pytest
from fastapi.testclient import TestClient

from app.api.dependencias import criar_repositorios, executar_ciclo, montar_container
from app.aplicacao.filtros import FiltroEstacoes
from app.dominio.alerta import RegraCotaReferencia
from app.dominio.enums import ProvedorLeituras, TipoEstacao
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.municipio import Municipio
from app.infra.fontes.ana import ErroFonteAna, FonteAna
from app.infra.fontes.fake import CODIGO_ESTACAO_TIETE, FonteFake
from app.main import create_app
from tests.api.conftest import AGORA


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_metadados_informa_origem_simulada(client: TestClient) -> None:
    resposta = client.get("/metadados")

    assert resposta.status_code == 200
    assert resposta.json() == {"origem_dados": "simulado"}


def test_limites_da_estacao(client: TestClient) -> None:
    resposta = client.get("/estacoes/90000001/limites")

    assert resposta.status_code == 200
    assert resposta.json() == [
        {
            "grandeza": "NIVEL",
            "tipo": "COTA",
            "descricao": "Cotas de referência do nível do rio",
            "unidade": "cm",
            "janela_horas": None,
            "atencao": 300,
            "alerta": 400,
            "emergencia": 500,
        }
    ]


def test_limites_separam_chuva_observada_e_prevista(client: TestClient) -> None:
    resposta = client.get("/estacoes/90000004/limites")

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert [(item["grandeza"], item["tipo"]) for item in corpo] == [
        ("CHUVA", "CHUVA_ACUMULADA"),
        ("CHUVA", "CHUVA_PREVISTA"),
    ]


def test_limites_de_estacao_inexistente_retorna_404(client: TestClient) -> None:
    resposta = client.get("/estacoes/1/limites")

    assert resposta.status_code == 404


def test_listar_todas(client: TestClient) -> None:
    resposta = client.get("/estacoes")
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert len(corpo) == 20
    assert set(corpo[0]) >= {"codigo", "nome", "tipo", "latitude", "longitude", "grandezas"}


def test_listar_com_filtros(client: TestClient) -> None:
    codigos = [e["codigo"] for e in client.get("/estacoes?uf=mg").json()]
    assert codigos == [90000003, 90000005, 90000013]
    filtradas = client.get("/estacoes?uf=MG&apenas_telemetricas=true").json()
    assert [e["codigo"] for e in filtradas] == [90000003, 90000013]
    fluvio = client.get("/estacoes?tipo=FLUVIOMETRICA").json()
    assert {e["tipo"] for e in fluvio} == {"FLUVIOMETRICA"}


def test_listar_tipo_invalido(client: TestClient) -> None:
    assert client.get("/estacoes?tipo=XYZ").status_code == 422


def test_obter_estacao(client: TestClient) -> None:
    corpo = client.get("/estacoes/90000001").json()
    assert corpo["rio"] == "Rio Tietê"
    assert corpo["grandezas"] == ["CHUVA", "NIVEL", "VAZAO"]
    assert corpo["severidade"] == "ALERTA"
    assert corpo["severidade_rotulo"] == "Alerta"
    assert corpo["alerta"]["codigo_estacao"] == 90000001
    assert corpo["alerta"]["status"] == "ATIVO"


def test_listar_traz_situacao_de_cada_estacao(client: TestClient) -> None:
    situacoes = {e["codigo"]: e["severidade"] for e in client.get("/estacoes").json()}
    assert situacoes == {
        90000001: "ALERTA",
        90000002: "NORMAL",
        90000003: "NORMAL",
        90000004: "EMERGENCIA",
        90000005: "NORMAL",
        90000006: "ATENCAO",
        90000007: "EMERGENCIA",
        90000008: "ATENCAO",
        90000009: "NORMAL",
        90000010: "NORMAL",
        90000011: "ALERTA",
        90000012: "ATENCAO",
        90000013: "ALERTA",
        90000014: "EMERGENCIA",
        90000015: "NORMAL",
        90000016: "ALERTA",
        90000017: "ATENCAO",
        90000018: "NORMAL",
        90000019: "ATENCAO",
        90000020: "NORMAL",
    }
    normais = client.get("/estacoes?uf=MG").json()
    assert all(e["alerta"] is None for e in normais if e["severidade"] == "NORMAL")


def test_acesso_direto_sincroniza_estacao_ainda_nao_carregada() -> None:
    fonte = FonteFake(AGORA)
    fonte.carregar_na_inicializacao = False
    app = create_app(lambda: montar_container(fonte, relogio=lambda: AGORA), intervalo=lambda: None)

    with TestClient(app) as cliente:
        resposta = cliente.get("/estacoes/90000001")

    assert resposta.status_code == 200
    assert resposta.json()["codigo"] == 90000001


def test_medicoes_diretas_sincronizam_estacao_ainda_nao_carregada() -> None:
    fonte = FonteFake(AGORA)
    fonte.carregar_na_inicializacao = False
    app = create_app(lambda: montar_container(fonte, relogio=lambda: AGORA), intervalo=lambda: None)

    with TestClient(app) as cliente:
        resposta = cliente.get("/estacoes/90000001/medicoes?grandeza=NIVEL")

    assert resposta.status_code == 200
    assert resposta.json()["medicoes"]


def test_indisponibilidade_da_ana_retorna_503(monkeypatch) -> None:
    fonte = FonteAna("id", "senha")

    def indisponivel(codigo):
        raise ErroFonteAna("ANA indisponível")

    monkeypatch.setattr(fonte, "buscar_estacao", indisponivel)
    app = create_app(lambda: montar_container(fonte, relogio=lambda: AGORA), intervalo=lambda: None)

    with TestClient(app) as cliente:
        resposta = cliente.get("/estacoes/15400000")

    assert resposta.status_code == 503
    assert resposta.json()["detail"] == "ANA indisponível"


def test_estacao_inexistente(client: TestClient) -> None:
    resposta = client.get("/estacoes/1")
    assert resposta.status_code == 404
    assert "não encontrada" in resposta.json()["detail"]


def test_estacoes_proximas(client: TestClient) -> None:
    # Centro de São Paulo: Tietê, Pinheiros e Jaguaré a poucos km; Santos, Campinas e
    # São José dos Campos entre 50 e 100 km.
    perto = client.get("/estacoes/proximas?lat=-23.55&lon=-46.63").json()
    assert [e["codigo"] for e in perto] == [90000001, 90000006, 90000007]
    longe = client.get("/estacoes/proximas?lat=-23.55&lon=-46.63&raio_km=100").json()
    assert [e["codigo"] for e in longe] == [
        90000001,
        90000006,
        90000007,
        90000008,
        90000002,
        90000010,
    ]
    distancias = [e["distancia_km"] for e in longe]
    assert distancias == sorted(distancias)
    assert [e["severidade"] for e in longe[:3]] == ["ALERTA", "ATENCAO", "EMERGENCIA"]


def test_estacoes_proximas_valida_parametros(client: TestClient) -> None:
    assert client.get("/estacoes/proximas?lat=-100&lon=0").status_code == 422
    assert client.get("/estacoes/proximas?lat=0").status_code == 422


def test_serie_padrao_ultimas_24h(client: TestClient) -> None:
    corpo = client.get("/estacoes/90000001/medicoes?grandeza=NIVEL").json()
    assert (corpo["grandeza_rotulo"], corpo["unidade"]) == ("Nível", "cm")
    assert len(corpo["medicoes"]) == 25  # leituras horárias, intervalo fechado
    assert corpo["medicoes"][-1]["data_hora_utc"].startswith(AGORA.strftime("%Y-%m-%dT%H"))
    ultima = corpo["medicoes"][-1]
    assert ultima["valor"] == 440
    assert ultima["origem"] == "TELEMETRICA"
    assert ultima["atualizado_na_fonte_em"] is not None


def test_serie_com_periodo(client: TestClient) -> None:
    resposta = client.get(
        "/estacoes/90000004/medicoes",
        params={
            "grandeza": "CHUVA",
            "inicio": "2026-01-10T09:00:00Z",
            "fim": "2026-01-10T11:00:00-00:00",
        },
    )
    assert [m["valor"] for m in resposta.json()["medicoes"]] == [4, 4, 4]


def test_serie_rejeita_periodo_invalido(client: TestClient) -> None:
    base = "/estacoes/90000001/medicoes?grandeza=NIVEL"
    assert client.get(f"{base}&inicio=2026-01-10T00:00:00").status_code == 422  # sem fuso
    invertido = f"{base}&inicio=2026-01-10T10:00:00Z&fim=2026-01-10T09:00:00Z"
    assert client.get(invertido).status_code == 422
    longo = f"{base}&inicio=2025-01-01T00:00:00Z&fim=2026-01-01T00:00:00Z"
    assert client.get(longo).status_code == 422


def test_serie_de_estacao_inexistente(client: TestClient) -> None:
    assert client.get("/estacoes/1/medicoes?grandeza=NIVEL").status_code == 404


def test_busca_por_nome_municipio_ou_rio(client: TestClient) -> None:
    def codigos(q: str) -> list[int]:
        resposta = client.get("/estacoes", params={"q": q})
        assert resposta.status_code == 200
        return [e["codigo"] for e in resposta.json()]

    assert codigos("tiete") == [90000001]
    assert codigos("SÃO paulo") == [90000001, 90000006]
    assert codigos("petropolis") == [90000004]
    assert codigos("velhas") == [90000003]
    com_rio = codigos("rio")
    assert 90000001 in com_rio
    assert 90000003 in com_rio
    assert codigos("inexistente") == []


def test_busca_combina_com_uf_e_traz_situacao(client: TestClient) -> None:
    corpo = client.get("/estacoes", params={"q": "exemplo", "uf": "MG"}).json()
    assert [e["codigo"] for e in corpo] == [90000003, 90000005, 90000013]
    assert all("severidade" in e for e in corpo)


@pytest.mark.parametrize("q", ["a", "x" * 101])
def test_busca_valida_tamanho_do_termo(client: TestClient, q: str) -> None:
    assert client.get("/estacoes", params={"q": q}).status_code == 422


def test_busca_so_com_espacos_nao_traz_nada(client: TestClient) -> None:
    resposta = client.get("/estacoes", params={"q": "   "})
    assert resposta.status_code == 200
    assert resposta.json() == []


class FonteSemCarga(FonteFake):
    carregar_na_inicializacao = False

    def __init__(self) -> None:
        super().__init__(AGORA)
        self.listagens: list[str | None] = []

    def listar_estacoes(self, filtro):
        self.listagens.append(filtro.uf)
        return super().listar_estacoes(filtro)


def test_busca_sem_uf_nao_sincroniza_o_inventario() -> None:
    fonte = FonteSemCarga()
    app = create_app(lambda: montar_container(fonte, relogio=lambda: AGORA))
    with TestClient(app) as client:
        assert client.get("/estacoes", params={"q": "tiete"}).json() == []
        assert fonte.listagens == []

        client.get("/estacoes", params={"uf": "SP"})  # o usuário abre o estado
        assert [e["codigo"] for e in client.get("/estacoes?q=tiete").json()] == [90000001]
        assert fonte.listagens == ["SP"]


def test_busca_com_uf_sincroniza_so_o_estado() -> None:
    fonte = FonteSemCarga()
    app = create_app(lambda: montar_container(fonte, relogio=lambda: AGORA))
    with TestClient(app) as client:
        corpo = client.get("/estacoes", params={"q": "velhas", "uf": "mg"}).json()
        assert [e["codigo"] for e in corpo] == [90000003]
        assert fonte.listagens == ["mg"]


def test_chuva_mensal_compara_com_normal_do_inmet(client: TestClient) -> None:
    resposta = client.get("/estacoes/90000001/chuva-mensal")
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert (corpo["ano"], corpo["mes"]) == (2026, 1)
    assert corpo["referencia"]["codigo"] == 83781  # São Paulo (Mirante de Santana)
    assert corpo["referencia"]["fonte"].startswith("INMET")
    assert corpo["normal_mm"] == 292.1
    assert corpo["medicoes"] > 0
    assert corpo["percentual"] == round(corpo["acumulado_mm"] / 292.1 * 100, 1)
    assert corpo["classificacao"] in {"ABAIXO", "NORMAL", "ACIMA"}
    assert corpo["classificacao_rotulo"]


def test_chuva_mensal_de_estacao_inexistente(client: TestClient) -> None:
    assert client.get("/estacoes/1/chuva-mensal").status_code == 404


def test_cota_sem_inundacao_expoe_emergencia_nula_e_para_em_alerta() -> None:
    regra = RegraCotaReferencia(CODIGO_ESTACAO_TIETE, cota_atencao_cm=300, cota_alerta_cm=400)
    app = create_app(
        lambda: montar_container(
            FonteFake(AGORA),
            relogio=lambda: AGORA,
            repositorios=criar_repositorios("memoria", regras=[regra]),
        ),
        intervalo=lambda: None,
    )
    with TestClient(app) as client:
        limites = client.get(f"/estacoes/{CODIGO_ESTACAO_TIETE}/limites").json()
        estacao = client.get(f"/estacoes/{CODIGO_ESTACAO_TIETE}").json()

    assert [(item["atencao"], item["alerta"], item["emergencia"]) for item in limites] == [
        (300, 400, None)
    ]
    assert estacao["severidade"] == "ALERTA"


CODIGO_CEMADEN = 2346728


class FonteSoComAna(FonteFake):
    """Cenário simulado com uma estação do Cemaden e só as leituras da ANA integradas."""

    provedores_de_leituras = frozenset({ProvedorLeituras.ANA})

    def _cemaden(self) -> Estacao:
        return Estacao(
            CODIGO_CEMADEN,
            "SÃO PAULO_Pinheiros",
            TipoEstacao.PLUVIOMETRICA,
            Coordenada(-23.5631, -46.7024),
            Municipio("São Paulo", "SP"),
            provedor_leituras=ProvedorLeituras.CEMADEN,
            codigo_adicional="355030853",
        )

    def listar_estacoes(self, filtro: FiltroEstacoes) -> list[Estacao]:
        estacoes = super().listar_estacoes(filtro)
        return [*estacoes, self._cemaden()] if filtro.aceita(self._cemaden()) else estacoes

    def buscar_estacao(self, codigo: int) -> Estacao | None:
        return self._cemaden() if codigo == CODIGO_CEMADEN else super().buscar_estacao(codigo)


def test_estacao_sem_fonte_de_leituras_responde_409_nas_leituras() -> None:
    app = create_app(
        lambda: montar_container(FonteSoComAna(AGORA), relogio=lambda: AGORA),
        intervalo=lambda: None,
    )
    with TestClient(app) as client:
        estacao = client.get(f"/estacoes/{CODIGO_CEMADEN}").json()
        assert estacao["provedor_leituras"] == "CEMADEN"
        assert estacao["leituras_integradas"] is False
        assert client.get(f"/estacoes/{CODIGO_ESTACAO_TIETE}").json()["leituras_integradas"]

        for rota in ("medicoes?grandeza=CHUVA", "chuva-mensal"):
            resposta = client.get(f"/estacoes/{CODIGO_CEMADEN}/{rota}")
            assert resposta.status_code == 409, rota
            assert "CEMADEN" in resposta.json()["detail"]

        # O ciclo não quebra com a estação do Cemaden (a carga inicial já coletou o resto).
        assert executar_ciclo(app.state.container) == 0
