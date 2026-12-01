import json
import logging
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Self
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

import pytest

from app.aplicacao.coleta import ColetarMedicoes
from app.aplicacao.filtros import FiltroEstacoes
from app.aplicacao.fonte_roteada import FonteRoteada
from app.aplicacao.monitoramento import MonitorarEstacoes
from app.dominio.enums import NivelConsistencia, ProvedorLeituras, TipoEstacao
from app.dominio.erros import FonteIndisponivel
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.municipio import Municipio
from app.dominio.periodo import Periodo
from app.infra.fontes import cemaden
from app.infra.fontes.cemaden import (
    ErroFonteCemaden,
    FonteCemaden,
    LimiteDeRequisicoes,
    interpretar_dados_pcd,
    resolver_codigo,
)
from app.infra.memoria.repositorios import (
    AlertaRepositorioMemoria,
    EstacaoRepositorioMemoria,
    MedicaoRepositorioMemoria,
    RegraRepositorioMemoria,
)

_FIXTURES = Path(__file__).parents[1] / "fixtures" / "cemaden"
AGORA = datetime(2026, 12, 1, 17, 0, tzinfo=UTC)
SENHA = "senha-secreta"


def fixture(nome: str) -> str:
    return (_FIXTURES / nome).read_text(encoding="utf-8")


CADASTRO = json.loads(fixture("cadastro-amostra.json"))


def estacao(codigo: int, adicional: str | None, nome: str) -> Estacao:
    return Estacao(
        codigo=codigo,
        nome=nome,
        tipo=TipoEstacao.PLUVIOMETRICA,
        coordenada=Coordenada(-23.56, -46.70),
        municipio=Municipio("SÃO PAULO", "SP"),
        telemetrica=True,
        provedor_leituras=ProvedorLeituras.CEMADEN,
        codigo_adicional=adicional,
    )


PINHEIROS = estacao(2346728, "355030853", "SÃO PAULO_Pinheiros")
CIDADE_LIDER = estacao(2346682, "355030806", "SÃO PAULO_Cidade Líder")
SEM_CORRESPONDENTE = estacao(2247241, "350950201", "CAMPINAS_Vila Vitoria")
SEM_CODIGO = estacao(2247000, None, "CAMPINAS_Sem Código")


class Repositorio:
    def __init__(self, *estacoes: Estacao) -> None:
        self._estacoes = {e.codigo: e for e in estacoes}

    def por_codigo(self, codigo: int) -> Estacao | None:
        return self._estacoes.get(codigo)


class Resposta:
    def __init__(self, corpo: str) -> None:
        self._corpo = corpo.encode()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args) -> None:
        return None

    def read(self) -> bytes:
        return self._corpo


def erro_http(url: str, codigo: int, corpo: str) -> HTTPError:
    return HTTPError(url, codigo, "erro", {}, BytesIO(corpo.encode()))


class ApiFake:
    """Responde como o SGAA (token) e o SWS (cadastro e dados) do Cemaden."""

    def __init__(self, dados: str | None = None) -> None:
        self.dados = fixture("dados-pcd-pinheiros.txt") if dados is None else dados
        self.tokens_emitidos = 0
        self.logins: list[dict] = []
        self.consultas: list[tuple[str, dict[str, list[str]], str]] = []
        self.falhas: list[Exception] = []
        self._lock = Lock()

    def __call__(self, requisicao, timeout: float) -> Resposta:
        url = requisicao.full_url
        if url == cemaden._URL_TOKEN_PADRAO:
            assert requisicao.get_method() == "POST"
            with self._lock:
                self.logins.append(json.loads(requisicao.data))
                self.tokens_emitidos += 1
                return Resposta(json.dumps({"timeToExp": "14400", "token": self.token}))
        partes = urlparse(url)
        with self._lock:
            self.consultas.append(
                (partes.path, parse_qs(partes.query), requisicao.get_header("Token"))
            )
            if partes.path.endswith("/dados_pcd") and self.falhas:
                raise self.falhas.pop(0)
        if partes.path.endswith("/pcds-cadastro/dados-cadastrais"):
            return Resposta(json.dumps(CADASTRO))
        if partes.path.endswith("/pcds/dados_rede"):
            return Resposta(fixture("dados-rede-sp.txt"))
        return Resposta(self.dados)

    @property
    def token(self) -> str:
        return f"token-{self.tokens_emitidos}"

    def dados_consultados(self) -> list[dict[str, list[str]]]:
        return [q for caminho, q, _ in self.consultas if caminho.endswith("/dados_pcd")]

    def ufs_consultadas(self) -> list[dict[str, list[str]]]:
        return [q for caminho, q, _ in self.consultas if caminho.endswith("/dados_rede")]


