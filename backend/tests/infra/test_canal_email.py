from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.dominio.enums import CanalNotificacao, Severidade, TipoEstacao, TipoMudancaAlerta
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.local_salvo import Localizacao, LocalSalvo
from app.dominio.municipio import Municipio
from app.dominio.notificacao import Aviso, MudancaDeAlerta
from app.dominio.usuario import Usuario
from app.infra.notificacao import email as modulo
from app.infra.notificacao.email import (
    CanalEmail,
    EnviadorDeEmail,
    EnviadorSmtp,
    MensagemEmail,
    montar_email,
)
from app.infra.seguranca.tokens import TokensDeDescadastroHmac

QUANDO = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)  # 09:00 em Brasília
ESTACAO = Estacao(
    90000001,
    "Rio Tietê - São Paulo (exemplo)",
    TipoEstacao.FLUVIOMETRICA,
    Coordenada(-23.52, -46.63),
    Municipio("São Paulo", "SP"),
)


def _aviso(
    *rotulos: str,
    tipo: TipoMudancaAlerta = TipoMudancaAlerta.ABERTO,
    anterior: Severidade | None = None,
    nome: str = "Ana",
) -> Aviso:
    usuario = Usuario(nome, "ana@exemplo.com")
    locais = tuple(
        LocalSalvo(usuario.id, rotulo, Localizacao(Coordenada(-23.55, -46.63)))
        for rotulo in rotulos or ("Casa",)
    )
    mudanca = MudancaDeAlerta(
        tipo,
        uuid4(),
        ESTACAO.codigo,
        Severidade.EMERGENCIA,
        "Rio acima da cota de inundação (540 cm, limite 500 cm)",
        QUANDO,
        severidade_anterior=anterior,
    )
    return Aviso(usuario, mudanca, ESTACAO, locais)


def _montar(aviso: Aviso) -> MensagemEmail:
    return montar_email(
        aviso,
        link_descadastro="https://api.test/notificacoes/descadastro?token=abc",
        url_app="https://app.test",
        fonte_dos_dados="Agência Nacional de Águas (ANA)",
    )


