"""Preferências de notificação da pessoa autenticada (issue #208)."""

from app.aplicacao.portas import PreferenciaRepositorio
from app.dominio.enums import CanalNotificacao, Severidade
from app.dominio.preferencia import PreferenciaDeNotificacao
from app.dominio.usuario import Usuario


class GerenciarPreferencias:
    def __init__(self, preferencias: PreferenciaRepositorio) -> None:
        self._preferencias = preferencias

    def listar(self, usuario: Usuario) -> list[PreferenciaDeNotificacao]:
        """Uma preferência por canal; os canais nunca configurados aparecem desligados."""
        gravadas = {p.canal: p for p in self._preferencias.do_usuario(usuario.id)}
        return [
            gravadas.get(canal) or PreferenciaDeNotificacao(usuario.id, canal)
            for canal in CanalNotificacao
        ]

    def configurar(
        self,
        usuario: Usuario,
        canal: CanalNotificacao,
        *,
        ativa: bool,
        severidade_minima: Severidade,
    ) -> PreferenciaDeNotificacao:
        preferencia = self._preferencias.do_canal(usuario.id, canal) or PreferenciaDeNotificacao(
            usuario.id, canal
        )
        preferencia.configurar(ativa=ativa, severidade_minima=severidade_minima)
        self._preferencias.salvar(preferencia)
        return preferencia
