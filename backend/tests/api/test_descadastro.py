"""Do alerta ao descadastro: o email sai pelo canal e o link dele desliga os avisos (#210)."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.api.dependencias import (
    FONTES_DOS_DADOS,
    criar_canais,
    criar_repositorios,
    executar_ciclo,
    montar_container,
)
from app.configuracao import ConfigEmail
from app.dominio.enums import CanalNotificacao, OrigemDados, Severidade
from app.dominio.local_salvo import Localizacao, LocalSalvo
from app.dominio.preferencia import PreferenciaDeNotificacao
from app.dominio.usuario import Usuario
from app.infra.fontes.fake import CODIGO_ESTACAO_TIETE, FonteFake
from app.infra.notificacao.email import CanalEmail, EnviadorDeEmail, MensagemEmail
from app.infra.notificacao.log import CanalDeLog
from app.infra.seguranca.tokens import TokensDeDescadastroHmac
from app.main import create_app

AGORA = datetime(2026, 1, 10, 12, tzinfo=UTC)
EMAIL = CanalNotificacao.EMAIL


class FonteSemCarga(FonteFake):
    carregar_na_inicializacao = False


class EnviadorEmMemoria(EnviadorDeEmail):
    def __init__(self) -> None:
        self.enviadas: list[MensagemEmail] = []

    def enviar(self, mensagem: MensagemEmail) -> None:
        self.enviadas.append(mensagem)


def _cenario():
    fonte = FonteSemCarga(AGORA)
    repos = criar_repositorios("memoria", regras=fonte.regras_iniciais())
    tokens = TokensDeDescadastroHmac("s" * 40)
    enviador = EnviadorEmMemoria()
    canal = CanalEmail(
        enviador,
        tokens,
        url_app="https://app.test",
        url_api="http://testserver",
        fonte_dos_dados=FONTES_DOS_DADOS[OrigemDados.SIMULADO],
    )
    container = montar_container(
        fonte,
        relogio=lambda: AGORA,
        repositorios=repos,
        canais=[canal],
        tokens_descadastro=tokens,
    )
    container.sincronizar.executar()
    tiete = container.consulta.estacao(CODIGO_ESTACAO_TIETE)
    ana = Usuario("Ana", "ana@exemplo.com", criado_em=AGORA - timedelta(days=1))
    repos.usuarios.salvar(ana)
    repos.preferencias.salvar(
        PreferenciaDeNotificacao(ana.id, ativa=True, severidade_minima=Severidade.ATENCAO)
    )
    repos.locais.salvar(LocalSalvo(ana.id, "Casa", Localizacao(tiete.coordenada), raio_km=5))
    return container, repos, enviador, ana


def _link(mensagem: MensagemEmail) -> str:
    return mensagem.cabecalhos["List-Unsubscribe"].strip("<>").removeprefix("http://testserver")


def test_alerta_gera_email_e_o_link_dele_desliga_os_avisos() -> None:
    container, repos, enviador, ana = _cenario()
    executar_ciclo(container)

    [mensagem] = enviador.enviadas
    assert mensagem.destinatario == "ana@exemplo.com"
    assert "Casa" in mensagem.assunto
    assert "dados simulados de demonstração" in mensagem.texto

    app = create_app(lambda: container, intervalo=lambda: None)
    with TestClient(app) as client:
        link = _link(mensagem)
        pagina = client.get(link)
        assert pagina.status_code == 200
        assert "Parar de receber avisos" in pagina.text
        assert repos.preferencias.do_canal(ana.id, EMAIL).ativa  # abrir não descadastra

        # O formulário da página envia para o mesmo link.
        resposta = client.post(link)
        assert resposta.status_code == 200
        assert "não vai mais receber avisos" in resposta.text
        assert not repos.preferencias.do_canal(ana.id, EMAIL).ativa

        # Clique de "cancelar inscrição" do cliente de email (RFC 8058).
        assert client.post(link, data={"List-Unsubscribe": "One-Click"}).status_code == 200


def test_link_invalido_e_rota_fora_do_openapi() -> None:
    container, *_ = _cenario()
    with TestClient(create_app(lambda: container, intervalo=lambda: None)) as client:
        for metodo in (client.get, client.post):
            resposta = metodo("/notificacoes/descadastro", params={"token": "x.y"})
            assert resposta.status_code == 400
            assert "Link inválido" in resposta.text
        assert client.get("/notificacoes/descadastro").status_code == 422
        assert "/notificacoes/descadastro" not in client.get("/openapi.json").json()["paths"]


def test_sem_segredo_o_descadastro_nao_existe(monkeypatch) -> None:
    monkeypatch.delenv("DESCADASTRO_SEGREDO", raising=False)
    monkeypatch.setattr("app.configuracao._carregar_env_local", lambda: None)
    container = montar_container(FonteSemCarga(AGORA), relogio=lambda: AGORA)
    assert container.descadastro is None
    with TestClient(create_app(lambda: container, intervalo=lambda: None)) as client:
        assert client.get("/notificacoes/descadastro", params={"token": "a.b"}).status_code == 404
        assert client.post("/notificacoes/descadastro", params={"token": "a.b"}).status_code == 404


def test_segredo_no_ambiente_liga_o_descadastro(monkeypatch) -> None:
    monkeypatch.setattr("app.configuracao._carregar_env_local", lambda: None)
    monkeypatch.setenv("DESCADASTRO_SEGREDO", "s" * 40)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("CANAL_EMAIL", raising=False)
    container = montar_container(FonteSemCarga(AGORA), relogio=lambda: AGORA)
    assert container.descadastro is not None


def test_canais_por_configuracao() -> None:
    assert [type(c) for c in criar_canais(OrigemDados.REAL, None)] == [CanalDeLog]
    config = ConfigEmail(
        host="smtp.test",
        porta=587,
        remetente="avisos@aquawatch.test",
        usuario=None,
        senha=None,
        seguranca="starttls",
        url_app="https://app.test",
        url_api="https://api.test",
        segredo_descadastro="s" * 40,
    )
    [canal] = criar_canais(OrigemDados.REAL, config)
    assert isinstance(canal, CanalEmail)
    assert canal._fonte_dos_dados.startswith("Agência Nacional de Águas")
