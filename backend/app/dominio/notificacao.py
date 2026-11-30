"""Mudanças de alerta e os avisos que elas geram (issues #207 e #209).

`MudancaDeAlerta` é o evento que `MonitorarEstacoes` publica para os observadores
(padrão Observer). `Notificacao` é o registro de um aviso entregue, e `LimiteDeAvisos`
decide, a partir do último registro, se um novo aviso pode sair.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from app.dominio.alerta import Alerta
from app.dominio.enums import CanalNotificacao, Severidade, TipoMudancaAlerta
from app.dominio.erros import DadoInvalido
from app.dominio.estacao import Estacao
from app.dominio.local_salvo import LocalSalvo
from app.dominio.tempo import exigir_utc
from app.dominio.usuario import Usuario

INTERVALO_MINIMO_PADRAO = timedelta(hours=6)


@dataclass(frozen=True, slots=True)
class MudancaDeAlerta:
    """Retrato do alerta no momento da mudança; não muda se o alerta mudar depois."""

    tipo: TipoMudancaAlerta
    alerta_id: UUID
    codigo_estacao: int
    severidade: Severidade
    mensagem: str
    ocorrida_em: datetime
    severidade_anterior: Severidade | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "ocorrida_em", exigir_utc(self.ocorrida_em, "ocorrida_em"))

    @classmethod
    def entre(
        cls, anterior: Severidade | None, alerta: Alerta, quando: datetime
    ) -> "MudancaDeAlerta | None":
        """Compara a severidade do alerta ativo antes da avaliação com o alerta salvo.

        `anterior` é `None` quando a estação não tinha alerta ativo. Devolve `None` se só a
        explicação mudou, sem abrir, agravar nem encerrar o alerta.
        """
        if not alerta.ativo:
            tipo = TipoMudancaAlerta.ENCERRADO
        elif anterior is None:
            tipo = TipoMudancaAlerta.ABERTO
        elif alerta.severidade > anterior:
            tipo = TipoMudancaAlerta.AGRAVADO
        else:
            return None
        return cls(
            tipo,
            alerta.id,
            alerta.codigo_estacao,
            alerta.severidade,
            alerta.mensagem,
            quando,
            severidade_anterior=anterior,
        )

    @property
    def merece_aviso(self) -> bool:
        """Só alertas novos ou mais graves viram aviso; o encerramento não é avisado."""
        return self.tipo in (TipoMudancaAlerta.ABERTO, TipoMudancaAlerta.AGRAVADO)


@dataclass(frozen=True, slots=True)
class Aviso:
    """O que um canal entrega: a mudança, a estação e os locais da pessoa afetados."""

    usuario: Usuario
    mudanca: MudancaDeAlerta
    estacao: Estacao
    locais: tuple[LocalSalvo, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "locais", tuple(self.locais))
        if not self.locais:
            raise DadoInvalido("um aviso precisa de ao menos um local afetado")
        if any(local.usuario_id != self.usuario.id for local in self.locais):
            raise DadoInvalido("os locais de um aviso precisam ser do destinatário")


@dataclass(slots=True)
class Notificacao:
    """Um aviso entregue a um usuário sobre um local, por um canal."""

    usuario_id: UUID
    local_id: UUID
    alerta_id: UUID
    canal: CanalNotificacao
    severidade: Severidade
    enviada_em: datetime
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        self.enviada_em = exigir_utc(self.enviada_em, "enviada_em")


@dataclass(frozen=True, slots=True)
class LimiteDeAvisos:
    """No máximo um aviso por local e canal a cada `intervalo`, salvo se a severidade subir.

    O mesmo alerta nunca é avisado duas vezes com a mesma severidade, nem depois do
    intervalo: o alerta continua o mesmo, e a pessoa já sabe dele.
    """

    intervalo: timedelta = INTERVALO_MINIMO_PADRAO

    def __post_init__(self) -> None:
        if self.intervalo < timedelta(0):
            raise DadoInvalido("o intervalo entre avisos não pode ser negativo")

    def permite(
        self, ultima: Notificacao | None, mudanca: MudancaDeAlerta, agora: datetime
    ) -> bool:
        if ultima is None or mudanca.severidade > ultima.severidade:
            return True
        if ultima.alerta_id == mudanca.alerta_id:
            return False
        return agora - ultima.enviada_em >= self.intervalo