class LimiteContado(LimiteDeRequisicoes):
    """Sem esperar de verdade; conta quantas requisições passaram pelo limite."""

    def __init__(self) -> None:
        super().__init__(maximo=1_000)
        self.vezes = 0

    def aguardar(self) -> None:
        self.vezes += 1
        super().aguardar()


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> ApiFake:
    fake = ApiFake()
    monkeypatch.setattr(cemaden, "urlopen", fake)
    return fake


def fonte(*estacoes: Estacao, relogio=lambda: AGORA, limite=None) -> FonteCemaden:
    return FonteCemaden(
        "grupo@example.com",
        SENHA,
        Repositorio(*estacoes or (PINHEIROS,)),
        relogio=relogio,
        limite=limite or LimiteContado(),
    )


def ultimas(horas: int) -> Periodo:
    return Periodo(AGORA - timedelta(hours=horas), AGORA)


def test_rejeita_credenciais_vazias() -> None:
    repositorio = Repositorio()
    with pytest.raises(ValueError, match="e-mail e senha"):
        FonteCemaden("", "senha", repositorio)
    with pytest.raises(ValueError, match="e-mail e senha"):
        FonteCemaden("a@b", " ", repositorio)


def test_declara_so_o_cemaden_e_nao_lista_estacoes() -> None:
    f = fonte()
    assert f.provedores_de_leituras == {ProvedorLeituras.CEMADEN}
    assert f.carregar_na_inicializacao is False
    assert f.listar_estacoes(FiltroEstacoes()) == []
    assert f.buscar_estacao(2346728) is None


def test_interpreta_resposta_real_so_com_a_chuva_em_utc() -> None:
    medicoes = interpretar_dados_pcd(fixture("dados-pcd-pinheiros.txt"), 2346728)

    # A resposta traz chuva e intensidade da precipitação; só a chuva interessa.
    assert len(medicoes) == 9
    primeira, chuvosa = medicoes[0], medicoes[2]
    assert primeira.data_hora_utc == datetime(2026, 12, 1, 10, 30, tzinfo=UTC)
    assert (chuvosa.data_hora_utc, chuvosa.valor) == (
        datetime(2026, 12, 1, 11, 40, tzinfo=UTC),
        0.2,
    )
    assert chuvosa.status_fonte == "0004"
    assert {m.codigo_estacao for m in medicoes} == {2346728}
    assert {m.consistencia for m in medicoes} == {NivelConsistencia.BRUTO}


def test_resposta_sem_resultado_ou_com_linhas_invalidas_vira_lista_vazia() -> None:
    assert interpretar_dados_pcd(fixture("sem-resultado.txt"), 1) == []
    cabecalho = "cod.estacao;nome;datahora;sensor;valor;qualificacao\n"
    invalidas = (
        "X;Y;data-ruim;chuva;1.0;0000\n"
        "X;Y;2026-12-01 10:00:00;chuva;não-é-número;0000\n"
        "X;Y;2026-12-01 10:00:00;chuva;-1.0;0000\n"
        "\n"
        "X;Y;2026-12-01 11:00:00;chuva;0.4;\n"
    )
    medicoes = interpretar_dados_pcd(cabecalho + invalidas, 1)
    assert [(m.valor, m.status_fonte) for m in medicoes] == [(0.4, None)]


