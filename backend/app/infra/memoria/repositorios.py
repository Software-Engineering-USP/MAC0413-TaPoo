"""Repositórios em memória: implementam as portas de `app.aplicacao.portas`.

Servem para a primeira versão e para testes. Os dados somem quando o processo
reinicia; a troca por repositórios SQL não muda serviços nem rotas.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable
from copy import deepcopy
from datetime import datetime
from uuid import UUID

from app.aplicacao.erros import EmailJaCadastrado, UsuarioNaoEncontrado
from app.aplicacao.filtros import FiltroEstacoes
from app.aplicacao.portas import (
    AlertaRepositorio,
    CredencialRepositorio,
    EstacaoRepositorio,
    LocalSalvoRepositorio,
    MedicaoRepositorio,
    NotificacaoRepositorio,
    PreferenciaRepositorio,
    RegraRepositorio,
    SessaoRepositorio,
    UsuarioRepositorio,
)
from app.dominio.alerta import Alerta, RegraAlerta
from app.dominio.enums import CanalNotificacao, Grandeza, OrigemDado
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.local_salvo import LocalSalvo
from app.dominio.medicao import Medicao, SerieTemporal
from app.dominio.notificacao import Notificacao
from app.dominio.periodo import Periodo
from app.dominio.preferencia import PreferenciaDeNotificacao
from app.dominio.sessao import Sessao
from app.dominio.usuario import Usuario, normalizar_email

ChaveMedicao = tuple[int, Grandeza, datetime, OrigemDado]


class EstacaoRepositorioMemoria(EstacaoRepositorio):
    def __init__(self) -> None:
        self._por_codigo: dict[int, Estacao] = {}

    def salvar_varias(self, estacoes: Iterable[Estacao]) -> int:
        total = 0
        for estacao in estacoes:
            self._por_codigo[estacao.codigo] = estacao
            total += 1
        return total

    def por_codigo(self, codigo: int) -> Estacao | None:
        return self._por_codigo.get(codigo)

    def buscar(self, filtro: FiltroEstacoes) -> list[Estacao]:
        return sorted(
            (e for e in self._por_codigo.values() if filtro.aceita(e)), key=lambda e: e.codigo
        )

    def monitoradas(self) -> list[Estacao]:
        return [e for e in self.buscar(FiltroEstacoes(apenas_telemetricas=True)) if e.operando]

    def remover_varias(self, codigos: Iterable[int]) -> int:
        removidos = [codigo for codigo in codigos if codigo in self._por_codigo]
        for codigo in removidos:
            del self._por_codigo[codigo]
        return len(removidos)


class MedicaoRepositorioMemoria(MedicaoRepositorio):
    def __init__(self) -> None:
        self._por_estacao: dict[int, dict[ChaveMedicao, Medicao]] = defaultdict(dict)

    def salvar_varias(self, medicoes: Iterable[Medicao]) -> int:
        total = 0
        for medicao in medicoes:
            # Upsert pela chave natural: dados corrigidos na fonte substituem os antigos.
            self._por_estacao[medicao.codigo_estacao][medicao.chave()] = medicao
            total += 1
        return total

    def serie(self, codigo: int, grandeza: Grandeza, periodo: Periodo) -> SerieTemporal:
        return SerieTemporal(
            codigo,
            grandeza,
            [
                m
                for m in self._por_estacao.get(codigo, {}).values()
                if m.grandeza() is grandeza and periodo.contem(m.data_hora_utc)
            ],
        )

    def ultima_atualizacao(self, codigo: int) -> datetime | None:
        return max(
            (
                m.atualizado_na_fonte_em or m.data_hora_utc
                for m in self._por_estacao.get(codigo, {}).values()
            ),
            default=None,
        )


class AlertaRepositorioMemoria(AlertaRepositorio):
    def __init__(self) -> None:
        self._por_id: dict[UUID, Alerta] = {}

    def salvar(self, alerta: Alerta) -> None:
        self._por_id[alerta.id] = alerta

    def ativo_da_estacao(self, codigo: int) -> Alerta | None:
        return next((a for a in self.ativos() if a.codigo_estacao == codigo), None)

    def ativos(self) -> list[Alerta]:
        return [a for a in self._por_id.values() if a.ativo]

    def historico_da_estacao(self, codigo: int, limite: int | None = None) -> list[Alerta]:
        da_estacao = [a for a in self._por_id.values() if a.codigo_estacao == codigo]
        da_estacao.sort(key=lambda a: a.emitido_em, reverse=True)
        return da_estacao[:limite]


class RegraRepositorioMemoria(RegraRepositorio):
    def __init__(self, regras: Iterable[RegraAlerta] = ()) -> None:
        self._por_estacao: dict[int, list[RegraAlerta]] = defaultdict(list)
        for regra in regras:
            self.adicionar(regra)

    def adicionar(self, regra: RegraAlerta) -> None:
        self._por_estacao[regra.codigo_estacao].append(regra)

    def da_estacao(self, codigo: int) -> list[RegraAlerta]:
        return list(self._por_estacao.get(codigo, []))


class UsuarioRepositorioMemoria(UsuarioRepositorio):
    """Guarda cópias, como o banco: alterar um usuário lido não muda o que está salvo."""

    def __init__(self) -> None:
        self._por_id: dict[UUID, Usuario] = {}
        # Quem guarda dados do usuário (os locais salvos) apaga a sua parte junto,
        # como o ON DELETE CASCADE do banco.
        self._ao_remover: list[Callable[[UUID], None]] = []

    def salvar(self, usuario: Usuario) -> None:
        outro = self.por_email(usuario.email)
        if outro is not None and outro.id != usuario.id:
            raise EmailJaCadastrado(usuario.email)
        self._por_id[usuario.id] = deepcopy(usuario)

    def por_id(self, usuario_id: UUID) -> Usuario | None:
        return deepcopy(self._por_id.get(usuario_id))

    def por_email(self, email: str) -> Usuario | None:
        email = normalizar_email(email)
        return deepcopy(next((u for u in self._por_id.values() if u.email == email), None))

    def remover(self, usuario_id: UUID) -> bool:
        if self._por_id.pop(usuario_id, None) is None:
            return False
        for remover_dependentes in self._ao_remover:
            remover_dependentes(usuario_id)
        return True

    def existe(self, usuario_id: UUID) -> bool:
        return usuario_id in self._por_id

    def ao_remover(self, callback: Callable[[UUID], None]) -> None:
        self._ao_remover.append(callback)


class LocalSalvoRepositorioMemoria(LocalSalvoRepositorio):
    def __init__(self, usuarios: UsuarioRepositorioMemoria) -> None:
        self._usuarios = usuarios
        self._por_id: dict[UUID, LocalSalvo] = {}
        # Como em `UsuarioRepositorioMemoria`: quem guarda dados do local (as
        # notificações) apaga a sua parte junto, como o ON DELETE CASCADE.
        self._ao_remover: list[Callable[[UUID], None]] = []
        usuarios.ao_remover(self._remover_do_usuario)

    def salvar(self, local: LocalSalvo) -> None:
        if not self._usuarios.existe(local.usuario_id):
            raise UsuarioNaoEncontrado(local.usuario_id)
        self._por_id[local.id] = deepcopy(local)

    def por_id(self, local_id: UUID) -> LocalSalvo | None:
        return deepcopy(self._por_id.get(local_id))

    def do_usuario(self, usuario_id: UUID) -> list[LocalSalvo]:
        locais = [deepcopy(x) for x in self._por_id.values() if x.usuario_id == usuario_id]
        return sorted(locais, key=lambda x: (x.criado_em, x.id))

    def remover(self, local_id: UUID) -> bool:
        if self._por_id.pop(local_id, None) is None:
            return False
        for remover_dependentes in self._ao_remover:
            remover_dependentes(local_id)
        return True

    def que_contem(self, coordenada: Coordenada) -> list[LocalSalvo]:
        locais = [deepcopy(x) for x in self._por_id.values() if x.contem(coordenada)]
        return sorted(locais, key=lambda x: (x.criado_em, x.id))

    def ao_remover(self, callback: Callable[[UUID], None]) -> None:
        self._ao_remover.append(callback)

    def _remover_do_usuario(self, usuario_id: UUID) -> None:
        for local in [x for x in self._por_id.values() if x.usuario_id == usuario_id]:
            del self._por_id[local.id]


class CredencialRepositorioMemoria(CredencialRepositorio):
    def __init__(self, usuarios: UsuarioRepositorioMemoria) -> None:
        self._usuarios = usuarios
        self._por_usuario: dict[UUID, str] = {}
        usuarios.ao_remover(lambda usuario_id: self._por_usuario.pop(usuario_id, None))

    def cadastrar(self, usuario: Usuario, senha_hash: str) -> None:
        # `salvar` lança `EmailJaCadastrado` antes de gravar: nada fica pela metade.
        self._usuarios.salvar(usuario)
        self._por_usuario[usuario.id] = senha_hash

    def salvar(self, usuario_id: UUID, senha_hash: str) -> None:
        if not self._usuarios.existe(usuario_id):
            raise UsuarioNaoEncontrado(usuario_id)
        self._por_usuario[usuario_id] = senha_hash

    def hash_da_senha(self, usuario_id: UUID) -> str | None:
        return self._por_usuario.get(usuario_id)


class SessaoRepositorioMemoria(SessaoRepositorio):
    def __init__(self, usuarios: UsuarioRepositorioMemoria) -> None:
        self._usuarios = usuarios
        self._por_id: dict[UUID, Sessao] = {}
        usuarios.ao_remover(self.remover_do_usuario)

    def salvar(self, sessao: Sessao) -> None:
        if not self._usuarios.existe(sessao.usuario_id):
            raise UsuarioNaoEncontrado(sessao.usuario_id)
        self._por_id[sessao.id] = deepcopy(sessao)

    def por_token_hash(self, token_hash: str) -> Sessao | None:
        sessao = next((s for s in self._por_id.values() if s.token_hash == token_hash), None)
        return deepcopy(sessao)

    def remover(self, sessao_id: UUID) -> bool:
        return self._por_id.pop(sessao_id, None) is not None

    def remover_do_usuario(self, usuario_id: UUID) -> int:
        return self._remover_onde(lambda s: s.usuario_id == usuario_id)

    def remover_expiradas(self, agora: datetime) -> int:
        return self._remover_onde(lambda s: s.expirada(agora))

    def _remover_onde(self, criterio: Callable[[Sessao], bool]) -> int:
        removidas = [s.id for s in self._por_id.values() if criterio(s)]
        for sessao_id in removidas:
            del self._por_id[sessao_id]
        return len(removidas)


class PreferenciaRepositorioMemoria(PreferenciaRepositorio):
    def __init__(self, usuarios: UsuarioRepositorioMemoria) -> None:
        self._usuarios = usuarios
        self._por_chave: dict[tuple[UUID, CanalNotificacao], PreferenciaDeNotificacao] = {}
        usuarios.ao_remover(self._remover_do_usuario)

    def salvar(self, preferencia: PreferenciaDeNotificacao) -> None:
        if not self._usuarios.existe(preferencia.usuario_id):
            raise UsuarioNaoEncontrado(preferencia.usuario_id)
        chave = (preferencia.usuario_id, preferencia.canal)
        anterior = self._por_chave.get(chave)
        guardada = deepcopy(preferencia)
        if anterior is not None:
            guardada.id = anterior.id  # o par (usuário, canal) é a identidade
        self._por_chave[chave] = guardada

    def do_usuario(self, usuario_id: UUID) -> list[PreferenciaDeNotificacao]:
        return [
            deepcopy(self._por_chave[(usuario_id, canal)])
            for canal in CanalNotificacao
            if (usuario_id, canal) in self._por_chave
        ]

    def do_canal(
        self, usuario_id: UUID, canal: CanalNotificacao
    ) -> PreferenciaDeNotificacao | None:
        return deepcopy(self._por_chave.get((usuario_id, canal)))

    def _remover_do_usuario(self, usuario_id: UUID) -> None:
        for chave in [c for c in self._por_chave if c[0] == usuario_id]:
            del self._por_chave[chave]


class NotificacaoRepositorioMemoria(NotificacaoRepositorio):
    def __init__(
        self, usuarios: UsuarioRepositorioMemoria, locais: LocalSalvoRepositorioMemoria
    ) -> None:
        self._usuarios = usuarios
        self._por_id: dict[UUID, Notificacao] = {}
        usuarios.ao_remover(
            lambda usuario_id: self._remover_se(lambda n: n.usuario_id == usuario_id)
        )
        locais.ao_remover(lambda local_id: self._remover_se(lambda n: n.local_id == local_id))

    def salvar(self, notificacao: Notificacao) -> None:
        if not self._usuarios.existe(notificacao.usuario_id):
            raise UsuarioNaoEncontrado(notificacao.usuario_id)
        self._por_id[notificacao.id] = deepcopy(notificacao)

    def ultima_do_local(self, local_id: UUID, canal: CanalNotificacao) -> Notificacao | None:
        do_local = [n for n in self._por_id.values() if n.local_id == local_id and n.canal == canal]
        return deepcopy(max(do_local, key=lambda n: n.enviada_em, default=None))

    def do_usuario(self, usuario_id: UUID) -> list[Notificacao]:
        notificacoes = [deepcopy(n) for n in self._por_id.values() if n.usuario_id == usuario_id]
        return sorted(notificacoes, key=lambda n: n.enviada_em, reverse=True)

    def _remover_se(self, condicao: Callable[[Notificacao], bool]) -> None:
        for notificacao in [n for n in self._por_id.values() if condicao(n)]:
            del self._por_id[notificacao.id]
