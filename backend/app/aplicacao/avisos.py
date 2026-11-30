"""Avisos para os donos dos locais salvos afetados por um alerta (issue #209)."""

import logging
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime
from uuid import UUID

from app.aplicacao.portas import (
    CanalDeNotificacao,
    EstacaoRepositorio,
    LocalSalvoRepositorio,
    NotificacaoRepositorio,
    ObservadorDeAlertas,
    PreferenciaRepositorio,
    UsuarioRepositorio,
)
from app.dominio.estacao import Estacao
from app.dominio.local_salvo import LocalSalvo
from app.dominio.notificacao import Aviso, LimiteDeAvisos, MudancaDeAlerta, Notificacao
from app.dominio.tempo import agora_utc
from app.dominio.usuario import Usuario

logger = logging.getLogger(__name__)


class AvisarLocaisAfetados(ObservadorDeAlertas):
    """Observa as mudanças de alerta e avisa quem tem um local salvo perto da estação.

    Cada pessoa recebe no máximo um aviso por canal e por mudança, listando os locais
    dela que estão no raio da estação. Um local só entra no aviso se `LimiteDeAvisos`
    permitir, e cada local avisado ganha uma `Notificacao`. Uma falha no envio vai para o
    log e não impede os avisos das outras pessoas.
    """

    def __init__(
        self,
        estacoes: EstacaoRepositorio,
        locais: LocalSalvoRepositorio,
        usuarios: UsuarioRepositorio,
        preferencias: PreferenciaRepositorio,
        notificacoes: NotificacaoRepositorio,
        canais: Iterable[CanalDeNotificacao],
        *,
        limite: LimiteDeAvisos | None = None,
        relogio: Callable[[], datetime] = agora_utc,
    ) -> None:
        self._estacoes = estacoes
        self._locais = locais
        self._usuarios = usuarios
        self._preferencias = preferencias
        self._notificacoes = notificacoes
        self._canais = tuple(canais)
        self._limite = limite or LimiteDeAvisos()
        self._relogio = relogio

    def ao_mudar(self, mudanca: MudancaDeAlerta) -> None:
        self.avisar(mudanca)

    def avisar(self, mudanca: MudancaDeAlerta) -> int:
        """Entrega os avisos da mudança e devolve quantos foram entregues."""
        if not mudanca.merece_aviso or not self._canais:
            return 0
        estacao = self._estacoes.por_codigo(mudanca.codigo_estacao)
        if estacao is None:
            logger.warning("aviso sem estação: %s não está no inventário", mudanca.codigo_estacao)
            return 0
        por_usuario: dict[UUID, list[LocalSalvo]] = defaultdict(list)
        for local in self._locais.que_contem(estacao.coordenada):
            por_usuario[local.usuario_id].append(local)
        entregues = 0
        for usuario_id, locais in por_usuario.items():
            usuario = self._usuarios.por_id(usuario_id)
            if usuario is None or not usuario.ativo:
                continue
            for canal in self._canais:
                entregues += self._avisar_pelo_canal(canal, usuario, locais, mudanca, estacao)
        return entregues

    def _avisar_pelo_canal(
        self,
        canal: CanalDeNotificacao,
        usuario: Usuario,
        locais: Sequence[LocalSalvo],
        mudanca: MudancaDeAlerta,
        estacao: Estacao,
    ) -> int:
        preferencia = self._preferencias.do_canal(usuario.id, canal.canal)
        if preferencia is None or not preferencia.avisa(mudanca.severidade):
            return 0
        agora = self._relogio()
        pendentes = [
            local
            for local in locais
            if self._limite.permite(
                self._notificacoes.ultima_do_local(local.id, canal.canal), mudanca, agora
            )
        ]
        if not pendentes:
            return 0
        try:
            canal.enviar(Aviso(usuario, mudanca, estacao, tuple(pendentes)))
        except Exception:
            # Qualquer falha do canal (rede, provedor de email) fica no log; sem o registro,
            # o aviso pode sair de novo na próxima mudança deste alerta.
            logger.exception(
                "aviso do alerta %s para o usuário %s pelo canal %s falhou",
                mudanca.alerta_id,
                usuario.id,
                canal.canal,
            )
            return 0
        for local in pendentes:
            self._notificacoes.salvar(
                Notificacao(
                    usuario.id,
                    local.id,
                    mudanca.alerta_id,
                    canal.canal,
                    mudanca.severidade,
                    agora,
                )
            )
        return 1