@pytest.mark.parametrize(
    ("estacao_ana", "esperado"),
    [
        (PINHEIROS, "355030853A"),
        # Duas pluviométricas com o mesmo prefixo: o nome decide.
        (CIDADE_LIDER, "355030806B"),
        (estacao(1, "355030806", "SÃO PAULO_Cidade Tiradentes 2"), "355030806A"),
        # Pluviométrica, hidrológica e geotécnica: o tipo decide.
        (estacao(2, "350970004", "CAMPOS DO JORDÃO_Outro Nome"), "350970004A"),
        # Duas pluviométricas e nenhum nome igual: não dá para escolher.
        (estacao(3, "355030822", "SÃO PAULO_Outro Nome"), None),
        (SEM_CORRESPONDENTE, None),
        (SEM_CODIGO, None),
    ],
)
def test_resolve_o_codigo_do_cemaden(estacao_ana: Estacao, esperado: str | None) -> None:
    assert resolver_codigo(estacao_ana, CADASTRO) == esperado


def test_busca_a_chuva_do_periodo_com_token_no_header(api: ApiFake) -> None:
    periodo = Periodo(AGORA - timedelta(hours=12), AGORA - timedelta(hours=4, minutes=30))
    medicoes = fonte().buscar_medicoes(2346728, periodo)

    assert api.logins == [{"email": "grupo@example.com", "password": SENHA}]
    assert all(token == "token-1" for _, _, token in api.consultas)
    [consulta] = api.dados_consultados()
    assert consulta == {
        "rede": ["11"],
        "codigo": ["355030853A"],
        "sensor": ["10"],
        "inicio": ["202612010500"],
        "fim": ["202612011230"],
    }
    # A resposta gravada vai até 16:30; o que fica fora do período é descartado.
    assert [m.data_hora_utc.strftime("%H:%M") for m in medicoes] == [
        "10:30",
        "11:00",
        "11:40",
        "12:10",
    ]
    assert medicoes == sorted(medicoes, key=lambda m: m.data_hora_utc)


def test_reusa_token_e_cadastro_entre_consultas(api: ApiFake) -> None:
    f = fonte(PINHEIROS, CIDADE_LIDER)
    f.buscar_medicoes(2346728, ultimas(6))
    f.buscar_medicoes(2346682, ultimas(6))

    assert api.tokens_emitidos == 1
    caminhos = [caminho for caminho, _, _ in api.consultas]
    assert sum(c.endswith("/dados-cadastrais") for c in caminhos) == 1
    assert [q["codigo"] for q in api.dados_consultados()] == [["355030853A"], ["355030806B"]]


def test_renova_token_e_cadastro_quando_vencem(api: ApiFake) -> None:
    agora = [AGORA]
    f = fonte(relogio=lambda: agora[0])
    f.buscar_medicoes(2346728, ultimas(6))
    agora[0] = AGORA + timedelta(hours=25)
    f.buscar_medicoes(2346728, ultimas(6))

    assert api.tokens_emitidos == 2
    assert sum(c.endswith("/dados-cadastrais") for c, _, _ in api.consultas) == 2


def test_periodo_longo_vai_em_janelas_de_31_dias(api: ApiFake) -> None:
    # A API recusa mais de 31 dias por consulta; janelas grandes gastam menos do limite.
    periodo = Periodo(AGORA - timedelta(days=45), AGORA)
    medicoes = fonte().buscar_medicoes(2346728, periodo)

    janelas = sorted((q["inicio"][0], q["fim"][0]) for q in api.dados_consultados())
    assert janelas == [
        ("202610171700", "202611171700"),
        ("202611171700", "202612011700"),
    ]
    assert api.tokens_emitidos == 1
    # As duas janelas devolvem a mesma resposta gravada: cada leitura aparece uma vez.
    assert len(medicoes) == 9


def test_token_expirado_e_renovado_uma_vez(api: ApiFake) -> None:
    api.falhas.append(erro_http("u", 401, fixture("erro-token-invalido.txt")))

    medicoes = fonte().buscar_medicoes(2346728, ultimas(7))

    assert len(medicoes) == 9
    assert api.tokens_emitidos == 2
    assert [token for _, _, token in api.consultas][-2:] == ["token-1", "token-2"]


def test_token_recusado_de_novo_vira_erro_da_fonte(api: ApiFake) -> None:
    api.falhas.extend(erro_http("u", 401, fixture("erro-token-invalido.txt")) for _ in range(2))

    fonte_cemaden = fonte()
    periodo = ultimas(6)
    with pytest.raises(ErroFonteCemaden, match="HTTP 401") as erro:
        fonte_cemaden.buscar_medicoes(2346728, periodo)
    assert SENHA not in str(erro.value)


