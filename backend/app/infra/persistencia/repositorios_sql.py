"""Repositórios SQL: implementam as portas de `app.aplicacao.portas` (diagrama, seção 6).

Funcionam com SQLite (desenvolvimento e testes) e Postgres (deploy). Cada operação abre e
fecha a sua transação, então os repositórios podem ser usados pelas rotas e pelo
agendador ao mesmo tempo.
"""

from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime
from itertools import batched
from math import asin, cos, degrees, radians, sin
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Engine,
    Table,
    create_engine,
    delete,
    event,
    exists,
    func,
    inspect,
    select,
    type_coerce,
)
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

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
    SessaoRepositorio,
    UsuarioRepositorio,
)
from app.dominio.alerta import Alerta, FatorAvaliacao
from app.dominio.enums import CanalNotificacao, Grandeza, StatusAlerta
from app.dominio.estacao import Estacao
from app.dominio.geografia import RAIO_TERRA_KM, Coordenada
from app.dominio.local_salvo import RAIO_MAXIMO_KM, Localizacao, LocalSalvo
from app.dominio.medicao import Medicao, SerieTemporal, classe_de_medicao
from app.dominio.municipio import Municipio
from app.dominio.notificacao import Notificacao
from app.dominio.periodo import Periodo
from app.dominio.preferencia import PreferenciaDeNotificacao
from app.dominio.sessao import Sessao
from app.dominio.usuario import Usuario, normalizar_email
from app.infra.persistencia.modelos_orm import (
    AlertaModelo,
    Base,
    CredencialModelo,
    DataHoraUtc,
    EstacaoModelo,
    FatorAlertaModelo,
    LocalizacaoModelo,
    LocalSalvoModelo,
    MedicaoModelo,
    NotificacaoModelo,
    PreferenciaModelo,
    SessaoModelo,
    UsuarioModelo,
)

DIRETORIO_MIGRACOES = Path(__file__).with_name("migracoes")
# Revisão que corresponde ao esquema criado por `create_all` antes das migrações.
REVISAO_BASE = "0001"
_TABELAS_BASE = ("estacoes", "medicoes", "alertas", "fatores_alerta")

# Linhas por comando INSERT: fica abaixo do limite de parâmetros do SQLite e do Postgres.
TAMANHO_LOTE = 500


def normalizar_url(url: str) -> str:
    """Usa o driver psycopg 3 para Postgres; hospedagens costumam dar `postgres://...`."""
    for prefixo in ("postgres://", "postgresql://"):
        if url.startswith(prefixo):
            return "postgresql+psycopg://" + url.removeprefix(prefixo)
    return url


def criar_engine(url: str) -> Engine:
    url = normalizar_url(url)
    if not url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True)
    # O agendador grava em outra thread; SQLite em memória precisa de uma só conexão.
    opcoes: dict[str, Any] = {"connect_args": {"check_same_thread": False}}
    if url in ("sqlite://", "sqlite:///:memory:"):
        opcoes["poolclass"] = StaticPool
    engine = create_engine(url, **opcoes)

    @event.listens_for(engine, "connect")
    def _ativar_chaves_estrangeiras(conexao, _registro) -> None:
        cursor = conexao.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


class BancoDeDados:
    """Engine e fábrica de sessões compartilhadas pelos repositórios SQL."""

    def __init__(self, url: str) -> None:
        self.engine = criar_engine(url)
        self.sessoes = sessionmaker(self.engine, expire_on_commit=False)

    def migrar(self) -> None:
        """Aplica as migrações pendentes do Alembic (`migracoes/versions`).

        Bancos criados antes das migrações, por `create_all`, já têm as tabelas da revisão
        base mas não a tabela `alembic_version`: eles ganham as tabelas base que faltarem
        e são marcados na revisão base antes de seguir para as próximas.
        """
        from alembic import command
        from alembic.config import Config

        config = Config()
        config.set_main_option("script_location", str(DIRETORIO_MIGRACOES))
        with self.engine.begin() as conexao:
            config.attributes["connection"] = conexao
            tabelas = set(inspect(conexao).get_table_names())
            if "alembic_version" not in tabelas and "estacoes" in tabelas:
                base: list[Table] = [Base.metadata.tables[nome] for nome in _TABELAS_BASE]
                Base.metadata.create_all(conexao, tables=base)
                command.stamp(config, REVISAO_BASE)
            command.upgrade(config, "head")

    def apagar_tabelas(self) -> None:
        """Apaga todas as tabelas, inclusive o controle de versão do Alembic."""
        Base.metadata.drop_all(self.engine)
        with self.engine.begin() as conexao:
            conexao.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")


