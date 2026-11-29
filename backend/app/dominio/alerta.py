"""Regras de alerta e alertas (docs/diagramas-de-classe-ana.md, seção 4).

A ANA não fornece cotas de alerta nem severidade: isso é regra do TaPoo, configurada
por estação. Cada regra é uma estratégia (padrão Strategy) que avalia evidências
coletadas e devolve uma `Severidade`; o `AvaliadorAlertas` combina as regras.
"""

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from app.dominio.enums import Grandeza, Severidade, StatusAlerta, TipoRegraAlerta
from app.dominio.erros import DadoInvalido
from app.dominio.geografia import Coordenada
from app.dominio.medicao import Medicao, PrevisaoChuva, SerieTemporal
from app.dominio.tempo import agora_utc, exigir_utc

_ROTULO_ATENCAO = "atenção"

# Idade máxima da última leitura para ela valer como estado atual da estação. A
# telemetria da ANA transmite a cada 15 min a 1 h; sem leitura nesse prazo, a regra fica
# "sem dados" em vez de avaliar uma situação que pode ter mudado.
VALIDADE_LEITURA = timedelta(hours=6)

# Quanto uma leitura pode estar à frente de `agora` e ainda valer. Cobre diferença de
# relógio e o caso de um horário em UTC tratado como horário de Brasília (UTC-3). Uma
# leitura mais adiantada que isso é tratada como erro da fonte e ignorada.
TOLERANCIA_RELOGIO = timedelta(hours=3)


@dataclass(frozen=True, slots=True)
class ContextoAvaliacao:
    """Dados já coletados que as regras usam para avaliar uma estação."""

    series: Mapping[Grandeza, SerieTemporal]
    agora: datetime
    previsoes_chuva: tuple[PrevisaoChuva, ...] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "agora", exigir_utc(self.agora, "agora"))
        if self.previsoes_chuva is not None:
            object.__setattr__(self, "previsoes_chuva", tuple(self.previsoes_chuva))


@dataclass(frozen=True, slots=True)
class LimitesClassificacao:
    """Limites de severidade que podem ser apresentados ao usuário."""

    grandeza: Grandeza
    tipo: TipoRegraAlerta
    descricao: str
    unidade: str
    atencao: float
    alerta: float
    # `None` quando a regra não tem um limite de emergência (ex.: estação sem cota de
    # inundação oficial); a regra então chega no máximo a ALERTA.
    emergencia: float | None
    janela_horas: float | None = None


class RegraAlerta(ABC):
    validade_leitura: timedelta = VALIDADE_LEITURA
    tolerancia_relogio: timedelta = TOLERANCIA_RELOGIO

    def __init__(self, codigo_estacao: int, *, id: int | None = None, ativa: bool = True) -> None:
        self.id = id
        self.codigo_estacao = codigo_estacao
        self.ativa = ativa

    @property
    @abstractmethod
    def grandeza(self) -> Grandeza:
        """Grandeza associada à regra."""

    @property
    def usa_serie(self) -> bool:
        """Se a regra também precisa de uma série observada da estação."""
        return True

    @abstractmethod
    def avaliar(self, entrada: SerieTemporal | ContextoAvaliacao) -> Severidade: ...

    @abstractmethod
    def descrever(
        self, severidade: Severidade, entrada: SerieTemporal | ContextoAvaliacao
    ) -> str: ...

    @abstractmethod
    def limites(self) -> LimitesClassificacao:
        """Expõe os limites configurados sem acoplar a API à regra concreta."""

    def possui_dados(self, entrada: SerieTemporal | ContextoAvaliacao) -> bool:
        if isinstance(entrada, ContextoAvaliacao) and self.grandeza not in entrada.series:
            return False
        return not self._serie(entrada).vazia()

    def medicao_gatilho(self, entrada: SerieTemporal | ContextoAvaliacao) -> Medicao | None:
        return self._serie(entrada).ultimo()

    def _serie(self, entrada: SerieTemporal | ContextoAvaliacao) -> SerieTemporal:
        serie = (
            entrada.series.get(self.grandeza) if isinstance(entrada, ContextoAvaliacao) else entrada
        )
        if serie is None:
            raise DadoInvalido(f"série de {self.grandeza} ausente")
        self._validar_serie(serie)
        if isinstance(entrada, ContextoAvaliacao):
            return self._recente(serie, entrada.agora)
        return serie

    def _janela_avaliacao(self) -> timedelta:
        """Período antes de `agora` cujas leituras a regra considera."""
        return self.validade_leitura

    def _recente(self, serie: SerieTemporal, agora: datetime) -> SerieTemporal:
        """Leituras da janela que termina em `agora`; vazia se a última for antiga demais.

        Uma leitura posterior a `agora` até `tolerancia_relogio` (relógios ou fusos
        diferentes entre a fonte e o servidor) não é descartada: a janela termina no que
        vier por último. Leituras mais adiantadas que isso são ignoradas.
        """
        limite_futuro = agora + self.tolerancia_relogio
        validas = [m for m in serie.medicoes if m.data_hora_utc <= limite_futuro]
        if not validas or validas[-1].data_hora_utc < agora - self.validade_leitura:
            return SerieTemporal(serie.codigo_estacao, serie.grandeza, [])
        fim = max(agora, validas[-1].data_hora_utc)
        inicio = fim - self._janela_avaliacao()
        # Início aberto, como em `SerieTemporal.acumulado`: 24 h são (fim - 24 h, fim].
        return SerieTemporal(
            serie.codigo_estacao,
            serie.grandeza,
            [m for m in validas if inicio < m.data_hora_utc],
        )

    def _validar_serie(self, serie: SerieTemporal) -> None:
        if serie.codigo_estacao != self.codigo_estacao or serie.grandeza != self.grandeza:
            raise DadoInvalido(f"{type(self).__name__} não se aplica a esta série")