def test_erro_http_que_nao_e_de_token_nao_renova_sessao(
    api: ApiFake, caplog: pytest.LogCaptureFixture
) -> None:
    api.falhas.append(erro_http("u", 400, fixture("erro-periodo.txt")))

    fonte_cemaden = fonte()
    periodo = ultimas(6)
    with caplog.at_level(logging.WARNING), pytest.raises(FonteIndisponivel, match="HTTP 400"):
        fonte_cemaden.buscar_medicoes(2346728, periodo)
    assert api.tokens_emitidos == 1
    assert "31 dia" in caplog.text


@pytest.mark.parametrize(
    ("falha", "mensagem"),
    [
        (TimeoutError(), "não respondeu"),
        (URLError(TimeoutError()), "não respondeu"),
        (URLError("sem rota"), "rede"),
        (OSError("conexão caiu"), "falhou"),
    ],
)
def test_falhas_de_rede_viram_erro_da_fonte(api: ApiFake, falha: Exception, mensagem: str) -> None:
    api.falhas.append(falha)
    fonte_cemaden = fonte()
    periodo = ultimas(6)
    with pytest.raises(ErroFonteCemaden, match=mensagem):
        fonte_cemaden.buscar_medicoes(2346728, periodo)


def test_estacao_sem_correspondente_nao_tem_leituras(
    api: ApiFake, caplog: pytest.LogCaptureFixture
) -> None:
    f = fonte(SEM_CORRESPONDENTE, SEM_CODIGO)
    with caplog.at_level(logging.WARNING):
        assert f.buscar_medicoes(2247241, ultimas(6)) == []
        assert f.buscar_medicoes(2247241, ultimas(6)) == []
        assert f.buscar_medicoes(2247000, ultimas(6)) == []
        assert f.buscar_medicoes(999, ultimas(6)) == []

    assert api.dados_consultados() == []
    assert caplog.text.count("sem correspondente") == 1


def test_autenticacao_recusada_nao_expoe_credenciais(monkeypatch: pytest.MonkeyPatch) -> None:
    def recusar(requisicao, timeout):
        raise erro_http(requisicao.full_url, 401, "Alerta\nUsuário ou senha inválidos!")

    monkeypatch.setattr(cemaden, "urlopen", recusar)
    fonte_cemaden = fonte()
    periodo = ultimas(6)
    with pytest.raises(ErroFonteCemaden, match="recusada") as erro:
        fonte_cemaden.buscar_medicoes(2346728, periodo)
    assert SENHA not in str(erro.value)
    assert "grupo@example.com" not in str(erro.value)


@pytest.mark.parametrize(
    ("resposta", "mensagem"),
    [
        (TimeoutError(), "não respondeu"),
        (OSError("sem rede"), "autenticar"),
        ("não é json", "autenticar"),
        (json.dumps({"timeToExp": "1"}), "não retornou um token"),
    ],
)
def test_falhas_na_autenticacao(
    monkeypatch: pytest.MonkeyPatch, resposta: Exception | str, mensagem: str
) -> None:
    def autenticar(requisicao, timeout):
        if isinstance(resposta, Exception):
            raise resposta
        return Resposta(resposta)

    monkeypatch.setattr(cemaden, "urlopen", autenticar)
    fonte_cemaden = fonte()
    periodo = ultimas(6)
    with pytest.raises(ErroFonteCemaden, match=mensagem):
        fonte_cemaden.buscar_medicoes(2346728, periodo)


@pytest.mark.parametrize("cadastro", ["não é json", json.dumps({"erro": 1})])
def test_cadastro_ilegivel_vira_erro_da_fonte(
    api: ApiFake, monkeypatch: pytest.MonkeyPatch, cadastro: str
) -> None:
    def responder(requisicao, timeout):
        if "dados-cadastrais" in requisicao.full_url:
            return Resposta(cadastro)
        return api(requisicao, timeout)

    monkeypatch.setattr(cemaden, "urlopen", responder)
    fonte_cemaden = fonte()
    periodo = ultimas(6)
    with pytest.raises(ErroFonteCemaden, match="cadastro"):
        fonte_cemaden.buscar_medicoes(2346728, periodo)