def _upsert(
    sessao: Session, modelo: type[Base], linhas: Sequence[dict], chave: tuple[str, ...]
) -> None:
    """INSERT ... ON CONFLICT DO UPDATE, em lotes. Funciona no SQLite e no Postgres."""
    dialeto = postgresql if sessao.get_bind().dialect.name == "postgresql" else sqlite
    tabela = modelo.__table__
    for lote in batched(linhas, TAMANHO_LOTE):
        comando = dialeto.insert(tabela).values(list(lote))
        atualizar = {
            c.name: comando.excluded[c.name] for c in tabela.columns if c.name not in chave
        }
        sessao.execute(comando.on_conflict_do_update(index_elements=list(chave), set_=atualizar))


def _sem_repetir(linhas: Iterable[dict], chave: tuple[str, ...]) -> list[dict]:
    """Mantém a última linha de cada chave: o Postgres recusa a mesma chave duas vezes num
    único INSERT, e no repositório em memória a última gravação também é a que vale."""
    por_chave = {tuple(linha[c] for c in chave): linha for linha in linhas}
    return list(por_chave.values())


class EstacaoRepositorioSql(EstacaoRepositorio):
    _CHAVE = ("codigo",)

    def __init__(self, banco: BancoDeDados) -> None:
        self._sessoes = banco.sessoes

    def salvar_varias(self, estacoes: Iterable[Estacao]) -> int:
        linhas = [self._para_linha(e) for e in estacoes]
        if linhas:
            with self._sessoes.begin() as sessao:
                _upsert(sessao, EstacaoModelo, _sem_repetir(linhas, self._CHAVE), self._CHAVE)
        return len(linhas)

    def por_codigo(self, codigo: int) -> Estacao | None:
        with self._sessoes() as sessao:
            modelo = sessao.get(EstacaoModelo, codigo)
            return self._para_estacao(modelo) if modelo is not None else None

    def buscar(self, filtro: FiltroEstacoes) -> list[Estacao]:
        consulta = select(EstacaoModelo).order_by(EstacaoModelo.codigo)
        if filtro.uf is not None:
            consulta = consulta.where(EstacaoModelo.uf == filtro.uf.upper())
        if filtro.tipo is not None:
            consulta = consulta.where(EstacaoModelo.tipo == filtro.tipo)
        if filtro.apenas_telemetricas:
            consulta = consulta.where(EstacaoModelo.telemetrica.is_(True))
        # Os critérios que comparam nomes sem acento ficam com o próprio filtro.
        return [e for e in self._listar(consulta) if filtro.aceita(e)]

    def monitoradas(self) -> list[Estacao]:
        consulta = (
            select(EstacaoModelo)
            .where(EstacaoModelo.telemetrica.is_(True), EstacaoModelo.operando.is_(True))
            .order_by(EstacaoModelo.codigo)
        )
        return list(self._listar(consulta))

    def remover_varias(self, codigos: Iterable[int]) -> int:
        """Apaga estações e dados dependentes; as tabelas filhas usam ON DELETE CASCADE."""
        codigos = tuple(codigos)
        if not codigos:
            return 0
        with self._sessoes.begin() as sessao:
            resultado = sessao.execute(
                delete(EstacaoModelo).where(EstacaoModelo.codigo.in_(codigos))
            )
            return resultado.rowcount or 0

    def _listar(self, consulta) -> Iterator[Estacao]:
        with self._sessoes() as sessao:
            modelos = sessao.scalars(consulta).all()
        return (self._para_estacao(m) for m in modelos)

    @staticmethod
    def _para_linha(estacao: Estacao) -> dict:
        return {
            "codigo": estacao.codigo,
            "nome": estacao.nome,
            "tipo": estacao.tipo,
            "latitude": estacao.coordenada.latitude,
            "longitude": estacao.coordenada.longitude,
            "uf": estacao.municipio.uf,
            "municipio": estacao.municipio.nome,
            "rio": estacao.rio,
            "operando": estacao.operando,
            "telemetrica": estacao.telemetrica,
            "provedor_leituras": estacao.provedor_leituras,
            "codigo_adicional": estacao.codigo_adicional,
            "atualizado_em": estacao.atualizado_em,
        }

    @staticmethod
    def _para_estacao(modelo: EstacaoModelo) -> Estacao:
        return Estacao(
            modelo.codigo,
            modelo.nome,
            modelo.tipo,
            Coordenada(modelo.latitude, modelo.longitude),
            Municipio(modelo.municipio, modelo.uf),
            rio=modelo.rio,
            operando=modelo.operando,
            telemetrica=modelo.telemetrica,
            provedor_leituras=modelo.provedor_leituras,
            codigo_adicional=modelo.codigo_adicional,
            atualizado_em=modelo.atualizado_em,
        )