def test_email_traz_local_severidade_estacao_horario_fonte_e_links() -> None:
    mensagem = _montar(_aviso())

    assert mensagem.destinatario == "ana@exemplo.com"
    assert mensagem.assunto == "AquaWatch: Emergência perto de Casa"
    texto = mensagem.texto
    assert "Olá, Ana." in texto
    assert "A estação Rio Tietê - São Paulo (exemplo) entrou em Emergência." in texto
    assert "em São Paulo (SP)" in texto
    assert "Rio acima da cota de inundação" in texto
    assert "- Casa: a 3,3 km da estação" in texto
    assert "10/01/2026 às 09:00 (horário de Brasília)" in texto
    assert "Fonte dos dados: Agência Nacional de Águas (ANA)." in texto
    assert "https://app.test/estacoes/90000001" in texto
    assert "não substitui os alertas oficiais da Defesa Civil" in texto
    assert "https://api.test/notificacoes/descadastro?token=abc" in texto
    assert mensagem.cabecalhos == {
        "List-Unsubscribe": "<https://api.test/notificacoes/descadastro?token=abc>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }
    assert 'href="https://app.test/estacoes/90000001"' in mensagem.html
    assert "Não quero mais receber estes avisos" in mensagem.html


def test_agravamento_e_varios_locais_no_assunto() -> None:
    mensagem = _montar(
        _aviso("Casa", "Trabalho", tipo=TipoMudancaAlerta.AGRAVADO, anterior=Severidade.ALERTA)
    )
    assert mensagem.assunto == "AquaWatch: alerta subiu para Emergência perto de Casa e mais 1"
    assert "subiu de Alerta para Emergência" in mensagem.texto
    assert "- Trabalho:" in mensagem.texto


def test_html_escapa_o_que_vem_da_pessoa() -> None:
    mensagem = _montar(_aviso("<b>Casa</b>", nome="Ana <script>"))
    assert "<script>" not in mensagem.html
    assert "&lt;b&gt;Casa&lt;/b&gt;" in mensagem.html
    assert "Ana &lt;script&gt;" in mensagem.html


class EnviadorEmMemoria(EnviadorDeEmail):
    def __init__(self) -> None:
        self.enviadas: list[MensagemEmail] = []

    def enviar(self, mensagem: MensagemEmail) -> None:
        self.enviadas.append(mensagem)


def test_canal_email_gera_link_de_descadastro_valido() -> None:
    tokens = TokensDeDescadastroHmac("s" * 40)
    enviador = EnviadorEmMemoria()
    canal = CanalEmail(
        enviador,
        tokens,
        url_app="https://app.test/",
        url_api="https://api.test/",
        fonte_dos_dados="dados simulados",
    )
    aviso = _aviso()

    canal.enviar(aviso)

    assert canal.canal is CanalNotificacao.EMAIL
    [mensagem] = enviador.enviadas
    prefixo = "https://api.test/notificacoes/descadastro?token="
    link = next(linha for linha in mensagem.texto.splitlines() if prefixo in linha)
    token = link.split("token=")[1]
    assert tokens.ler(token) == (aviso.usuario.id, CanalNotificacao.EMAIL)
    assert "https://app.test/estacoes/90000001" in mensagem.texto


class SmtpFalso:
    def __init__(self, *args, **kwargs) -> None:
        self.args = args
        self.kwargs = kwargs
        self.chamadas: list[str] = []
        self.mensagem = None
        SmtpFalso.ultimo = self

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        self.chamadas.append("quit")

    def starttls(self, context=None) -> None:
        self.chamadas.append("starttls")

    def login(self, usuario: str, senha: str) -> None:
        self.chamadas.append(f"login:{usuario}:{senha}")

    def send_message(self, mensagem) -> None:
        self.chamadas.append("send")
        self.mensagem = mensagem


@pytest.fixture
def smtp_falso(monkeypatch):
    monkeypatch.setattr(modulo.smtplib, "SMTP", SmtpFalso)
    monkeypatch.setattr(modulo.smtplib, "SMTP_SSL", SmtpFalso)
    return SmtpFalso


def test_smtp_com_starttls_e_login(smtp_falso) -> None:
    enviador = EnviadorSmtp("smtp.test", 587, "avisos@aquawatch.test", usuario="u", senha="p")
    enviador.enviar(_montar(_aviso()))

    smtp = smtp_falso.ultimo
    assert smtp.args == ("smtp.test", 587)
    assert smtp.chamadas == ["starttls", "login:u:p", "send", "quit"]
    email = smtp.mensagem
    assert email["From"] == "AquaWatch <avisos@aquawatch.test>"
    assert email["To"] == "ana@exemplo.com"
    assert email["Subject"] == "AquaWatch: Emergência perto de Casa"
    assert email["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert email["Message-ID"].endswith("@aquawatch.test>")
    assert email.is_multipart()
    assert {parte.get_content_type() for parte in email.iter_parts()} == {
        "text/plain",
        "text/html",
    }


def test_smtp_ssl_sem_login(smtp_falso) -> None:
    EnviadorSmtp("smtp.test", 465, "avisos@aquawatch.test", seguranca="ssl").enviar(
        _montar(_aviso())
    )
    smtp = smtp_falso.ultimo
    assert "context" in smtp.kwargs
    assert smtp.chamadas == ["send", "quit"]


def test_smtp_recusa_seguranca_desconhecida() -> None:
    for seguranca in ("tls", "nenhuma"):
        with pytest.raises(ValueError, match="starttls, ssl"):
            EnviadorSmtp("smtp.test", 25, "a@b.test", seguranca=seguranca)


def test_falha_no_starttls_fecha_a_conexao(smtp_falso, monkeypatch) -> None:
    def recusar(self, context=None) -> None:
        raise OSError("servidor sem STARTTLS")

    monkeypatch.setattr(smtp_falso, "starttls", recusar)
    monkeypatch.setattr(
        smtp_falso, "close", lambda self: self.chamadas.append("close"), raising=False
    )
    enviador = EnviadorSmtp("smtp.test", 587, "a@b.test")
    mensagem = _montar(_aviso())
    with pytest.raises(OSError, match="sem STARTTLS"):
        enviador.enviar(mensagem)
    assert smtp_falso.ultimo.chamadas == ["close"]