def _classificar(valor: float, limites: Sequence[tuple[float, Severidade]]) -> Severidade:
    """Devolve a severidade do maior limite atingido (limites em ordem crescente)."""
    resultado = Severidade.NORMAL
    for limite, severidade in limites:
        if valor >= limite:
            resultado = severidade
    return resultado


def _validar_crescente(*limites: float) -> None:
    if list(limites) != sorted(limites) or len(set(limites)) != len(limites):
        raise DadoInvalido("limites precisam ser estritamente crescentes")


class RegraCotaReferencia(RegraAlerta):
    """Compara o nível mais recente com as cotas de atenção, alerta e inundação.

    A cota de inundação é opcional: muitas estações só têm cotas de atenção e alerta
    publicadas (como as de permanência 10 % e 5 % dos boletins da Sala de Situação da
    ANA). Sem ela, a regra não afirma inundação e chega no máximo a ALERTA.
    """

    def __init__(
        self,
        codigo_estacao: int,
        cota_atencao_cm: float,
        cota_alerta_cm: float,
        cota_inundacao_cm: float | None = None,
        *,
        id: int | None = None,
        ativa: bool = True,
    ) -> None:
        super().__init__(codigo_estacao, id=id, ativa=ativa)
        _validar_crescente(
            cota_atencao_cm,
            cota_alerta_cm,
            *(() if cota_inundacao_cm is None else (cota_inundacao_cm,)),
        )
        self.cota_atencao_cm = cota_atencao_cm
        self.cota_alerta_cm = cota_alerta_cm
        self.cota_inundacao_cm = cota_inundacao_cm

    @property
    def grandeza(self) -> Grandeza:
        return Grandeza.NIVEL

    def avaliar(self, entrada: SerieTemporal | ContextoAvaliacao) -> Severidade:
        serie = self._serie(entrada)
        ultimo = serie.ultimo()
        if ultimo is None:
            return Severidade.NORMAL
        limites = [
            (self.cota_atencao_cm, Severidade.ATENCAO),
            (self.cota_alerta_cm, Severidade.ALERTA),
        ]
        if self.cota_inundacao_cm is not None:
            limites.append((self.cota_inundacao_cm, Severidade.EMERGENCIA))
        return _classificar(ultimo.valor, limites)

    def limites(self) -> LimitesClassificacao:
        return LimitesClassificacao(
            grandeza=self.grandeza,
            tipo=TipoRegraAlerta.COTA,
            descricao="Cotas de referência do nível do rio",
            unidade="cm",
            atencao=self.cota_atencao_cm,
            alerta=self.cota_alerta_cm,
            emergencia=self.cota_inundacao_cm,
        )

    def descrever(self, severidade: Severidade, entrada: SerieTemporal | ContextoAvaliacao) -> str:
        serie = self._serie(entrada)
        ultimo = serie.ultimo()
        if ultimo is None:
            return "Nível do rio sem leitura"

        if severidade is Severidade.NORMAL:
            return (
                f"Rio abaixo da cota de {_ROTULO_ATENCAO} ({ultimo.valor:.0f} cm, "
                f"limite {self.cota_atencao_cm:.0f} cm)"
            )

        cotas = {
            Severidade.ATENCAO: (_ROTULO_ATENCAO, self.cota_atencao_cm),
            Severidade.ALERTA: ("alerta", self.cota_alerta_cm),
        }
        if self.cota_inundacao_cm is not None:
            cotas[Severidade.EMERGENCIA] = ("inundação", self.cota_inundacao_cm)
        nome_cota, valor_cota = cotas[severidade]
        return (
            f"Rio acima da cota de {nome_cota} ({ultimo.valor:.0f} cm, limite {valor_cota:.0f} cm)"
        )