class MedicaoRepositorioSql(MedicaoRepositorio):
    """Upsert pela chave natural `(codigo_estacao, grandeza, data_hora_utc, origem)`."""

    _CHAVE = ("codigo_estacao", "grandeza", "data_hora_utc", "origem")

    def __init__(self, banco: BancoDeDados) -> None:
        self._sessoes = banco.sessoes

    def salvar_varias(self, medicoes: Iterable[Medicao]) -> int:
        linhas = [self._para_linha(m) for m in medicoes]
        if linhas:
            with self._sessoes.begin() as sessao:
                _upsert(sessao, MedicaoModelo, _sem_repetir(linhas, self._CHAVE), self._CHAVE)
        return len(linhas)

    def serie(self, codigo: int, grandeza: Grandeza, periodo: Periodo) -> SerieTemporal:
        consulta = select(MedicaoModelo).where(
            MedicaoModelo.codigo_estacao == codigo,
            MedicaoModelo.grandeza == grandeza,
            MedicaoModelo.data_hora_utc >= periodo.inicio,
            MedicaoModelo.data_hora_utc <= periodo.fim,
        )
        with self._sessoes() as sessao:
            modelos = sessao.scalars(consulta).all()
        return SerieTemporal(codigo, grandeza, [self.para_medicao(m) for m in modelos])

    def ultima_atualizacao(self, codigo: int) -> datetime | None:
        atualizado = func.coalesce(
            MedicaoModelo.atualizado_na_fonte_em, MedicaoModelo.data_hora_utc
        )
        # `type_coerce` faz o resultado passar pelo mesmo conversor de UTC das colunas.
        consulta = select(type_coerce(func.max(atualizado), DataHoraUtc())).where(
            MedicaoModelo.codigo_estacao == codigo
        )
        with self._sessoes() as sessao:
            return sessao.scalar(consulta)

    @staticmethod
    def _para_linha(medicao: Medicao) -> dict:
        return {
            "codigo_estacao": medicao.codigo_estacao,
            "grandeza": medicao.grandeza(),
            "data_hora_utc": medicao.data_hora_utc,
            "origem": medicao.origem,
            "valor": medicao.valor,
            "consistencia": medicao.consistencia,
            "status_fonte": medicao.status_fonte,
            "atualizado_na_fonte_em": medicao.atualizado_na_fonte_em,
        }

    @staticmethod
    def para_medicao(modelo: MedicaoModelo) -> Medicao:
        return classe_de_medicao(modelo.grandeza)(
            modelo.codigo_estacao,
            modelo.data_hora_utc,
            modelo.valor,
            origem=modelo.origem,
            consistencia=modelo.consistencia,
            status_fonte=modelo.status_fonte,
            atualizado_na_fonte_em=modelo.atualizado_na_fonte_em,
        )


