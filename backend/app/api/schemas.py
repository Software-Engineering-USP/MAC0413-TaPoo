"""Esquemas de entrada e de resposta da API.

O domínio não é serializado diretamente: estes modelos definem o contrato público e
isolam o frontend de mudanças internas.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field

from app.aplicacao.autenticacao import SessaoAberta
from app.dominio.alerta import (
    Alerta,
    FatorAvaliacao,
    LimitesClassificacao,
)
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
    TipoRegraAlerta,
)
from app.dominio.local_salvo import (
    RAIO_MAXIMO_KM,
    RAIO_PADRAO_KM,
    TAMANHO_MAXIMO_NOME_LOCAL,
    TAMANHO_MAXIMO_ROTULO,
    LocalSalvo,
)
from app.dominio.medicao import Medicao, SerieTemporal
from app.dominio.normal_climatologica import ChuvaMensal, ClassificacaoChuva
from app.dominio.periodo import Periodo
from app.dominio.preferencia import SEVERIDADE_MINIMA_PADRAO, PreferenciaDeNotificacao
from app.dominio.sessao import TAMANHO_MAXIMO_SENHA
from app.dominio.situacao import SituacaoEstacao, SituacaoLocal, SituacaoMunicipio
from app.dominio.usuario import TAMANHO_MAXIMO_EMAIL, TAMANHO_MAXIMO_NOME, Usuario


class FatorAvaliacaoOut(BaseModel):
    descricao: str
    severidade: Severidade
    severidade_rotulo: str

    @classmethod
    def de(cls, fator: FatorAvaliacao) -> "FatorAvaliacaoOut":
        return cls(
            descricao=fator.descricao,
            severidade=fator.severidade,
            severidade_rotulo=fator.severidade.rotulo,
        )


class AlertaOut(BaseModel):
    id: UUID
    codigo_estacao: int
    severidade: Severidade
    severidade_rotulo: str
    status: StatusAlerta
    mensagem: str
    fatores: list[FatorAvaliacaoOut]
    emitido_em: datetime
    encerrado_em: datetime | None

    @classmethod
    def de(cls, alerta: Alerta) -> "AlertaOut":
        return cls(
            id=alerta.id,
            codigo_estacao=alerta.codigo_estacao,
            severidade=alerta.severidade,
            severidade_rotulo=alerta.severidade.rotulo,
            fatores=[FatorAvaliacaoOut.de(fator) for fator in alerta.fatores],
            status=alerta.status,
            mensagem=alerta.mensagem,
            emitido_em=alerta.emitido_em,
            encerrado_em=alerta.encerrado_em,
        )


class EstacaoOut(BaseModel):
    codigo: int
    nome: str
    tipo: TipoEstacao
    latitude: float
    longitude: float
    uf: str
    municipio: str
    rio: str | None
    operando: bool
    telemetrica: bool
    provedor_leituras: ProvedorLeituras | None = Field(
        description=(
            "Quem publica as leituras da estação. `null` para estação não telemétrica, "
            "que não tem leituras a buscar."
        )
    )
    leituras_integradas: bool = Field(
        description=(
            "Falso quando o app ainda não busca as leituras do provedor da estação. "
            "Nesse caso `/medicoes` e `/chuva-mensal` respondem 409."
        )
    )
    grandezas: list[Grandeza]
    severidade: Severidade
    severidade_rotulo: str
    alerta: AlertaOut | None

    @classmethod
    def de(cls, situacao: SituacaoEstacao) -> "EstacaoOut":
        estacao = situacao.estacao
        return cls(
            codigo=estacao.codigo,
            nome=estacao.nome,
            tipo=estacao.tipo,
            latitude=estacao.coordenada.latitude,
            longitude=estacao.coordenada.longitude,
            uf=estacao.municipio.uf,
            municipio=estacao.municipio.nome,
            rio=estacao.rio,
            operando=estacao.operando,
            telemetrica=estacao.telemetrica,
            provedor_leituras=estacao.provedor_leituras,
            leituras_integradas=situacao.leituras_integradas,
            grandezas=[g for g in Grandeza if estacao.mede(g)],
            severidade=situacao.severidade,
            severidade_rotulo=situacao.severidade.rotulo,
            alerta=AlertaOut.de(situacao.alerta) if situacao.alerta is not None else None,
        )


class EstacaoProximaOut(EstacaoOut):
    distancia_km: float

    @classmethod
    def com_distancia(cls, situacao: SituacaoEstacao, distancia_km: float) -> "EstacaoProximaOut":
        return cls(**EstacaoOut.de(situacao).model_dump(), distancia_km=round(distancia_km, 2))


class MedicaoOut(BaseModel):
    data_hora_utc: datetime
    valor: float
    consistencia: NivelConsistencia
    status_fonte: str | None
    origem: OrigemDado
    atualizado_na_fonte_em: datetime | None

    @classmethod
    def de(cls, medicao: Medicao) -> "MedicaoOut":
        return cls(
            data_hora_utc=medicao.data_hora_utc,
            valor=medicao.valor,
            consistencia=medicao.consistencia,
            status_fonte=medicao.status_fonte,
            origem=medicao.origem,
            atualizado_na_fonte_em=medicao.atualizado_na_fonte_em,
        )


class LimiteEstacaoOut(BaseModel):
    grandeza: Grandeza
    tipo: TipoRegraAlerta
    descricao: str
    unidade: str
    janela_horas: float | None
    atencao: float
    alerta: float
    # null quando a regra não tem limite de emergência (cota de inundação não publicada).
    emergencia: float | None

    @classmethod
    def de(cls, limites: LimitesClassificacao) -> "LimiteEstacaoOut":
        return cls(
            grandeza=limites.grandeza,
            tipo=limites.tipo,
            descricao=limites.descricao,
            unidade=limites.unidade,
            janela_horas=limites.janela_horas,
            atencao=limites.atencao,
            alerta=limites.alerta,
            emergencia=limites.emergencia,
        )


class SerieOut(BaseModel):
    codigo_estacao: int
    grandeza: Grandeza
    grandeza_rotulo: str
    unidade: str
    inicio: datetime
    fim: datetime
    medicoes: list[MedicaoOut]

    @classmethod
    def de(cls, serie: SerieTemporal, periodo: Periodo) -> "SerieOut":
        return cls(
            codigo_estacao=serie.codigo_estacao,
            grandeza=serie.grandeza,
            grandeza_rotulo=serie.grandeza.rotulo,
            unidade=serie.unidade(),
            inicio=periodo.inicio,
            fim=periodo.fim,
            medicoes=[MedicaoOut.de(m) for m in serie.medicoes],
        )


class SituacaoMunicipioOut(BaseModel):
    uf: str
    municipio: str
    severidade: Severidade
    severidade_rotulo: str
    estacoes: list[EstacaoOut]

    @classmethod
    def de(cls, situacao: SituacaoMunicipio) -> "SituacaoMunicipioOut":
        return cls(
            uf=situacao.municipio.uf,
            municipio=situacao.municipio.nome,
            severidade=situacao.severidade,
            severidade_rotulo=situacao.severidade.rotulo,
            estacoes=[EstacaoOut.de(s) for s in situacao.estacoes],
        )


class NormalReferenciaOut(BaseModel):
    """Estação do INMET cuja normal serve de régua para a chuva da estação da ANA."""

    codigo: int
    nome: str
    uf: str
    latitude: float
    longitude: float
    distancia_km: float
    fonte: str = "INMET - Normais Climatológicas 1991-2020"


class ChuvaMensalOut(BaseModel):
    codigo_estacao: int
    ano: int
    mes: int
    acumulado_mm: float
    medicoes: int
    normal_mm: float
    percentual: float | None
    classificacao: ClassificacaoChuva
    classificacao_rotulo: str
    atualizado: bool
    referencia: NormalReferenciaOut

    @classmethod
    def de(cls, chuva: ChuvaMensal) -> "ChuvaMensalOut":
        referencia = chuva.referencia
        percentual = chuva.percentual
        return cls(
            codigo_estacao=chuva.codigo_estacao,
            ano=chuva.ano,
            mes=chuva.mes,
            acumulado_mm=round(chuva.acumulado_mm, 1),
            medicoes=chuva.medicoes,
            normal_mm=chuva.normal_mm or 0.0,
            percentual=None if percentual is None else round(percentual, 1),
            classificacao=chuva.classificacao,
            classificacao_rotulo=chuva.classificacao.rotulo,
            atualizado=chuva.atualizado,
            referencia=NormalReferenciaOut(
                codigo=referencia.codigo,
                nome=referencia.nome,
                uf=referencia.uf,
                latitude=referencia.coordenada.latitude,
                longitude=referencia.coordenada.longitude,
                distancia_km=round(chuva.distancia_km, 1),
            ),
        )


# --- Contas -----------------------------------------------------------------------
# Os limites de tamanho também estão aqui para o FastAPI recusar corpos absurdos antes
# de chegar ao domínio, que faz a validação completa (formato do email, senha mínima).


class CadastroIn(BaseModel):
    nome: str = Field(min_length=1, max_length=TAMANHO_MAXIMO_NOME)
    email: str = Field(min_length=3, max_length=TAMANHO_MAXIMO_EMAIL)
    senha: str = Field(min_length=1, max_length=TAMANHO_MAXIMO_SENHA)


class LoginIn(BaseModel):
    email: str = Field(min_length=1, max_length=TAMANHO_MAXIMO_EMAIL)
    senha: str = Field(min_length=1, max_length=TAMANHO_MAXIMO_SENHA)


class UsuarioOut(BaseModel):
    id: UUID
    nome: str
    email: str
    status: StatusUsuario
    criado_em: datetime

    @classmethod
    def de(cls, usuario: Usuario) -> "UsuarioOut":
        return cls(
            id=usuario.id,
            nome=usuario.nome,
            email=usuario.email,
            status=usuario.status,
            criado_em=usuario.criado_em,
        )


class SessaoOut(BaseModel):
    """Envie `token` no cabeçalho `Authorization: Bearer <token>`."""

    token: str
    tipo: str = "Bearer"
    expira_em: datetime
    usuario: UsuarioOut

    @classmethod
    def de(cls, sessao: SessaoAberta) -> "SessaoOut":
        return cls(
            token=sessao.token, expira_em=sessao.expira_em, usuario=UsuarioOut.de(sessao.usuario)
        )


# --- Locais salvos ------------------------------------------------------------------

Rotulo = Annotated[str, Field(min_length=1, max_length=TAMANHO_MAXIMO_ROTULO)]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
RaioKm = Annotated[float, Field(gt=0, le=RAIO_MAXIMO_KM)]
NomeLocal = Annotated[str, Field(min_length=1, max_length=TAMANHO_MAXIMO_NOME_LOCAL)]


class LocalSalvoIn(BaseModel):
    rotulo: Rotulo
    latitude: Latitude
    longitude: Longitude
    raio_km: RaioKm = RAIO_PADRAO_KM
    nome_local: NomeLocal | None = None


class LocalSalvoPatch(BaseModel):
    """Só os campos enviados mudam. `latitude` e `longitude` vão juntas; `nome_local: null`
    apaga o nome do lugar."""

    rotulo: Rotulo | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    raio_km: RaioKm | None = None
    nome_local: NomeLocal | None = None


class SituacaoLocalOut(BaseModel):
    """Pior situação entre as estações no raio; `severidade` é `null` sem estações."""

    severidade: Severidade | None
    severidade_rotulo: str | None
    quantidade_estacoes: int
    estacoes: list[EstacaoProximaOut]

    @classmethod
    def de(cls, situacao: SituacaoLocal) -> "SituacaoLocalOut":
        centro = situacao.local.localizacao.coordenada
        severidade = situacao.severidade
        return cls(
            severidade=severidade,
            severidade_rotulo=severidade.rotulo if severidade is not None else None,
            quantidade_estacoes=len(situacao.estacoes),
            estacoes=[
                EstacaoProximaOut.com_distancia(s, centro.distancia_km(s.estacao.coordenada))
                for s in situacao.estacoes
            ],
        )


class LocalSalvoOut(BaseModel):
    id: UUID
    rotulo: str
    latitude: float
    longitude: float
    nome_local: str | None
    raio_km: float
    criado_em: datetime
    situacao: SituacaoLocalOut

    @classmethod
    def de(cls, situacao: SituacaoLocal) -> "LocalSalvoOut":
        local: LocalSalvo = situacao.local
        return cls(
            id=local.id,
            rotulo=local.rotulo,
            latitude=local.localizacao.latitude,
            longitude=local.localizacao.longitude,
            nome_local=local.localizacao.nome_local,
            raio_km=local.raio_km,
            criado_em=local.criado_em,
            situacao=SituacaoLocalOut.de(situacao),
        )


# --- Preferências de notificação ----------------------------------------------------


class PreferenciaIn(BaseModel):
    ativa: bool
    severidade_minima: Severidade = SEVERIDADE_MINIMA_PADRAO


class PreferenciaOut(BaseModel):
    canal: CanalNotificacao
    ativa: bool
    severidade_minima: Severidade
    severidade_minima_rotulo: str

    @classmethod
    def de(cls, preferencia: PreferenciaDeNotificacao) -> "PreferenciaOut":
        return cls(
            canal=preferencia.canal,
            ativa=preferencia.ativa,
            severidade_minima=preferencia.severidade_minima,
            severidade_minima_rotulo=preferencia.severidade_minima.rotulo,
        )


class CicloOut(BaseModel):
    """Resposta de `POST /interno/ciclo`: o ciclo foi agendado ou já estava rodando."""

    ciclo: Annotated[
        str,
        Field(
            description="`agendado` (roda logo após a resposta) ou `em_andamento`.",
            pattern="^(agendado|em_andamento)$",
        ),
    ]