class RegraChuvaAcumulada(RegraAlerta):
    """Compara a chuva acumulada na janela com limites moderado, alto e extremo."""

    def __init__(
        self,
        codigo_estacao: int,
        janela: timedelta,
        limite_moderado_mm: float,
        limite_alto_mm: float,
        limite_extremo_mm: float,
        *,
        id: int | None = None,
        ativa: bool = True,
    ) -> None:
        super().__init__(codigo_estacao, id=id, ativa=ativa)
        if janela <= timedelta(0):
            raise DadoInvalido("janela precisa ser positiva")
        _validar_crescente(limite_moderado_mm, limite_alto_mm, limite_extremo_mm)
        self.janela = janela
        self.limite_moderado_mm = limite_moderado_mm
        self.limite_alto_mm = limite_alto_mm
        self.limite_extremo_mm = limite_extremo_mm

    @property
    def grandeza(self) -> Grandeza:
        return Grandeza.CHUVA

    def _janela_avaliacao(self) -> timedelta:
        return self.janela

    def avaliar(self, entrada: SerieTemporal | ContextoAvaliacao) -> Severidade:
        serie = self._serie(entrada)
        return _classificar(
            serie.acumulado(self.janela),
            [
                (self.limite_moderado_mm, Severidade.ATENCAO),
                (self.limite_alto_mm, Severidade.ALERTA),
                (self.limite_extremo_mm, Severidade.EMERGENCIA),
            ],
        )

    def limites(self) -> LimitesClassificacao:
        return LimitesClassificacao(
            grandeza=self.grandeza,
            tipo=TipoRegraAlerta.CHUVA_ACUMULADA,
            descricao="Limites de chuva acumulada",
            unidade="mm",
            atencao=self.limite_moderado_mm,
            alerta=self.limite_alto_mm,
            emergencia=self.limite_extremo_mm,
            janela_horas=self.janela.total_seconds() / 3600,
        )

    def descrever(self, severidade: Severidade, entrada: SerieTemporal | ContextoAvaliacao) -> str:
        serie = self._serie(entrada)
        horas = self.janela.total_seconds() / 3600
        limites = {
            Severidade.NORMAL: (_ROTULO_ATENCAO, self.limite_moderado_mm),
            Severidade.ATENCAO: (_ROTULO_ATENCAO, self.limite_moderado_mm),
            Severidade.ALERTA: ("alerta", self.limite_alto_mm),
            Severidade.EMERGENCIA: ("emergência", self.limite_extremo_mm),
        }
        nome_limite, valor_limite = limites[severidade]
        return (
            f"Chuva acumulada de {serie.acumulado(self.janela):.1f} mm em {horas:.0f} h "
            f"(limite de {nome_limite}: {valor_limite:.1f} mm)"
        )