class AlertaRepositorioSql(AlertaRepositorio):
    """Guarda alertas ativos e encerrados, com os seus fatores. As medições que dispararam
    o alerta e cada fator são guardadas pela chave natural e lidas de novo da tabela de
    medições."""

    def __init__(self, banco: BancoDeDados) -> None:
        self._sessoes = banco.sessoes

    def salvar(self, alerta: Alerta) -> None:
        with self._sessoes.begin() as sessao:
            sessao.merge(self._para_modelo(alerta))
            # Os fatores são trocados por inteiro: a avaliação nova substitui a anterior.
            sessao.execute(delete(FatorAlertaModelo).filter_by(alerta_id=alerta.id))
            sessao.add_all(
                self._para_modelo_fator(alerta.id, posicao, fator)
                for posicao, fator in enumerate(alerta.fatores)
            )

    def ativo_da_estacao(self, codigo: int) -> Alerta | None:
        return next(iter(self._listar(codigo_estacao=codigo, status=StatusAlerta.ATIVO)), None)

    def ativos(self) -> list[Alerta]:
        return self._listar(status=StatusAlerta.ATIVO)

    def historico_da_estacao(self, codigo: int, limite: int | None = None) -> list[Alerta]:
        """Alertas ativos e encerrados da estação, do mais recente para o mais antigo."""
        return self._listar(codigo_estacao=codigo, limite=limite)

    def _listar(self, *, limite: int | None = None, **criterios) -> list[Alerta]:
        consulta = (
            select(AlertaModelo)
            .filter_by(**criterios)
            .order_by(AlertaModelo.emitido_em.desc())
            .limit(limite)
        )
        with self._sessoes() as sessao:
            return [self._para_alerta(sessao, m) for m in sessao.scalars(consulta).all()]

    @staticmethod
    def _para_modelo(alerta: Alerta) -> AlertaModelo:
        gatilho = alerta.medicao_gatilho
        return AlertaModelo(
            id=alerta.id,
            codigo_estacao=alerta.codigo_estacao,
            severidade=alerta.severidade,
            mensagem=alerta.mensagem,
            emitido_em=alerta.emitido_em,
            status=alerta.status,
            encerrado_em=alerta.encerrado_em,
            **_colunas_do_gatilho(gatilho),
        )

    @staticmethod
    def _para_modelo_fator(
        alerta_id: UUID, posicao: int, fator: FatorAvaliacao
    ) -> FatorAlertaModelo:
        return FatorAlertaModelo(
            alerta_id=alerta_id,
            posicao=posicao,
            descricao=fator.descricao,
            severidade=fator.severidade,
            codigo_estacao=fator.codigo_estacao,
            **_colunas_do_gatilho(fator.medicao_gatilho),
        )

    @staticmethod
    def _para_alerta(sessao: Session, modelo: AlertaModelo) -> Alerta:
        consulta = (
            select(FatorAlertaModelo)
            .filter_by(alerta_id=modelo.id)
            .order_by(FatorAlertaModelo.posicao)
        )
        fatores = tuple(
            FatorAvaliacao(
                f.descricao,
                f.severidade,
                f.codigo_estacao,
                _ler_gatilho(sessao, f.codigo_estacao, f),
            )
            for f in sessao.scalars(consulta)
        )
        return Alerta(
            modelo.codigo_estacao,
            modelo.severidade,
            modelo.mensagem,
            modelo.emitido_em,
            medicao_gatilho=_ler_gatilho(sessao, modelo.codigo_estacao, modelo),
            status=modelo.status,
            encerrado_em=modelo.encerrado_em,
            id=modelo.id,
            fatores=fatores,
        )


def _colunas_do_gatilho(gatilho: Medicao | None) -> dict[str, Any]:
    """Chave natural da medição gatilho (sem a estação), nas colunas `gatilho_*`."""
    return {
        "gatilho_grandeza": gatilho.grandeza() if gatilho else None,
        "gatilho_data_hora_utc": gatilho.data_hora_utc if gatilho else None,
        "gatilho_origem": gatilho.origem if gatilho else None,
    }


