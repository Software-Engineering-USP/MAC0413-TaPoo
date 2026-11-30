"""Cadastro, login e sessões (issue #202; docs/decisoes.md, decisão 6).

O token de sessão é um valor aleatório opaco. O cliente o manda no cabeçalho
`Authorization: Bearer <token>`; o banco guarda só o SHA-256 dele. Como o token tem 256
bits de entropia, um hash rápido basta: não há dicionário para atacar, ao contrário das
senhas, que usam o `HasherDeSenha` (lento e salgado).
"""

import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.aplicacao.erros import (
    ContaSuspensa,
    CredenciaisInvalidas,
    EmailJaCadastrado,
    SessaoInvalida,
)
from app.aplicacao.portas import (
    CredencialRepositorio,
    HasherDeSenha,
    SessaoRepositorio,
    UsuarioRepositorio,
)
from app.dominio.sessao import Sessao, exigir_senha_valida
from app.dominio.tempo import agora_utc
from app.dominio.usuario import Usuario

DURACAO_PADRAO_SESSAO = timedelta(days=30)
BYTES_DO_TOKEN = 32


def hash_do_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class SessaoAberta:
    """O que o login devolve. É a única vez que o token aparece em texto."""

    usuario: Usuario
    token: str
    expira_em: datetime


class Autenticacao:
    def __init__(
        self,
        usuarios: UsuarioRepositorio,
        credenciais: CredencialRepositorio,
        sessoes: SessaoRepositorio,
        hasher: HasherDeSenha,
        *,
        duracao_sessao: timedelta = DURACAO_PADRAO_SESSAO,
        relogio: Callable[[], datetime] = agora_utc,
    ) -> None:
        if duracao_sessao <= timedelta(0):
            raise ValueError("a duração da sessão precisa ser positiva")
        self._usuarios = usuarios
        self._credenciais = credenciais
        self._sessoes = sessoes
        self._hasher = hasher
        self._duracao = duracao_sessao
        self._relogio = relogio
        self._hash_falso: str | None = None

    def cadastrar(self, nome: str, email: str, senha: str) -> SessaoAberta:
        exigir_senha_valida(senha)
        usuario = Usuario(nome, email, criado_em=self._relogio())
        if self._usuarios.por_email(usuario.email) is not None:
            raise EmailJaCadastrado(usuario.email)
        # O hash vem antes de gravar, e a conta e a credencial são gravadas juntas: uma
        # falha em qualquer etapa não deixa uma conta sem senha, que travaria o email.
        senha_hash = self._hasher.gerar(senha)
        self._credenciais.cadastrar(usuario, senha_hash)
        return self._abrir_sessao(usuario)

    def entrar(self, email: str, senha: str) -> SessaoAberta:
        usuario = self._usuarios.por_email(email)
        senha_hash = None if usuario is None else self._credenciais.hash_da_senha(usuario.id)
        if usuario is None or senha_hash is None:
            # Confere a senha mesmo assim, para o login levar o mesmo tempo nos dois casos
            # e não revelar quais emails têm conta.
            self._hasher.verificar(self._hash_sem_conta(), senha)
            raise CredenciaisInvalidas()
        if not self._hasher.verificar(senha_hash, senha):
            raise CredenciaisInvalidas()
        # Só depois da senha certa: quem não sabe a senha não descobre que a conta existe.
        if not usuario.ativo:
            raise ContaSuspensa()
        if self._hasher.precisa_atualizar(senha_hash):
            self._credenciais.salvar(usuario.id, self._hasher.gerar(senha))
        return self._abrir_sessao(usuario)

    def usuario_da_sessao(self, token: str) -> Usuario:
        sessao = self._sessoes.por_token_hash(hash_do_token(token))
        if sessao is None:
            raise SessaoInvalida()
        if sessao.expirada(self._relogio()):
            self._sessoes.remover(sessao.id)
            raise SessaoInvalida()
        usuario = self._usuarios.por_id(sessao.usuario_id)
        if usuario is None:
            raise SessaoInvalida()
        if not usuario.ativo:
            raise ContaSuspensa()
        return usuario

    def sair(self, token: str) -> None:
        """Encerra a sessão do token. Um token desconhecido não é erro: já está fora."""
        sessao = self._sessoes.por_token_hash(hash_do_token(token))
        if sessao is not None:
            self._sessoes.remover(sessao.id)

    def limpar_sessoes_expiradas(self) -> int:
        return self._sessoes.remover_expiradas(self._relogio())

    def _hash_sem_conta(self) -> str:
        if self._hash_falso is None:
            self._hash_falso = self._hasher.gerar(secrets.token_urlsafe(16))
        return self._hash_falso

    def _abrir_sessao(self, usuario: Usuario) -> SessaoAberta:
        token = secrets.token_urlsafe(BYTES_DO_TOKEN)
        agora = self._relogio()
        sessao = Sessao(usuario.id, hash_do_token(token), agora, agora + self._duracao)
        self._sessoes.salvar(sessao)
        return SessaoAberta(usuario, token, sessao.expira_em)
