"""Hasher de senha rápido para os testes.

Os parâmetros mínimos do argon2 deixam cada hash em microssegundos. Ficam aqui, e não em
`app/`, porque não servem para guardar senhas de verdade.
"""

from argon2 import PasswordHasher

from app.infra.seguranca.argon2 import HasherArgon2


def hasher_rapido() -> HasherArgon2:
    return HasherArgon2(PasswordHasher(time_cost=1, memory_cost=8, parallelism=1))