def _ler_gatilho(
    sessao: Session, codigo_estacao: int, modelo: AlertaModelo | FatorAlertaModelo
) -> Medicao | None:
    """Lê a medição gatilho guardada nas colunas `gatilho_*` de um alerta ou fator."""
    if modelo.gatilho_grandeza is None:
        return None
    medicao = sessao.get(
        MedicaoModelo,
        (
            codigo_estacao,
            modelo.gatilho_grandeza,
            modelo.gatilho_data_hora_utc,
            modelo.gatilho_origem,
        ),
    )
    return MedicaoRepositorioSql.para_medicao(medicao) if medicao else None


def _apagar_localizacoes_orfas(sessao: Session, ids: Iterable[UUID]) -> None:
    """Apaga, entre as localizações informadas, as que nenhum local salvo usa mais."""
    ids = tuple(ids)
    if not ids:
        return
    em_uso = exists().where(LocalSalvoModelo.localizacao_id == LocalizacaoModelo.id)
    sessao.execute(delete(LocalizacaoModelo).where(LocalizacaoModelo.id.in_(ids), ~em_uso))


class UsuarioRepositorioSql(UsuarioRepositorio):
    def __init__(self, banco: BancoDeDados) -> None:
        self._sessoes = banco.sessoes

    def salvar(self, usuario: Usuario) -> None:
        try:
            with self._sessoes.begin() as sessao:
                conflito = sessao.scalar(
                    select(UsuarioModelo.id).where(
                        UsuarioModelo.email == usuario.email, UsuarioModelo.id != usuario.id
                    )
                )
                if conflito is not None:
                    raise EmailJaCadastrado(usuario.email)
                sessao.merge(self._para_modelo(usuario))
        except IntegrityError as erro:
            # Dois cadastros simultâneos passam pela consulta; a restrição UNIQUE decide.
            raise EmailJaCadastrado(usuario.email) from erro

    def por_id(self, usuario_id: UUID) -> Usuario | None:
        with self._sessoes() as sessao:
            modelo = sessao.get(UsuarioModelo, usuario_id)
            return self._para_usuario(modelo) if modelo is not None else None

    def por_email(self, email: str) -> Usuario | None:
        consulta = select(UsuarioModelo).where(UsuarioModelo.email == normalizar_email(email))
        with self._sessoes() as sessao:
            modelo = sessao.scalar(consulta)
            return self._para_usuario(modelo) if modelo is not None else None

    def remover(self, usuario_id: UUID) -> bool:
        """Remove o usuário, os locais dele e as localizações que ficaram sem uso."""
        with self._sessoes.begin() as sessao:
            localizacoes = sessao.scalars(
                select(LocalSalvoModelo.localizacao_id).where(
                    LocalSalvoModelo.usuario_id == usuario_id
                )
            ).all()
            # A chave estrangeira também apaga os locais (ON DELETE CASCADE), mas apagar
            # aqui garante a ordem: primeiro os locais, depois as localizações órfãs.
            sessao.execute(
                delete(LocalSalvoModelo).where(LocalSalvoModelo.usuario_id == usuario_id)
            )
            resultado = sessao.execute(delete(UsuarioModelo).where(UsuarioModelo.id == usuario_id))
            _apagar_localizacoes_orfas(sessao, localizacoes)
            return bool(resultado.rowcount)

    @staticmethod
    def _para_modelo(usuario: Usuario) -> UsuarioModelo:
        return UsuarioModelo(
            id=usuario.id,
            nome=usuario.nome,
            email=usuario.email,
            criado_em=usuario.criado_em,
            status=usuario.status,
        )

    @staticmethod
    def _para_usuario(modelo: UsuarioModelo) -> Usuario:
        return Usuario(
            modelo.nome,
            modelo.email,
            id=modelo.id,
            criado_em=modelo.criado_em,
            status=modelo.status,
        )


