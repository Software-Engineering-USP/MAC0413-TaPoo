"""`HasherDeSenha` com argon2id, o algoritmo recomendado pela OWASP para senhas."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.aplicacao.portas import HasherDeSenha


class HasherArgon2(HasherDeSenha):
    """Usa os parâmetros padrão do `argon2-cffi` (RFC 9106, perfil de baixa memória).

    Os testes passam parâmetros mínimos para rodar rápido; um hash gerado com eles é
    marcado por `precisa_atualizar` quando a aplicação usa os parâmetros padrão.
    """

    def __init__(self, hasher: PasswordHasher | None = None) -> None:
        self._hasher = hasher or PasswordHasher()

    @classmethod
    def rapido_para_testes(cls) -> "HasherArgon2":
        return cls(PasswordHasher(time_cost=1, memory_cost=8, parallelism=1))

    def gerar(self, senha: str) -> str:
        return self._hasher.hash(senha)

    def verificar(self, senha_hash: str, senha: str) -> bool:
        try:
            return self._hasher.verify(senha_hash, senha)
        except (VerificationError, InvalidHashError):
            return False

    def precisa_atualizar(self, senha_hash: str) -> bool:
        try:
            return self._hasher.check_needs_rehash(senha_hash)
        except InvalidHashError:
            return True
