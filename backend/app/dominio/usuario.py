"""Entidade Usuario (docs/class-diagrams.md, diagrama 2).

O usuário só consulta dados: não envia relatos nem altera informações de risco. A senha e
a sessão ficam fora desta entidade e são tratadas pela autenticação (#202).
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from app.dominio.enums import StatusUsuario
from app.dominio.erros import DadoInvalido
from app.dominio.tempo import agora_utc, exigir_utc

TAMANHO_MAXIMO_NOME = 100
# RFC 5321: o endereço inteiro cabe em 254 caracteres.
TAMANHO_MAXIMO_EMAIL = 254
# Validação deliberadamente simples: quem confirma o endereço é o envio de email.
_FORMATO_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalizar_email(email: str) -> str:
    """Remove espaços nas pontas e põe em minúsculas, para comparar endereços."""
    return email.strip().casefold()


@dataclass(slots=True)
class Usuario:
    nome: str
    email: str
    id: UUID = field(default_factory=uuid4)
    criado_em: datetime = field(default_factory=agora_utc)
    status: StatusUsuario = StatusUsuario.ATIVO

    def __post_init__(self) -> None:
        self.nome = " ".join(self.nome.split())
        if not self.nome:
            raise DadoInvalido("nome do usuário não pode ser vazio")
        if len(self.nome) > TAMANHO_MAXIMO_NOME:
            raise DadoInvalido(f"nome do usuário passa de {TAMANHO_MAXIMO_NOME} caracteres")
        self.email = normalizar_email(self.email)
        if len(self.email) > TAMANHO_MAXIMO_EMAIL or not _FORMATO_EMAIL.match(self.email):
            raise DadoInvalido(f"email inválido: {self.email!r}")
        self.criado_em = exigir_utc(self.criado_em, "criado_em")

    @property
    def ativo(self) -> bool:
        return self.status is StatusUsuario.ATIVO

    def suspender(self) -> None:
        self.status = StatusUsuario.SUSPENSO

    def reativar(self) -> None:
        self.status = StatusUsuario.ATIVO
