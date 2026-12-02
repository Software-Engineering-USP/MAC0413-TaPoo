"""Modelos ORM: o formato das tabelas (docs/diagramas-de-classe-ana.md, seção 1, e
docs/class-diagrams.md, diagrama 2).

O domínio não conhece o SQLAlchemy. Os repositórios de `repositorios_sql.py` convertem
entre estes modelos e as entidades.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.dominio.enums import (
    CanalNotificacao,
    Grandeza,
    NivelConsistencia,
    OrigemDado,
    ProvedorLeituras,
    Severidade,
    StatusAlerta,
    StatusUsuario,
    TipoEstacao,
)


class DataHoraUtc(TypeDecorator[datetime]):
    """Grava sempre em UTC e devolve `datetime` com fuso, como o domínio exige.

    O SQLite não guarda fuso: lá o valor vai em UTC sem fuso e o fuso é recolocado na
    leitura. No Postgres a coluna é `timestamptz`.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, valor: datetime | None, dialect: Dialect) -> datetime | None:
        if valor is None:
            return None
        if valor.tzinfo is None or valor.utcoffset() is None:
            raise ValueError(f"data/hora sem fuso horário não pode ser gravada: {valor!r}")
        valor = valor.astimezone(UTC)
        return valor.replace(tzinfo=None) if dialect.name == "sqlite" else valor

    def process_result_value(self, valor: datetime | None, dialect: Dialect) -> datetime | None:
        if valor is None:
            return None
        return valor.replace(tzinfo=UTC) if valor.tzinfo is None else valor.astimezone(UTC)


_CODIGO_ESTACAO = "estacoes.codigo"
_ID_USUARIO = "usuarios.id"


def _cascata(coluna: str) -> ForeignKey:
    """Chave estrangeira que apaga as linhas filhas junto com a linha referenciada."""
    return ForeignKey(coluna, ondelete="CASCADE")


def _enum(classe: type) -> Enum:
    return Enum(classe, native_enum=False, length=20, validate_strings=True)


class Base(DeclarativeBase):
    pass


class EstacaoModelo(Base):
    __tablename__ = "estacoes"

    codigo: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    nome: Mapped[str] = mapped_column(String(200))
    tipo: Mapped[TipoEstacao] = mapped_column(_enum(TipoEstacao))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    uf: Mapped[str] = mapped_column(String(2), index=True)
    municipio: Mapped[str] = mapped_column(String(200))
    rio: Mapped[str | None] = mapped_column(String(200))
    operando: Mapped[bool] = mapped_column(Boolean)
    telemetrica: Mapped[bool] = mapped_column(Boolean)
    provedor_leituras: Mapped[ProvedorLeituras | None] = mapped_column(_enum(ProvedorLeituras))
    codigo_adicional: Mapped[str | None] = mapped_column(String(50))
    atualizado_em: Mapped[datetime] = mapped_column(DataHoraUtc())


class MedicaoModelo(Base):
    """Uma linha por medição. A chave primária é a chave natural de `Medicao.chave()`."""

    __tablename__ = "medicoes"

    codigo_estacao: Mapped[int] = mapped_column(_cascata(_CODIGO_ESTACAO), primary_key=True)
    grandeza: Mapped[Grandeza] = mapped_column(_enum(Grandeza), primary_key=True)
    data_hora_utc: Mapped[datetime] = mapped_column(DataHoraUtc(), primary_key=True)
    origem: Mapped[OrigemDado] = mapped_column(_enum(OrigemDado), primary_key=True)
    valor: Mapped[float] = mapped_column(Float)
    consistencia: Mapped[NivelConsistencia] = mapped_column(_enum(NivelConsistencia))
    status_fonte: Mapped[str | None] = mapped_column(String(50))
    atualizado_na_fonte_em: Mapped[datetime | None] = mapped_column(DataHoraUtc())


