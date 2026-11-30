"""Tokens de descadastro assinados com HMAC-SHA256 (#210).

O token é `<dados>.<assinatura>`, os dois em base64 url-safe: `dados` traz o id do
usuário e o canal, e a assinatura é o HMAC desses dados com o segredo do servidor
(`DESCADASTRO_SEGREDO`). Sem o segredo, não dá para forjar o link de outra pessoa nem
trocar o canal. O token não expira: um link de descadastro antigo precisa continuar
funcionando. Trocar o segredo invalida todos os links já enviados.
"""

import base64
import hashlib
import hmac
from uuid import UUID

from app.aplicacao.erros import TokenInvalido
from app.aplicacao.portas import TokensDeDescadastro
from app.dominio.enums import CanalNotificacao

# Distingue estes tokens de outros que um dia usem o mesmo segredo.
_PROPOSITO = b"tapoo:descadastro:v1:"


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode("ascii")


def _de_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


class TokensDeDescadastroHmac(TokensDeDescadastro):
    def __init__(self, segredo: str) -> None:
        if not segredo:
            raise ValueError("o segredo dos links de descadastro não pode ser vazio")
        self._segredo = segredo.encode()

    def gerar(self, usuario_id: UUID, canal: CanalNotificacao) -> str:
        dados = f"{usuario_id.hex}.{canal.value}".encode()
        return f"{_b64(dados)}.{_b64(self._assinar(dados))}"

    def ler(self, token: str) -> tuple[UUID, CanalNotificacao]:
        try:
            dados_b64, assinatura_b64 = token.split(".")
            dados = _de_b64(dados_b64)
            assinatura = _de_b64(assinatura_b64)
        except ValueError as erro:  # partes faltando ou base64 inválido
            raise TokenInvalido() from erro
        # Comparação em tempo constante, antes de interpretar os dados.
        if not hmac.compare_digest(assinatura, self._assinar(dados)):
            raise TokenInvalido()
        try:
            usuario_hex, canal = dados.decode().split(".")
            return UUID(hex=usuario_hex), CanalNotificacao(canal)
        except ValueError as erro:
            raise TokenInvalido() from erro

    def _assinar(self, dados: bytes) -> bytes:
        return hmac.new(self._segredo, _PROPOSITO + dados, hashlib.sha256).digest()
