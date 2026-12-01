"""Situação atual de estações e municípios: o que o mapa e a página do município mostram.

A situação de uma estação é a severidade do seu alerta ativo (ou NORMAL, sem alerta).
A de um município é a pior situação entre as suas estações, e a de um local salvo, a pior
entre as estações dentro do raio dele.
"""

from dataclasses import dataclass

from app.dominio.alerta import Alerta
from app.dominio.enums import Severidade
from app.dominio.erros import DadoInvalido
from app.dominio.estacao import Estacao
from app.dominio.local_salvo import LocalSalvo
from app.dominio.municipio import Municipio


@dataclass(frozen=True, slots=True)
class SituacaoEstacao:
    estacao: Estacao
    alerta: Alerta | None = None
    # Falso quando nenhuma fonte configurada busca as leituras do provedor da estação
    # (#242): o app não tem como saber se ela transmitiu.
    leituras_integradas: bool = True

    def __post_init__(self) -> None:
        if self.alerta is None:
            return
        if self.alerta.codigo_estacao != self.estacao.codigo:
            raise DadoInvalido("alerta pertence a outra estação")
        if not self.alerta.ativo:
            raise DadoInvalido("situação atual só considera alertas ativos")

    @property
    def severidade(self) -> Severidade:
        return self.alerta.severidade if self.alerta is not None else Severidade.NORMAL


@dataclass(frozen=True, slots=True)
class SituacaoMunicipio:
    municipio: Municipio
    estacoes: tuple[SituacaoEstacao, ...]

    def __post_init__(self) -> None:
        if not self.estacoes:
            raise DadoInvalido("município sem estações não tem situação")
        if any(s.estacao.municipio != self.municipio for s in self.estacoes):
            raise DadoInvalido(f"há estações de fora de {self.municipio}")
        # Da mais grave para a menos grave; empate pelo código, para ordem estável.
        ordenadas = sorted(self.estacoes, key=lambda s: (-s.severidade.nivel, s.estacao.codigo))
        object.__setattr__(self, "estacoes", tuple(ordenadas))

    @property
    def severidade(self) -> Severidade:
        return self.estacoes[0].severidade

    @property
    def alertas(self) -> list[Alerta]:
        return [s.alerta for s in self.estacoes if s.alerta is not None]


@dataclass(frozen=True, slots=True)
class SituacaoLocal:
    """Situação de um local salvo: a pior entre as estações dentro do raio.

    Sem estações no raio, não há situação a mostrar (`severidade` é `None`), o que é
    diferente de "tudo normal".
    """

    local: LocalSalvo
    estacoes: tuple[SituacaoEstacao, ...] = ()

    def __post_init__(self) -> None:
        if any(not self.local.contem(s.estacao.coordenada) for s in self.estacoes):
            raise DadoInvalido(f"há estações fora do raio de {self.local.rotulo}")
        ordenadas = sorted(self.estacoes, key=lambda s: (-s.severidade.nivel, s.estacao.codigo))
        object.__setattr__(self, "estacoes", tuple(ordenadas))

    @property
    def severidade(self) -> Severidade | None:
        return self.estacoes[0].severidade if self.estacoes else None