class RegraChuvaPrevisao(RegraAlerta):
    """Compara a chuva prevista na janela com limiares moderado, alto e extremo."""

    def __init__(
        self,
        codigo_estacao: int,
        coordenada: Coordenada,
        janela: timedelta,
        limite_moderado_mm: float,
        limite_alto_mm: float,
        limite_extremo_mm: float,
        *,
        id: int | None = None,
        ativa: bool = True,
    ) -> None:
        super().__init__(codigo_estacao, id=id, ativa=ativa)
        if janela <= timedelta(0):
            raise DadoInvalido("janela precisa ser positiva")
        _validar_crescente(limite_moderado_mm, limite_alto_mm, limite_extremo_mm)
        self.coordenada = coordenada
        self.janela = janela
        self.limite_moderado_mm = limite_moderado_mm
        self.limite_alto_mm = limite_alto_mm
        self.limite_extremo_mm = limite_extremo_mm

    @property
    def grandeza(self) -> Grandeza:
        return Grandeza.CHUVA

    @property
    def usa_serie(self) -> bool:
        return False

    def possui_dados(self, entrada: SerieTemporal | ContextoAvaliacao) -> bool:
        return isinstance(entrada, ContextoAvaliacao) and bool(entrada.previsoes_chuva)

    def avaliar(self, entrada: SerieTemporal | ContextoAvaliacao) -> Severidade:
        contexto = self._contexto(entrada)
        return _classificar(
            self._chuva_prevista(contexto),
            [
                (self.limite_moderado_mm, Severidade.ATENCAO),
                (self.limite_alto_mm, Severidade.ALERTA),
                (self.limite_extremo_mm, Severidade.EMERGENCIA),
            ],
        )

    def descrever(self, severidade: Severidade, entrada: SerieTemporal | ContextoAvaliacao) -> str:
        contexto = self._contexto(entrada)
        horas = self.janela.total_seconds() / 3600
        return f"Chuva prevista de {self._chuva_prevista(contexto):.1f} mm em {horas:.0f} h"

    def limites(self) -> LimitesClassificacao:
        return LimitesClassificacao(
            grandeza=self.grandeza,
            tipo=TipoRegraAlerta.CHUVA_PREVISTA,
            descricao="Limites de chuva prevista",
            unidade="mm",
            atencao=self.limite_moderado_mm,
            alerta=self.limite_alto_mm,
            emergencia=self.limite_extremo_mm,
            janela_horas=self.janela.total_seconds() / 3600,
        )

    def medicao_gatilho(self, entrada: SerieTemporal | ContextoAvaliacao) -> Medicao | None:
        return None

    def _contexto(self, entrada: SerieTemporal | ContextoAvaliacao) -> ContextoAvaliacao:
        if not isinstance(entrada, ContextoAvaliacao):
            raise DadoInvalido("RegraChuvaPrevisao exige um ContextoAvaliacao")
        return entrada

    def _chuva_prevista(self, contexto: ContextoAvaliacao) -> float:
        fim = contexto.agora + self.janela
        return sum(
            previsao.chuva_mm
            for previsao in contexto.previsoes_chuva or ()
            if contexto.agora <= previsao.data_hora_utc <= fim
        )


@dataclass(frozen=True, slots=True)
class FatorAvaliacao:
    """Motivo individual que contribuiu para a avaliação hidrológica."""

    descricao: str
    severidade: Severidade
    codigo_estacao: int
    medicao_gatilho: Medicao | None


@dataclass(frozen=True, slots=True)
class AvaliacaoDeSituacao:
    """Resultado agregado; em empates, preserva a ordem original das regras."""

    fatores: tuple[FatorAvaliacao, ...] = ()
    # Regras de série observada que não tinham leitura recente; com alguma, a avaliação
    # não basta para dizer que a situação normalizou.
    regras_sem_dados: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "fatores",
            tuple(sorted(self.fatores, key=lambda fator: -fator.severidade.nivel)),
        )

    @property
    def severidade(self) -> Severidade:
        return max((fator.severidade for fator in self.fatores), default=Severidade.NORMAL)

    @property
    def mensagem(self) -> str:
        return "; ".join(fator.descricao for fator in self.fatores)

    @property
    def fator_mais_grave(self) -> FatorAvaliacao | None:
        return self.fatores[0] if self.fatores else None