class LocalSalvoRepositorioSql(LocalSalvoRepositorio):
    """Grava o local e a sua localização na mesma transação."""

    def __init__(self, banco: BancoDeDados) -> None:
        self._sessoes = banco.sessoes

    def salvar(self, local: LocalSalvo) -> None:
        with self._sessoes.begin() as sessao:
            if sessao.get(UsuarioModelo, local.usuario_id) is None:
                raise UsuarioNaoEncontrado(local.usuario_id)
            anterior = sessao.get(LocalSalvoModelo, local.id)
            localizacao_anterior = anterior.localizacao_id if anterior is not None else None
            sessao.merge(self._para_modelo_localizacao(local.localizacao))
            sessao.flush()
            sessao.merge(self._para_modelo(local))
            sessao.flush()
            if localizacao_anterior not in (None, local.localizacao.id):
                _apagar_localizacoes_orfas(sessao, [localizacao_anterior])

    def por_id(self, local_id: UUID) -> LocalSalvo | None:
        return next(iter(self._listar(LocalSalvoModelo.id == local_id)), None)

    def do_usuario(self, usuario_id: UUID) -> list[LocalSalvo]:
        return self._listar(LocalSalvoModelo.usuario_id == usuario_id)

    def remover(self, local_id: UUID) -> bool:
        with self._sessoes.begin() as sessao:
            modelo = sessao.get(LocalSalvoModelo, local_id)
            if modelo is None:
                return False
            localizacao_id = modelo.localizacao_id
            sessao.delete(modelo)
            sessao.flush()
            _apagar_localizacoes_orfas(sessao, [localizacao_id])
            return True

    def que_contem(self, coordenada: Coordenada) -> list[LocalSalvo]:
        # O banco filtra pela caixa que cabe qualquer raio permitido; a distância exata
        # (haversine) é conferida pelo próprio `LocalSalvo`.
        candidatos = self._listar(*_caixa_ao_redor(coordenada, RAIO_MAXIMO_KM))
        return [local for local in candidatos if local.contem(coordenada)]

    def _listar(self, *criterios) -> list[LocalSalvo]:
        consulta = (
            select(LocalSalvoModelo, LocalizacaoModelo)
            .join(LocalizacaoModelo, LocalSalvoModelo.localizacao_id == LocalizacaoModelo.id)
            .where(*criterios)
            .order_by(LocalSalvoModelo.criado_em, LocalSalvoModelo.id)
        )
        with self._sessoes() as sessao:
            return [self._para_local(local, loc) for local, loc in sessao.execute(consulta).all()]

    @staticmethod
    def _para_modelo(local: LocalSalvo) -> LocalSalvoModelo:
        return LocalSalvoModelo(
            id=local.id,
            usuario_id=local.usuario_id,
            localizacao_id=local.localizacao.id,
            rotulo=local.rotulo,
            raio_km=local.raio_km,
            criado_em=local.criado_em,
        )

    @staticmethod
    def _para_modelo_localizacao(localizacao: Localizacao) -> LocalizacaoModelo:
        return LocalizacaoModelo(
            id=localizacao.id,
            latitude=localizacao.latitude,
            longitude=localizacao.longitude,
            nome_local=localizacao.nome_local,
        )

    @staticmethod
    def _para_local(modelo: LocalSalvoModelo, localizacao: LocalizacaoModelo) -> LocalSalvo:
        return LocalSalvo(
            modelo.usuario_id,
            modelo.rotulo,
            Localizacao(
                Coordenada(localizacao.latitude, localizacao.longitude),
                localizacao.nome_local,
                id=localizacao.id,
            ),
            raio_km=modelo.raio_km,
            id=modelo.id,
            criado_em=modelo.criado_em,
        )


# Folga em graus para arredondamentos: menos de 2 m, sem efeito no resultado.
_FOLGA_GRAUS = 1e-5