class AlertaModelo(Base):
    """Alertas ativos e encerrados. A medição que disparou o alerta é guardada pela chave."""

    __tablename__ = "alertas"
    __table_args__ = (Index("ix_alertas_estacao_status", "codigo_estacao", "status"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    codigo_estacao: Mapped[int] = mapped_column(_cascata(_CODIGO_ESTACAO))
    severidade: Mapped[Severidade] = mapped_column(_enum(Severidade))
    mensagem: Mapped[str] = mapped_column(Text)
    emitido_em: Mapped[datetime] = mapped_column(DataHoraUtc())
    status: Mapped[StatusAlerta] = mapped_column(_enum(StatusAlerta))
    encerrado_em: Mapped[datetime | None] = mapped_column(DataHoraUtc())
    gatilho_grandeza: Mapped[Grandeza | None] = mapped_column(_enum(Grandeza))
    gatilho_data_hora_utc: Mapped[datetime | None] = mapped_column(DataHoraUtc())
    gatilho_origem: Mapped[OrigemDado | None] = mapped_column(_enum(OrigemDado))


class FatorAlertaModelo(Base):
    """Fatores de avaliação de um alerta, na ordem em que o domínio os guarda.

    É uma tabela à parte, e não uma coluna em `alertas`: ela surgiu quando o esquema ainda
    era criado só por `create_all`, sem migrações. A medição de cada fator é guardada pela
    chave natural, como a do alerta.
    """

    __tablename__ = "fatores_alerta"

    alerta_id: Mapped[UUID] = mapped_column(_cascata("alertas.id"), primary_key=True)
    posicao: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    descricao: Mapped[str] = mapped_column(Text)
    severidade: Mapped[Severidade] = mapped_column(_enum(Severidade))
    codigo_estacao: Mapped[int] = mapped_column(_cascata(_CODIGO_ESTACAO))
    gatilho_grandeza: Mapped[Grandeza | None] = mapped_column(_enum(Grandeza))
    gatilho_data_hora_utc: Mapped[datetime | None] = mapped_column(DataHoraUtc())
    gatilho_origem: Mapped[OrigemDado | None] = mapped_column(_enum(OrigemDado))


class UsuarioModelo(Base):
    __tablename__ = "usuarios"
    __table_args__ = (UniqueConstraint("email", name="uq_usuarios_email"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    nome: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254))
    criado_em: Mapped[datetime] = mapped_column(DataHoraUtc())
    status: Mapped[StatusUsuario] = mapped_column(_enum(StatusUsuario))


class LocalizacaoModelo(Base):
    """Ponto para onde um local salvo aponta. Apagada junto com o último local que a usa."""

    __tablename__ = "localizacoes"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    nome_local: Mapped[str | None] = mapped_column(String(200))


class LocalSalvoModelo(Base):
    __tablename__ = "locais_salvos"
    __table_args__ = (Index("ix_locais_salvos_usuario_criado", "usuario_id", "criado_em"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    usuario_id: Mapped[UUID] = mapped_column(_cascata(_ID_USUARIO))
    # Sem cascata: a localização só some depois que nenhum local aponta para ela.
    localizacao_id: Mapped[UUID] = mapped_column(ForeignKey("localizacoes.id"), index=True)
    rotulo: Mapped[str] = mapped_column(String(40))
    raio_km: Mapped[float] = mapped_column(Float)
    criado_em: Mapped[datetime] = mapped_column(DataHoraUtc())


class CredencialModelo(Base):
    """Hash da senha, numa tabela à parte de `usuarios` (docs/decisoes.md, decisão 5)."""

    __tablename__ = "credenciais"

    usuario_id: Mapped[UUID] = mapped_column(_cascata(_ID_USUARIO), primary_key=True)
    senha_hash: Mapped[str] = mapped_column(String(255))


class SessaoModelo(Base):
    __tablename__ = "sessoes"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_sessoes_token_hash"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    usuario_id: Mapped[UUID] = mapped_column(_cascata(_ID_USUARIO), index=True)
    # SHA-256 em hexadecimal: 64 caracteres.
    token_hash: Mapped[str] = mapped_column(String(64))
    criada_em: Mapped[datetime] = mapped_column(DataHoraUtc())
    expira_em: Mapped[datetime] = mapped_column(DataHoraUtc(), index=True)


class PreferenciaModelo(Base):
    __tablename__ = "preferencias_notificacao"
    __table_args__ = (
        UniqueConstraint("usuario_id", "canal", name="uq_preferencias_usuario_canal"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    usuario_id: Mapped[UUID] = mapped_column(_cascata(_ID_USUARIO))
    canal: Mapped[CanalNotificacao] = mapped_column(_enum(CanalNotificacao))
    ativa: Mapped[bool] = mapped_column(Boolean)
    severidade_minima: Mapped[Severidade] = mapped_column(_enum(Severidade))


class NotificacaoModelo(Base):
    """Avisos entregues (#209). Saem junto com o usuário, o local ou o alerta."""

    __tablename__ = "notificacoes"
    __table_args__ = (
        Index("ix_notificacoes_local_canal_enviada", "local_id", "canal", "enviada_em"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    usuario_id: Mapped[UUID] = mapped_column(_cascata(_ID_USUARIO), index=True)
    local_id: Mapped[UUID] = mapped_column(_cascata("locais_salvos.id"))
    alerta_id: Mapped[UUID] = mapped_column(_cascata("alertas.id"), index=True)
    canal: Mapped[CanalNotificacao] = mapped_column(_enum(CanalNotificacao))
    severidade: Mapped[Severidade] = mapped_column(_enum(Severidade))
    enviada_em: Mapped[datetime] = mapped_column(DataHoraUtc())