@dataclass(slots=True)
class Alerta:
    codigo_estacao: int
    severidade: Severidade
    mensagem: str
    emitido_em: datetime
    medicao_gatilho: Medicao | None = None
    status: StatusAlerta = StatusAlerta.ATIVO
    encerrado_em: datetime | None = None
    id: UUID = field(default_factory=uuid4)
    fatores: tuple[FatorAvaliacao, ...] = ()

    def __post_init__(self) -> None:
        if self.severidade is Severidade.NORMAL:
            raise DadoInvalido("alerta não pode ser emitido com severidade NORMAL")
        self.emitido_em = exigir_utc(self.emitido_em, "emitido_em")

    @property
    def ativo(self) -> bool:
        return self.status is StatusAlerta.ATIVO

    def escalar(
        self,
        nova: Severidade,
        mensagem: str,
        gatilho: Medicao | None,
        fatores: tuple[FatorAvaliacao, ...],
    ) -> None:
        """Eleva a severidade. Alertas não são rebaixados: só encerram ao normalizar."""
        if not self.ativo:
            raise DadoInvalido("não é possível escalar um alerta encerrado")
        if nova <= self.severidade:
            raise DadoInvalido(f"{nova} não é mais grave que {self.severidade}")
        self.severidade = nova
        self.atualizar_motivos(mensagem, gatilho, fatores)

    def atualizar_motivos(
        self,
        mensagem: str,
        gatilho: Medicao | None,
        fatores: tuple[FatorAvaliacao, ...],
    ) -> bool:
        """Atualiza a explicação sem alterar a severidade e informa se algo mudou."""
        if not self.ativo:
            raise ValueError("não é possível atualizar um alerta encerrado")
        alterado = (
            self.mensagem != mensagem or self.medicao_gatilho != gatilho or self.fatores != fatores
        )
        if alterado:
            self.mensagem = mensagem
            self.medicao_gatilho = gatilho
            self.fatores = fatores
        return alterado

    def encerrar(self, quando: datetime) -> None:
        if not self.ativo:
            raise DadoInvalido("alerta já encerrado")
        quando = exigir_utc(quando, "quando")
        if quando < self.emitido_em:
            raise DadoInvalido("encerramento anterior à emissão")
        self.status = StatusAlerta.ENCERRADO
        self.encerrado_em = quando


class AvaliadorAlertas:
    """Aplica as regras ativas de uma estação e decide o que fazer com o alerta ativo."""

    def __init__(self, regras: Sequence[RegraAlerta]) -> None:
        self.regras = [r for r in regras if r.ativa]

    def avaliar(
        self,
        series: Mapping[Grandeza, SerieTemporal],
        ativo: Alerta | None,
        agora: datetime,
        previsoes_chuva: Sequence[PrevisaoChuva] | None = None,
    ) -> Alerta | None:
        """Devolve o alerta criado/alterado/encerrado, ou None se nada mudou."""
        resultado = self.avaliar_regras(series, previsoes_chuva, agora)
        severidade = resultado.severidade

        if severidade is Severidade.NORMAL:
            if ativo is None or not ativo.ativo:
                return None
            if resultado.regras_sem_dados:
                # Estação sem leitura recente (pane, falta de energia, cheia que danificou
                # o equipamento): manter o alerta em vez de declarar normalidade.
                return None
            ativo.encerrar(agora)
            return ativo

        fator = resultado.fator_mais_grave
        if fator is None:
            raise RuntimeError("avaliação não normal precisa conter ao menos um fator")

        if ativo is None or not ativo.ativo:
            return Alerta(
                fator.codigo_estacao,
                severidade,
                resultado.mensagem,
                emitido_em=agora,
                medicao_gatilho=fator.medicao_gatilho,
                fatores=resultado.fatores,
            )

        if severidade > ativo.severidade:
            ativo.escalar(
                severidade,
                resultado.mensagem,
                fator.medicao_gatilho,
                resultado.fatores,
            )
            return ativo
        if ativo.atualizar_motivos(
            resultado.mensagem,
            fator.medicao_gatilho,
            resultado.fatores,
        ):
            return ativo
        return None

    def avaliar_regras(
        self,
        series: Mapping[Grandeza, SerieTemporal],
        previsoes_chuva: Sequence[PrevisaoChuva] | None = None,
        agora: datetime | None = None,
    ) -> AvaliacaoDeSituacao:
        """Avalia regras ativas e devolve os fatores que contribuem para a situação."""
        contexto = ContextoAvaliacao(
            series,
            agora or agora_utc(),
            tuple(previsoes_chuva) if previsoes_chuva is not None else None,
        )
        fatores = []
        sem_dados = 0
        for regra in self.regras:
            if not regra.possui_dados(contexto):
                # A previsão é complementar: sem ela, as regras observadas ainda decidem.
                if regra.usa_serie:
                    sem_dados += 1
                continue
            severidade = regra.avaliar(contexto)
            if severidade > Severidade.NORMAL:
                fatores.append(
                    FatorAvaliacao(
                        regra.descrever(severidade, contexto),
                        severidade,
                        regra.codigo_estacao,
                        regra.medicao_gatilho(contexto),
                    )
                )
        return AvaliacaoDeSituacao(tuple(fatores), regras_sem_dados=sem_dados)
