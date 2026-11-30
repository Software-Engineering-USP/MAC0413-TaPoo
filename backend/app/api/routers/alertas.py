from typing import Annotated

from fastapi import APIRouter, Query

from app.api.dependencias import Consulta
from app.api.schemas import AlertaOut

router = APIRouter(prefix="/alertas", tags=["alertas"])


@router.get("")
def alertas_ativos(
    consulta: Consulta,
    uf: Annotated[
        str | None,
        Query(
            min_length=2,
            max_length=2,
            description="Só os alertas das estações desta UF (ex.: SP).",
        ),
    ] = None,
) -> list[AlertaOut]:
    """Alertas ativos, do mais grave para o menos grave."""
    return [AlertaOut.de(a) for a in consulta.alertas_ativos(uf)]