def _caixa_ao_redor(centro: Coordenada, raio_km: float) -> list:
    """Critérios SQL de latitude e longitude que contêm o círculo de `raio_km` em `centro`.

    Perto de um polo ou do antimeridiano, a longitude não é filtrada.
    """
    angulo = raio_km / RAIO_TERRA_KM
    delta_lat = degrees(angulo) + _FOLGA_GRAUS
    criterios = [
        LocalizacaoModelo.latitude.between(centro.latitude - delta_lat, centro.latitude + delta_lat)
    ]
    cos_lat = cos(radians(centro.latitude))
    if sin(angulo) >= cos_lat:
        return criterios
    delta_lon = degrees(asin(sin(angulo) / cos_lat)) + _FOLGA_GRAUS
    if -180.0 <= centro.longitude - delta_lon and centro.longitude + delta_lon <= 180.0:
        criterios.append(
            LocalizacaoModelo.longitude.between(
                centro.longitude - delta_lon, centro.longitude + delta_lon
            )
        )
    return criterios


def _exigir_usuario(sessao: Session, usuario_id: UUID) -> None:
    if sessao.get(UsuarioModelo, usuario_id) is None:
        raise UsuarioNaoEncontrado(usuario_id)


class CredencialRepositorioSql(CredencialRepositorio):
    """As credenciais saem junto com o usuário pelo ON DELETE CASCADE."""

    def __init__(self, banco: BancoDeDados) -> None:
        self._sessoes = banco.sessoes

    def cadastrar(self, usuario: Usuario, senha_hash: str) -> None:
        """Usuário e credencial na mesma transação: uma falha desfaz os dois."""
        try:
            with self._sessoes.begin() as sessao:
                existente = sessao.scalar(
                    select(UsuarioModelo.id).where(UsuarioModelo.email == usuario.email)
                )
                if existente is not None:
                    raise EmailJaCadastrado(usuario.email)
                sessao.add(UsuarioRepositorioSql._para_modelo(usuario))
                sessao.flush()  # a credencial referencia o usuário
                sessao.add(CredencialModelo(usuario_id=usuario.id, senha_hash=senha_hash))
        except IntegrityError as erro:
            # Dois cadastros simultâneos passam pela consulta; a restrição UNIQUE decide.
            raise EmailJaCadastrado(usuario.email) from erro

    def salvar(self, usuario_id: UUID, senha_hash: str) -> None:
        with self._sessoes.begin() as sessao:
            _exigir_usuario(sessao, usuario_id)
            sessao.merge(CredencialModelo(usuario_id=usuario_id, senha_hash=senha_hash))

    def hash_da_senha(self, usuario_id: UUID) -> str | None:
        with self._sessoes() as sessao:
            modelo = sessao.get(CredencialModelo, usuario_id)
            return modelo.senha_hash if modelo is not None else None


class SessaoRepositorioSql(SessaoRepositorio):
    """As sessões saem junto com o usuário pelo ON DELETE CASCADE."""

    def __init__(self, banco: BancoDeDados) -> None:
        self._sessoes = banco.sessoes

    def salvar(self, sessao_login: Sessao) -> None:
        with self._sessoes.begin() as sessao:
            _exigir_usuario(sessao, sessao_login.usuario_id)
            sessao.merge(
                SessaoModelo(
                    id=sessao_login.id,
                    usuario_id=sessao_login.usuario_id,
                    token_hash=sessao_login.token_hash,
                    criada_em=sessao_login.criada_em,
                    expira_em=sessao_login.expira_em,
                )
            )

    def por_token_hash(self, token_hash: str) -> Sessao | None:
        consulta = select(SessaoModelo).where(SessaoModelo.token_hash == token_hash)
        with self._sessoes() as sessao:
            modelo = sessao.scalar(consulta)
            if modelo is None:
                return None
            return Sessao(
                modelo.usuario_id,
                modelo.token_hash,
                modelo.criada_em,
                modelo.expira_em,
                id=modelo.id,
            )

    def remover(self, sessao_id: UUID) -> bool:
        return self._apagar(SessaoModelo.id == sessao_id) > 0

    def remover_do_usuario(self, usuario_id: UUID) -> int:
        return self._apagar(SessaoModelo.usuario_id == usuario_id)

    def remover_expiradas(self, agora: datetime) -> int:
        return self._apagar(SessaoModelo.expira_em <= agora)

    def _apagar(self, criterio) -> int:
        with self._sessoes.begin() as sessao:
            return sessao.execute(delete(SessaoModelo).where(criterio)).rowcount or 0


