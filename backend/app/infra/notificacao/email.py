"""Canal de email dos avisos de alerta (#210).

`CanalEmail` adapta a porta `CanalDeNotificacao`: monta a mensagem (`montar_email`) e a
entrega por um `EnviadorDeEmail`. O `EnviadorSmtp` fala SMTP com qualquer provedor
(Gmail, Brevo, Mailgun, SES...); os testes usam um enviador em memória.

Cada email traz um link de descadastro assinado e os cabeçalhos `List-Unsubscribe` e
`List-Unsubscribe-Post` (RFC 8058), que os clientes de email usam para o botão
"cancelar inscrição" com um clique.
"""

import smtplib
import ssl
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from html import escape
from urllib.parse import quote
from zoneinfo import ZoneInfo

from app.aplicacao.portas import CanalDeNotificacao, TokensDeDescadastro
from app.dominio.enums import CanalNotificacao, TipoMudancaAlerta
from app.dominio.notificacao import Aviso

NOME_DO_APP = "AquaWatch"
FUSO_DO_BRASIL = ZoneInfo("America/Sao_Paulo")
AVISO_DEFESA_CIVIL = (
    "Este aviso é informativo e não substitui os alertas oficiais da Defesa Civil. "
    "Em emergência, ligue 199 (Defesa Civil) ou 193 (Corpo de Bombeiros)."
)


@dataclass(frozen=True, slots=True)
class MensagemEmail:
    destinatario: str
    assunto: str
    texto: str
    html: str
    cabecalhos: dict[str, str] = field(default_factory=dict)


class EnviadorDeEmail(ABC):
    @abstractmethod
    def enviar(self, mensagem: MensagemEmail) -> None:
        """Entrega a mensagem ou lança uma exceção."""


SEGURANCAS_SMTP = ("starttls", "ssl")


class EnviadorSmtp(EnviadorDeEmail):
    """Envia por SMTP, sempre com TLS: `starttls` (porta 587) ou `ssl` (465).

    Não há modo sem criptografia: o email leva o endereço da pessoa e o link de
    descadastro, e a senha do SMTP iria em texto puro. Para testar sem provedor, os
    avisos ficam no log (`CANAL_EMAIL=log`, o padrão sem `SMTP_HOST`).
    """

    def __init__(
        self,
        host: str,
        porta: int,
        remetente: str,
        *,
        usuario: str | None = None,
        senha: str | None = None,
        seguranca: str = "starttls",
        nome_remetente: str = NOME_DO_APP,
        timeout: float = 20,
    ) -> None:
        if seguranca not in SEGURANCAS_SMTP:
            raise ValueError(f"segurança SMTP precisa ser uma de: {', '.join(SEGURANCAS_SMTP)}")
        self._host = host
        self._porta = porta
        self._remetente = remetente
        self._usuario = usuario
        self._senha = senha
        self._seguranca = seguranca
        self._nome_remetente = nome_remetente
        self._timeout = timeout

    def enviar(self, mensagem: MensagemEmail) -> None:
        email = EmailMessage()
        email["From"] = formataddr((self._nome_remetente, self._remetente))
        email["To"] = mensagem.destinatario
        email["Subject"] = mensagem.assunto
        email["Message-ID"] = make_msgid(domain=self._remetente.rpartition("@")[2] or None)
        for nome, valor in mensagem.cabecalhos.items():
            email[nome] = valor
        email.set_content(mensagem.texto)
        email.add_alternative(mensagem.html, subtype="html")

        with self._conectar() as smtp:
            if self._usuario:
                smtp.login(self._usuario, self._senha or "")
            smtp.send_message(email)

    def _conectar(self) -> smtplib.SMTP:
        """Conexão já protegida por TLS, com o certificado do servidor verificado."""
        contexto = ssl.create_default_context()
        if self._seguranca == "ssl":
            return smtplib.SMTP_SSL(
                self._host, self._porta, timeout=self._timeout, context=contexto
            )
        smtp = smtplib.SMTP(self._host, self._porta, timeout=self._timeout)
        try:
            smtp.starttls(context=contexto)
        except Exception:
            smtp.close()
            raise
        return smtp


