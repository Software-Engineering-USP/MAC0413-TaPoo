"""Descadastro dos avisos pelo link do email, sem login (#210).

`GET /notificacoes/descadastro?token=...` só confere o link e mostra um botão; o
descadastro acontece no `POST` desse botão. Assim, um antivírus de email que abre os
links sozinho não descadastra ninguém. O mesmo `POST` atende o botão "cancelar
inscrição" dos clientes de email (cabeçalho `List-Unsubscribe-Post`, RFC 8058).

São páginas para pessoas, não parte da API do frontend: ficam fora do OpenAPI. Sem
`DESCADASTRO_SEGREDO`, as rotas respondem 404.
"""

from html import escape
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse

from app.api.dependencias import Container
from app.aplicacao.erros import TokenInvalido
from app.aplicacao.preferencias import Descadastrar

router = APIRouter(prefix="/notificacoes", include_in_schema=False)

Token = Annotated[str, Query(min_length=1, max_length=512)]


def _descadastro(request: Request) -> Descadastrar:
    container: Container = request.app.state.container
    if container.descadastro is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    return container.descadastro


def _pagina(titulo: str, corpo: str, status_code: int = status.HTTP_200_OK) -> HTMLResponse:
    html = f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex">
  <title>{escape(titulo)} · AquaWatch</title>
  <style>
    body {{ font-family: Arial, sans-serif; background: #f1f5f9; color: #0f172a;
           margin: 0; padding: 2rem 1rem; }}
    main {{ max-width: 28rem; margin: 0 auto; background: white; border-radius: 1rem;
            padding: 1.5rem; box-shadow: 0 1px 6px rgb(15 23 42 / 0.12); }}
    h1 {{ font-size: 1.25rem; margin-top: 0; }}
    p {{ line-height: 1.5; }}
    button {{ background: #0369a1; color: white; border: 0; border-radius: 0.75rem;
              padding: 0.75rem 1rem; font-size: 1rem; font-weight: bold; cursor: pointer; }}
  </style>
</head>
<body><main><h1>{escape(titulo)}</h1>{corpo}</main></body>
</html>
"""
    return HTMLResponse(html, status_code=status_code)


def _link_invalido() -> HTMLResponse:
    return _pagina(
        "Link inválido",
        "<p>Este link de descadastro não é válido. Confira se ele foi copiado inteiro do "
        "email, ou desligue os avisos em Conta → Notificações no AquaWatch.</p>",
        status.HTTP_400_BAD_REQUEST,
    )


@router.get("/descadastro", response_class=HTMLResponse)
def confirmar_descadastro(request: Request, token: Token) -> HTMLResponse:
    descadastro = _descadastro(request)
    try:
        descadastro.conferir(token)
    except TokenInvalido:
        return _link_invalido()
    acao = f"descadastro?token={escape(token, quote=True)}"
    return _pagina(
        "Parar os avisos por email?",
        "<p>Você não vai mais receber avisos de alerta dos seus locais salvos por email. "
        "Dá para ligar de novo em Conta → Notificações no AquaWatch.</p>"
        f'<form method="post" action="{acao}">'
        '<button type="submit">Parar de receber avisos</button></form>',
    )


@router.post("/descadastro", response_class=HTMLResponse)
def descadastrar(request: Request, token: Token) -> HTMLResponse:
    descadastro = _descadastro(request)
    try:
        descadastro.executar(token)
    except TokenInvalido:
        return _link_invalido()
    return _pagina(
        "Pronto",
        "<p>Você não vai mais receber avisos por email. Para voltar a recebê-los, ative os "
        "avisos em Conta → Notificações no AquaWatch.</p>",
    )