class PreferenciaRepositorioSql(PreferenciaRepositorio):
    """As preferências saem junto com o usuário pelo ON DELETE CASCADE."""

    def __init__(self, banco: BancoDeDados) -> None:
        self._sessoes = banco.sessoes

    def salvar(self, preferencia: PreferenciaDeNotificacao) -> None:
        with self._sessoes.begin() as sessao:
            _exigir_usuario(sessao, preferencia.usuario_id)
            modelo = sessao.scalar(
                select(PreferenciaModelo).filter_by(
                    usuario_id=preferencia.usuario_id, canal=preferencia.canal
                )
            )
            if modelo is None:
                modelo = PreferenciaModelo(
                    id=preferencia.id, usuario_id=preferencia.usuario_id, canal=preferencia.canal
                )
                sessao.add(modelo)
            modelo.ativa = preferencia.ativa
            modelo.severidade_minima = preferencia.severidade_minima

    def do_usuario(self, usuario_id: UUID) -> list[PreferenciaDeNotificacao]:
        with self._sessoes() as sessao:
            modelos = sessao.scalars(select(PreferenciaModelo).filter_by(usuario_id=usuario_id))
            por_canal = {m.canal: self._para_preferencia(m) for m in modelos}
        return [por_canal[c] for c in CanalNotificacao if c in por_canal]

    def do_canal(
        self, usuario_id: UUID, canal: CanalNotificacao
    ) -> PreferenciaDeNotificacao | None:
        consulta = select(PreferenciaModelo).filter_by(usuario_id=usuario_id, canal=canal)
        with self._sessoes() as sessao:
            modelo = sessao.scalar(consulta)
            return self._para_preferencia(modelo) if modelo is not None else None

    @staticmethod
    def _para_preferencia(modelo: PreferenciaModelo) -> PreferenciaDeNotificacao:
        return PreferenciaDeNotificacao(
            modelo.usuario_id,
            modelo.canal,
            ativa=modelo.ativa,
            severidade_minima=modelo.severidade_minima,
            id=modelo.id,
        )


class NotificacaoRepositorioSql(NotificacaoRepositorio):
    """As notificações saem junto com o usuário, o local ou o alerta (ON DELETE CASCADE)."""

    def __init__(self, banco: BancoDeDados) -> None:
        self._sessoes = banco.sessoes

    def salvar(self, notificacao: Notificacao) -> None:
        with self._sessoes.begin() as sessao:
            _exigir_usuario(sessao, notificacao.usuario_id)
            sessao.merge(
                NotificacaoModelo(
                    id=notificacao.id,
                    usuario_id=notificacao.usuario_id,
                    local_id=notificacao.local_id,
                    alerta_id=notificacao.alerta_id,
                    canal=notificacao.canal,
                    severidade=notificacao.severidade,
                    enviada_em=notificacao.enviada_em,
                )
            )

    def ultima_do_local(self, local_id: UUID, canal: CanalNotificacao) -> Notificacao | None:
        consulta = (
            select(NotificacaoModelo)
            .filter_by(local_id=local_id, canal=canal)
            .order_by(NotificacaoModelo.enviada_em.desc())
            .limit(1)
        )
        with self._sessoes() as sessao:
            modelo = sessao.scalar(consulta)
            return self._para_notificacao(modelo) if modelo is not None else None

    def do_usuario(self, usuario_id: UUID) -> list[Notificacao]:
        consulta = (
            select(NotificacaoModelo)
            .filter_by(usuario_id=usuario_id)
            .order_by(NotificacaoModelo.enviada_em.desc())
        )
        with self._sessoes() as sessao:
            return [self._para_notificacao(m) for m in sessao.scalars(consulta)]

    @staticmethod
    def _para_notificacao(modelo: NotificacaoModelo) -> Notificacao:
        return Notificacao(
            modelo.usuario_id,
            modelo.local_id,
            modelo.alerta_id,
            modelo.canal,
            modelo.severidade,
            modelo.enviada_em,
            id=modelo.id,
        )
