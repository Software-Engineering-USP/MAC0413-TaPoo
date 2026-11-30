"""Canal provisório: registra o aviso no log do servidor em vez de enviá-lo.

Fica no lugar do email até o #210. Não grava o email nem o nome da pessoa no log.
"""

import logging

from app.aplicacao.portas import CanalDeNotificacao
from app.dominio.enums import CanalNotificacao
from app.dominio.notificacao import Aviso

logger = logging.getLogger(__name__)


class CanalDeLog(CanalDeNotificacao):
    def __init__(self, canal: CanalNotificacao = CanalNotificacao.EMAIL) -> None:
        self._canal = canal

    @property
    def canal(self) -> CanalNotificacao:
        return self._canal

    def enviar(self, aviso: Aviso) -> None:
        logger.info(
            "aviso %s (%s) da estação %s para o usuário %s, %d local(is), canal %s",
            aviso.mudanca.tipo,
            aviso.mudanca.severidade,
            aviso.estacao.codigo,
            aviso.usuario.id,
            len(aviso.locais),
            self._canal,
        )
