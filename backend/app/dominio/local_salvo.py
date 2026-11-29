"""LocalSalvo e Localizacao (docs/class-diagrams.md, diagrama 2).

Um `LocalSalvo` é um ponto que o usuário acompanha: um rótulo, um raio e a `Localizacao`
para onde aponta. A situação do local é a das estações dentro do raio.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from app.dominio.erros import DadoInvalido
from app.dominio.geografia import Coordenada
from app.dominio.tempo import agora_utc, exigir_utc

TAMANHO_MAXIMO_ROTULO = 40
TAMANHO_MAXIMO_NOME_LOCAL = 200
RAIO_PADRAO_KM = 10.0
RAIO_MAXIMO_KM = 50.0


def _texto(valor: str, campo: str, tamanho_maximo: int) -> str:
    """Junta espaços repetidos e rejeita texto vazio ou longo demais."""
    valor = " ".join(valor.split())
    if not valor:
        raise DadoInvalido(f"{campo} não pode ser vazio")
    if len(valor) > tamanho_maximo:
        raise DadoInvalido(f"{campo} passa de {tamanho_maximo} caracteres")
    return valor


@dataclass(slots=True)
class Localizacao:
    """Um ponto no mapa, com o nome do lugar quando ele é conhecido."""

    coordenada: Coordenada
    nome_local: str | None = None
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if self.nome_local is not None:
            self.nome_local = _texto(self.nome_local, "nome do local", TAMANHO_MAXIMO_NOME_LOCAL)

    @property
    def latitude(self) -> float:
        return self.coordenada.latitude

    @property
    def longitude(self) -> float:
        return self.coordenada.longitude


@dataclass(slots=True)
class LocalSalvo:
    usuario_id: UUID
    rotulo: str
    localizacao: Localizacao
    raio_km: float = RAIO_PADRAO_KM
    id: UUID = field(default_factory=uuid4)
    criado_em: datetime = field(default_factory=agora_utc)

    def __post_init__(self) -> None:
        self.rotulo = _texto(self.rotulo, "rótulo do local", TAMANHO_MAXIMO_ROTULO)
        self.raio_km = _raio_valido(self.raio_km)
        self.criado_em = exigir_utc(self.criado_em, "criado_em")

    def renomear(self, rotulo: str) -> None:
        self.rotulo = _texto(rotulo, "rótulo do local", TAMANHO_MAXIMO_ROTULO)

    def alterar_raio(self, raio_km: float) -> None:
        self.raio_km = _raio_valido(raio_km)

    def mover(self, localizacao: Localizacao) -> None:
        self.localizacao = localizacao

    def contem(self, coordenada: Coordenada) -> bool:
        """Se o ponto está dentro do raio do local (borda inclusa)."""
        return self.localizacao.coordenada.distancia_km(coordenada) <= self.raio_km


def _raio_valido(raio_km: float) -> float:
    raio_km = float(raio_km)
    # `not 0 < raio` também rejeita NaN, que falharia em qualquer comparação.
    if not 0 < raio_km <= RAIO_MAXIMO_KM:
        raise DadoInvalido(f"raio do local precisa estar entre 0 e {RAIO_MAXIMO_KM:g} km")
    return raio_km
