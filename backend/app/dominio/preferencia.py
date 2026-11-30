"""PreferenciaDeNotificacao (docs/class-diagrams.md, diagrama 2; issue #208).

Cada usuário tem no máximo uma preferência por canal, valendo para todos os locais salvos
dele (docs/decisoes.md, decisão 7). Contas novas começam com os avisos desligados.
"""

from dataclasses import dataclass, field
from uuid import UUID, uuid4

from app.dominio.enums import CanalNotificacao, Severidade
from app.dominio.erros import DadoInvalido

SEVERIDADE_MINIMA_PADRAO = Severidade.ALERTA


@dataclass(slots=True)
class PreferenciaDeNotificacao:
    usuario_id: UUID
    canal: CanalNotificacao = CanalNotificacao.EMAIL
    ativa: bool = False
    severidade_minima: Severidade = SEVERIDADE_MINIMA_PADRAO
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        self.severidade_minima = _exigir_severidade(self.severidade_minima)

    def configurar(self, *, ativa: bool, severidade_minima: Severidade) -> None:
        self.severidade_minima = _exigir_severidade(severidade_minima)
        self.ativa = ativa

    def desligar(self) -> None:
        """Para de avisar por este canal, mantendo a severidade escolhida."""
        self.ativa = False

    def avisa(self, severidade: Severidade) -> bool:
        """Se um alerta com esta severidade deve gerar aviso por este canal."""
        return self.ativa and severidade >= self.severidade_minima


def _exigir_severidade(severidade: Severidade) -> Severidade:
    # Avisar sobre NORMAL seria avisar sempre: não há o que comunicar.
    if severidade is Severidade.NORMAL:
        raise DadoInvalido("a severidade mínima de um aviso precisa ser acima de NORMAL")
    return severidade
