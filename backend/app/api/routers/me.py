"""Dados da pessoa autenticada: locais salvos (#203) e preferências de notificação (#208).

Todas as rotas exigem `Authorization: Bearer <token>`. Um local de outra conta responde
404, como um id que não existe.
"""

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path, Response, status

from app.api.dependencias import LocaisSalvos, Preferencias, Sincronizar, UsuarioAtual
from app.api.schemas import (
    LocalSalvoIn,
    LocalSalvoOut,
    LocalSalvoPatch,
    PreferenciaIn,
    PreferenciaOut,
)
from app.aplicacao.filtros import FiltroEstacoes
from app.aplicacao.locais_salvos import MANTER
from app.dominio.enums import CanalNotificacao
from app.dominio.erros import FonteIndisponivel
from app.dominio.geografia import ufs_na_regiao
from app.dominio.local_salvo import LocalSalvo

router = APIRouter(prefix="/me", tags=["minha conta"])
logger = logging.getLogger(__name__)

LocalId = Annotated[UUID, Path(description="`id` do local salvo.")]


def _com_situacao(
    locais: list[LocalSalvo], servico: LocaisSalvos, sincronizar: Sincronizar
) -> list[LocalSalvoOut]:
    # Como em /estacoes/proximas: a carga inicial pode ter sido adiada (fonte ANA).
    ufs = sorted(
        {
            uf
            for local in locais
            for uf in ufs_na_regiao(local.localizacao.coordenada, local.raio_km)
        }
    )
    for uf in ufs:
        try:
            sincronizar.executar(FiltroEstacoes(uf=uf))
        except FonteIndisponivel as erro:
            # A falha ao atualizar o inventário não deve desfazer nem esconder um local
            # salvo. A situação abaixo usa as estações locais disponíveis (ou nenhuma).
            logger.warning("inventário indisponível ao consultar locais salvos (%s): %s", uf, erro)
    return [LocalSalvoOut.de(s) for s in servico.situacoes(locais)]


@router.get("/locais")
def listar_locais(
    usuario: UsuarioAtual, servico: LocaisSalvos, sincronizar: Sincronizar
) -> list[LocalSalvoOut]:
    """Locais da conta, do mais antigo para o mais recente, com a situação de cada um."""
    return _com_situacao(servico.listar(usuario), servico, sincronizar)


@router.post("/locais", status_code=status.HTTP_201_CREATED)
def criar_local(
    dados: LocalSalvoIn, usuario: UsuarioAtual, servico: LocaisSalvos, sincronizar: Sincronizar
) -> LocalSalvoOut:
    """Salva um local. 422 se a conta já tem o máximo de locais (`LOCAIS_POR_USUARIO`)."""
    local = servico.criar(
        usuario,
        dados.rotulo,
        dados.latitude,
        dados.longitude,
        raio_km=dados.raio_km,
        nome_local=dados.nome_local,
    )
    return _com_situacao([local], servico, sincronizar)[0]


@router.get("/locais/{local_id}")
def obter_local(
    local_id: LocalId, usuario: UsuarioAtual, servico: LocaisSalvos, sincronizar: Sincronizar
) -> LocalSalvoOut:
    return _com_situacao([servico.obter(usuario, local_id)], servico, sincronizar)[0]


@router.patch("/locais/{local_id}")
def atualizar_local(
    local_id: LocalId,
    dados: LocalSalvoPatch,
    usuario: UsuarioAtual,
    servico: LocaisSalvos,
    sincronizar: Sincronizar,
) -> LocalSalvoOut:
    """Renomeia, move ou muda o raio. Só os campos enviados mudam."""
    local = servico.atualizar(
        usuario,
        local_id,
        rotulo=dados.rotulo,
        latitude=dados.latitude,
        longitude=dados.longitude,
        raio_km=dados.raio_km,
        nome_local=dados.nome_local if "nome_local" in dados.model_fields_set else MANTER,
    )
    return _com_situacao([local], servico, sincronizar)[0]


@router.delete("/locais/{local_id}", status_code=status.HTTP_204_NO_CONTENT)
def remover_local(local_id: LocalId, usuario: UsuarioAtual, servico: LocaisSalvos) -> Response:
    servico.remover(usuario, local_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/notificacoes")
def listar_preferencias(usuario: UsuarioAtual, servico: Preferencias) -> list[PreferenciaOut]:
    """Uma preferência por canal. Canais nunca configurados aparecem desligados."""
    return [PreferenciaOut.de(p) for p in servico.listar(usuario)]


@router.put("/notificacoes/{canal}")
def configurar_preferencia(
    canal: CanalNotificacao, dados: PreferenciaIn, usuario: UsuarioAtual, servico: Preferencias
) -> PreferenciaOut:
    """Liga ou desliga os avisos do canal e define a severidade mínima (acima de NORMAL)."""
    preferencia = servico.configurar(
        usuario, canal, ativa=dados.ativa, severidade_minima=dados.severidade_minima
    )
    return PreferenciaOut.de(preferencia)
