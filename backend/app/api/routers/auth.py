"""Cadastro, login e sessão (issue #202).

O mapa continua público: só estas rotas e as que usam `UsuarioAtual` pedem uma conta.
"""

from fastapi import APIRouter, Response, status

from app.api.dependencias import Autenticar, TokenAtual, UsuarioAtual
from app.api.schemas import CadastroIn, LoginIn, SessaoOut, UsuarioOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/cadastro", status_code=status.HTTP_201_CREATED)
def cadastrar(dados: CadastroIn, autenticacao: Autenticar) -> SessaoOut:
    """Cria a conta e já abre uma sessão. 409 se o email já tem conta."""
    return SessaoOut.de(autenticacao.cadastrar(dados.nome, dados.email, dados.senha))


@router.post("/login")
def entrar(dados: LoginIn, autenticacao: Autenticar) -> SessaoOut:
    """Abre uma sessão. 401 para email ou senha errados, sem dizer qual; 403 se suspensa."""
    return SessaoOut.de(autenticacao.entrar(dados.email, dados.senha))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def sair(token: TokenAtual, autenticacao: Autenticar) -> Response:
    """Encerra a sessão do token enviado. O token deixa de valer na hora."""
    autenticacao.sair(token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me")
def eu(usuario: UsuarioAtual) -> UsuarioOut:
    """Dono da sessão. 401 sem sessão válida."""
    return UsuarioOut.de(usuario)