class CanalEmail(CanalDeNotificacao):
    def __init__(
        self,
        enviador: EnviadorDeEmail,
        tokens: TokensDeDescadastro,
        *,
        url_app: str,
        url_api: str,
        fonte_dos_dados: str,
    ) -> None:
        self._enviador = enviador
        self._tokens = tokens
        self._url_app = url_app.rstrip("/")
        self._url_api = url_api.rstrip("/")
        self._fonte_dos_dados = fonte_dos_dados

    @property
    def canal(self) -> CanalNotificacao:
        return CanalNotificacao.EMAIL

    def enviar(self, aviso: Aviso) -> None:
        token = self._tokens.gerar(aviso.usuario.id, CanalNotificacao.EMAIL)
        link = f"{self._url_api}/notificacoes/descadastro?token={quote(token)}"
        self._enviador.enviar(
            montar_email(
                aviso,
                link_descadastro=link,
                url_app=self._url_app,
                fonte_dos_dados=self._fonte_dos_dados,
            )
        )


def montar_email(
    aviso: Aviso,
    *,
    link_descadastro: str,
    url_app: str,
    fonte_dos_dados: str,
    fuso: ZoneInfo = FUSO_DO_BRASIL,
) -> MensagemEmail:
    """O aviso em texto e em HTML: locais, severidade, estação, horário, fonte e links."""
    mudanca, estacao = aviso.mudanca, aviso.estacao
    severidade = mudanca.severidade.rotulo
    locais = [local.rotulo for local in aviso.locais]
    onde = locais[0] if len(locais) == 1 else f"{locais[0]} e mais {len(locais) - 1}"
    agravou = mudanca.tipo is TipoMudancaAlerta.AGRAVADO and mudanca.severidade_anterior
    if agravou:
        assunto = f"{NOME_DO_APP}: alerta subiu para {severidade} perto de {onde}"
        abertura = (
            f"O alerta da estação {estacao.nome} subiu de "
            f"{mudanca.severidade_anterior.rotulo} para {severidade}."
        )
    else:
        assunto = f"{NOME_DO_APP}: {severidade} perto de {onde}"
        abertura = f"A estação {estacao.nome} entrou em {severidade}."
    municipio = f"{estacao.municipio.nome} ({estacao.municipio.uf})"
    quando = _formatar(mudanca.ocorrida_em, fuso)
    url_estacao = f"{url_app}/estacoes/{estacao.codigo}"
    linhas_locais = [
        f"{local.rotulo}: a {_km(local.localizacao.coordenada.distancia_km(estacao.coordenada))}"
        " da estação"
        for local in aviso.locais
    ]

    texto = "\n".join(
        [
            f"Olá, {aviso.usuario.nome}.",
            "",
            abertura,
            f"Estação: {estacao.nome}, em {municipio}.",
            f"Situação: {mudanca.mensagem}",
            "",
            "Seus locais salvos perto dela:",
            *(f"- {linha}" for linha in linhas_locais),
            "",
            f"Situação avaliada em {quando} (horário de Brasília).",
            f"Fonte dos dados: {fonte_dos_dados}.",
            f"Ver a estação no {NOME_DO_APP}: {url_estacao}",
            "",
            AVISO_DEFESA_CIVIL,
            "",
            "Você recebeu este email porque ativou os avisos por email na sua conta.",
            f"Para não receber mais: {link_descadastro}",
        ]
    )
    itens = "".join(f"<li>{escape(linha)}</li>" for linha in linhas_locais)
    html = f"""<!doctype html>
<html lang="pt-BR">
<body style="font-family: Arial, sans-serif; color: #0f172a; line-height: 1.5;">
  <p>Olá, {escape(aviso.usuario.nome)}.</p>
  <p><strong>{escape(abertura)}</strong></p>
  <p>Estação: {escape(estacao.nome)}, em {escape(municipio)}.<br>
     Situação: {escape(mudanca.mensagem)}</p>
  <p>Seus locais salvos perto dela:</p>
  <ul>{itens}</ul>
  <p>Situação avaliada em {escape(quando)} (horário de Brasília).<br>
     Fonte dos dados: {escape(fonte_dos_dados)}.</p>
  <p><a href="{escape(url_estacao)}">Ver a estação no {NOME_DO_APP}</a></p>
  <p style="color: #b91c1c;">{escape(AVISO_DEFESA_CIVIL)}</p>
  <p style="font-size: 12px; color: #64748b;">
    Você recebeu este email porque ativou os avisos por email na sua conta.
    <a href="{escape(link_descadastro)}">Não quero mais receber estes avisos</a>.
  </p>
</body>
</html>
"""
    return MensagemEmail(
        destinatario=aviso.usuario.email,
        assunto=assunto,
        texto=texto,
        html=html,
        cabecalhos={
            "List-Unsubscribe": f"<{link_descadastro}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        },
    )


def _formatar(instante: datetime, fuso: ZoneInfo) -> str:
    local = instante.astimezone(fuso)
    return local.strftime("%d/%m/%Y às %H:%M")


def _km(distancia: float) -> str:
    return f"{distancia:.1f}".replace(".", ",") + " km"