def test_periodo_recente_sai_de_uma_consulta_da_uf_para_todas_as_estacoes(api: ApiFake) -> None:
    f = fonte(PINHEIROS, CIDADE_LIDER)

    pinheiros = f.buscar_medicoes(2346728, ultimas(2))
    cidade_lider = f.buscar_medicoes(2346682, ultimas(2))

    assert api.ufs_consultadas() == [
        {
            "rede": ["11"],
            "uf": ["SP"],
            "sensor": ["10"],
            "inicio": ["202612011100"],
            "fim": ["202612011700"],
        }
    ]
    assert api.dados_consultados() == []
    assert [(m.data_hora_utc.strftime("%H:%M"), m.valor) for m in pinheiros] == [
        ("15:00", 0.0),
        ("16:00", 0.0),
        ("16:30", 0.2),
    ]
    assert {m.codigo_estacao for m in pinheiros} == {2346728}
    # Sem linhas na resposta da UF, a estação só não teve leituras nesse intervalo.
    assert cidade_lider == []


def test_consulta_da_uf_vale_por_alguns_minutos(api: ApiFake) -> None:
    agora = [AGORA]
    f = fonte(relogio=lambda: agora[0])
    f.buscar_medicoes(2346728, Periodo(agora[0] - timedelta(hours=1), agora[0]))
    agora[0] += timedelta(minutes=4)
    f.buscar_medicoes(2346728, Periodo(agora[0] - timedelta(hours=1), agora[0]))
    assert len(api.ufs_consultadas()) == 1

    agora[0] += timedelta(minutes=2)
    f.buscar_medicoes(2346728, Periodo(agora[0] - timedelta(hours=1), agora[0]))
    assert len(api.ufs_consultadas()) == 2


def test_toda_requisicao_passa_pelo_limite(api: ApiFake) -> None:
    limite = LimiteContado()
    f = fonte(limite=limite)
    f.buscar_medicoes(2346728, ultimas(2))
    f.buscar_medicoes(2346728, ultimas(12))

    # Login, cadastro, consulta da UF e consulta da estação.
    assert limite.vezes == 4 == api.tokens_emitidos + len(api.consultas)


def test_limite_espera_a_vez_em_vez_de_passar_do_maximo() -> None:
    relogio = [0.0]
    esperas: list[float] = []

    def dormir(segundos: float) -> None:
        esperas.append(segundos)
        relogio[0] += segundos

    limite = LimiteDeRequisicoes(3, 60.0, relogio=lambda: relogio[0], dormir=dormir)
    for instante in (0.0, 10.0, 20.0):
        relogio[0] = instante
        limite.aguardar()
    assert esperas == []

    relogio[0] = 30.0
    limite.aguardar()  # a 4ª no mesmo minuto espera a 1ª sair da janela
    assert esperas == [30.0]
    assert relogio[0] == 60.0

    relogio[0] = 200.0
    limite.aguardar()  # a janela já esvaziou: sem espera
    assert esperas == [30.0]


def test_cadastro_lento_tem_timeout_proprio(api: ApiFake, monkeypatch: pytest.MonkeyPatch) -> None:
    timeouts: dict[str, float] = {}

    def registrar(requisicao, timeout):
        timeouts[urlparse(requisicao.full_url).path.rsplit("/", 1)[-1]] = timeout
        return api(requisicao, timeout)

    monkeypatch.setattr(cemaden, "urlopen", registrar)
    fonte().buscar_medicoes(2346728, ultimas(12))
    assert timeouts["dados-cadastrais"] == 120.0
    assert timeouts["dados_pcd"] == 60.0


