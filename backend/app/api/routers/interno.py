"""Rotas de operação, fora do uso normal da API (issue #209).

No plano gratuito do Render, o serviço dorme sem tráfego e o agendador dorme junto. Um
cron externo chama `POST /interno/ciclo` a cada intervalo de coleta: a chamada acorda o
serviço e roda um ciclo (coleta, alertas e avisos). A rota exige o segredo `CICLO_TOKEN`
e não existe (404) quando ele não está configurado.
"""

import logging
import secrets
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.dependencias import Container, executar_ciclo
from app.api.schemas import CicloOut
from app.aplicacao.erros import NaoAutenticado

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/interno", tags=["infra"])

_bearer = HTTPBearer(auto_error=False, description="Valor de `CICLO_TOKEN`.")


def exigir_token_do_ciclo(
    request: Request,
    credenciais: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> None:
    esperado: str | None = request.app.state.token_do_ciclo
    if esperado is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    enviado = credenciais.credentials if credenciais is not None else ""
    # Comparação em tempo constante: o tempo da resposta não revela o token aos poucos.
    if not secrets.compare_digest(enviado.encode(), esperado.encode()):
        raise NaoAutenticado("token do ciclo inválido")


def _rodar_ciclo(container: Container) -> None:
    try:
        resultado = executar_ciclo(container, esperar=False)
    except Exception:
        logger.exception("Falha no ciclo pedido por /interno/ciclo.")
        return
    if resultado is None:
        logger.info("Ciclo pedido por /interno/ciclo ignorado: outro ciclo está rodando.")
    else:
        logger.info("Ciclo pedido por /interno/ciclo concluído: %s", resultado)


@router.post(
    "/ciclo",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(exigir_token_do_ciclo)],
)
def pedir_ciclo(request: Request, tarefas: BackgroundTasks) -> CicloOut:
    """Agenda um ciclo de coleta e avisos e responde na hora, sem esperar o ciclo.

    `Authorization: Bearer <CICLO_TOKEN>`. 401 com outro token; 404 sem `CICLO_TOKEN`.
    """
    container: Container = request.app.state.container
    if container.trava_do_ciclo.locked():
        return CicloOut(ciclo="em_andamento")
    tarefas.add_task(_rodar_ciclo, container)
    return CicloOut(ciclo="agendado")
