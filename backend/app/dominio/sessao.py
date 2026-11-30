"""Sessão de login (docs/decisoes.md, decisão 6).

A sessão guarda só o hash do token: quem tem acesso ao banco não consegue usar as sessões
guardadas. O token em si é entregue uma única vez, no login.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from app.dominio.erros import DadoInvalido
from app.dominio.tempo import exigir_utc

TAMANHO_MINIMO_SENHA = 8
# O argon2 aceita senhas longas, mas sem limite um corpo enorme vira trabalho de CPU.
TAMANHO_MAXIMO_SENHA = 128


def exigir_senha_valida(senha: str) -> str:
    """Rejeita senhas curtas, longas demais ou feitas só de espaços."""
    if not senha.strip():
        raise DadoInvalido("a senha não pode ser vazia")
    if len(senha) < TAMANHO_MINIMO_SENHA:
        raise DadoInvalido(f"a senha precisa ter pelo menos {TAMANHO_MINIMO_SENHA} caracteres")
    if len(senha) > TAMANHO_MAXIMO_SENHA:
        raise DadoInvalido(f"a senha passa de {TAMANHO_MAXIMO_SENHA} caracteres")
    return senha


@dataclass(slots=True)
class Sessao:
    usuario_id: UUID
    token_hash: str
    criada_em: datetime
    expira_em: datetime
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if not self.token_hash:
            raise DadoInvalido("hash do token não pode ser vazio")
        self.criada_em = exigir_utc(self.criada_em, "criada_em")
        self.expira_em = exigir_utc(self.expira_em, "expira_em")
        if self.expira_em <= self.criada_em:
            raise DadoInvalido("a sessão precisa expirar depois de ser criada")

    def expirada(self, agora: datetime) -> bool:
        return exigir_utc(agora, "agora") >= self.expira_em