def test_falha_do_cadastro_pausa_novas_tentativas(
    api: ApiFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    agora = [AGORA]
    fora_do_ar = [True]

    def responder(requisicao, timeout):
        if "dados-cadastrais" in requisicao.full_url and fora_do_ar[0]:
            api.consultas.append(("dados-cadastrais", {}, ""))
            raise TimeoutError
        return api(requisicao, timeout)

    monkeypatch.setattr(cemaden, "urlopen", responder)
    f = fonte(PINHEIROS, CIDADE_LIDER, relogio=lambda: agora[0])
    periodo = ultimas(12)
    with pytest.raises(ErroFonteCemaden, match="não respondeu"):
        f.buscar_medicoes(2346728, periodo)
    # As outras estações do ciclo não pedem o cadastro de novo.
    periodo = ultimas(12)
    with pytest.raises(ErroFonteCemaden, match="indisponível"):
        f.buscar_medicoes(2346682, periodo)
    assert len(api.consultas) == 1

    fora_do_ar[0] = False
    agora[0] += timedelta(minutes=6)
    assert len(f.buscar_medicoes(2346728, ultimas(12))) == 9


def test_cadastro_antigo_vale_se_a_renovacao_falhar(
    api: ApiFake, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    agora = [AGORA]
    f = fonte(relogio=lambda: agora[0])
    f.buscar_medicoes(2346728, ultimas(12))

    def cadastro_fora(requisicao, timeout):
        if "dados-cadastrais" in requisicao.full_url:
            raise TimeoutError
        return api(requisicao, timeout)

    monkeypatch.setattr(cemaden, "urlopen", cadastro_fora)
    agora[0] += timedelta(hours=25)
    with caplog.at_level(logging.WARNING):
        medicoes = f.buscar_medicoes(2346728, Periodo(AGORA - timedelta(hours=12), AGORA))
    assert len(medicoes) == 9
    assert "seguindo com o anterior" in caplog.text


def test_erro_do_servidor_e_repetido_uma_vez(api: ApiFake) -> None:
    api.falhas.append(erro_http("u", 500, "Erro"))
    assert len(fonte().buscar_medicoes(2346728, ultimas(12))) == 9
    assert api.tokens_emitidos == 1

    api.falhas.extend(erro_http("u", 503, "Erro") for _ in range(2))
    fonte_cemaden = fonte()
    periodo = ultimas(12)
    with pytest.raises(ErroFonteCemaden, match="HTTP 503"):
        fonte_cemaden.buscar_medicoes(2346728, periodo)


def test_janela_da_coleta_cabe_na_consulta_da_uf(api: ApiFake) -> None:
    """A primeira coleta de cada estação (que pediria 2 dias) não vira consulta só dela."""
    janela = fonte().janela_maxima_da_coleta(2346728)
    assert janela <= cemaden._JANELA_DA_UF - cemaden._VALIDADE_DA_UF

    f = fonte(PINHEIROS, CIDADE_LIDER)
    for codigo in (2346728, 2346682):
        f.buscar_medicoes(codigo, Periodo(AGORA - janela, AGORA))

    assert len(api.ufs_consultadas()) == 1
    assert api.dados_consultados() == []


def test_primeiro_ciclo_de_coleta_gasta_uma_requisicao_por_uf(api: ApiFake) -> None:
    """Estações sem nenhuma leitura gravada: o ciclo inteiro sai de uma consulta de SP."""
    estacoes = EstacaoRepositorioMemoria()
    estacoes.salvar_varias([PINHEIROS, CIDADE_LIDER, SEM_CORRESPONDENTE])
    medicoes = MedicaoRepositorioMemoria()
    limite = LimiteContado()
    cemaden_fonte = FonteCemaden(
        "grupo@example.com", SENHA, estacoes, relogio=lambda: AGORA, limite=limite
    )
    roteada = FonteRoteada(cemaden_fonte, {ProvedorLeituras.CEMADEN: cemaden_fonte}, estacoes)
    monitorar = MonitorarEstacoes(medicoes, RegraRepositorioMemoria(), AlertaRepositorioMemoria())
    coletar = ColetarMedicoes(roteada, estacoes, medicoes, monitorar, relogio=lambda: AGORA)

    salvas = coletar.executar_todas()

    assert api.dados_consultados() == []
    assert len(api.ufs_consultadas()) == 1
    # Login, cadastro e a consulta de SP: nada por estação.
    assert limite.vezes == 3
    # As leituras de Pinheiros das últimas 5 h (a resposta gravada vai das 14:10 às 16:30).
    assert salvas == 4
