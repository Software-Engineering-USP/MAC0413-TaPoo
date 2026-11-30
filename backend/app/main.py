import os
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.dependencias import Container, carga_inicial, criar_agendador, montar_container
from app.api.erros import registrar_handlers
from app.api.routers import alertas, auth, estacoes, interno, me, municipios, notificacoes
from app.configuracao import intervalo_coleta, token_do_ciclo

# Front servido pelo compose (3000) e pelo `npm run dev` do Vite (5173).
ORIGENS_CORS_PADRAO = ("http://localhost:3000", "http://localhost:5173")
METODOS_CORS = ("GET", "POST", "PUT", "PATCH", "DELETE")


def origens_cors() -> list[str]:
    """Origens com acesso à API, de `CORS_ORIGENS` (separadas por vírgula)."""
    valor = os.getenv("CORS_ORIGENS")
    if valor is None:
        return list(ORIGENS_CORS_PADRAO)
    return [origem.strip().rstrip("/") for origem in valor.split(",") if origem.strip()]


def health() -> dict[str, str]:
    return {"status": "ok"}


def metadados(request: Request) -> dict[str, str]:
    """Metadados da fonte ativa para distinguir dados reais de demonstração."""
    return {"origem_dados": request.app.state.container.origem_dados}


def create_app(
    fabrica: Callable[[], Container] = montar_container,
    intervalo: Callable[[], timedelta | None] = intervalo_coleta,
    origens: Sequence[str] | None = None,
    token_ciclo: Callable[[], str | None] = token_do_ciclo,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container = fabrica()
        carga_inicial(container)
        app.state.container = container
        app.state.token_do_ciclo = token_ciclo()
        periodo = intervalo()
        app.state.agendador = criar_agendador(container, periodo) if periodo else None
        if app.state.agendador is not None:
            app.state.agendador.iniciar()
        try:
            yield
        finally:
            if app.state.agendador is not None:
                await app.state.agendador.parar()

    app = FastAPI(title="TaPoo API", version="0.1.0", lifespan=lifespan)
    # Sem cookies: a sessão vai no cabeçalho `Authorization` (docs/decisoes.md, decisão 6),
    # então não há `allow_credentials`. O front e a API ficam em sites diferentes.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(origens) if origens is not None else origens_cors(),
        allow_methods=list(METODOS_CORS),
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_api_route("/health", health, methods=["GET"], tags=["infra"])
    app.add_api_route("/metadados", metadados, methods=["GET"], tags=["infra"])
    registrar_handlers(app)
    app.include_router(estacoes.router)
    app.include_router(alertas.router)
    app.include_router(municipios.router)
    app.include_router(auth.router)
    app.include_router(me.router)
    app.include_router(interno.router)
    app.include_router(notificacoes.router)
    return app


app = create_app()
