"""Preferências de notificação da pessoa autenticada (issue #208)."""

from app.aplicacao.portas import PreferenciaRepositorio, TokensDeDescadastro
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


class Descadastrar:
    """Desliga os avisos de um canal pelo link do próprio aviso, sem login (#210).

    O link carrega um token assinado com o dono e o canal. Abrir o link só confere o
    token (`conferir`); o descadastro acontece num segundo passo (`executar`), para que
    um antivírus de email que visita os links não descadastre ninguém sozinho.
    """

    def __init__(self, preferencias: PreferenciaRepositorio, tokens: TokensDeDescadastro) -> None:
        self._preferencias = preferencias
        self._tokens = tokens

    def conferir(self, token: str) -> CanalNotificacao:
        """Valida o token e devolve o canal, sem mudar nada."""
        return self._tokens.ler(token)[1]

    def executar(self, token: str) -> CanalNotificacao:
        """Desliga a preferência do canal. Repetir o link não faz mal."""
        usuario_id, canal = self._tokens.ler(token)
        preferencia = self._preferencias.do_canal(usuario_id, canal)
        if preferencia is not None and preferencia.ativa:
            preferencia.desligar()
            self._preferencias.salvar(preferencia)
        return canal
