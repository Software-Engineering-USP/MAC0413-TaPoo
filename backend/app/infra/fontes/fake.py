"""Compatibilidade com o nome legado da fonte sintética."""

from app.infra.fontes.simulada import (
    CODIGOS_ESTACOES_SIMULADAS,
    FonteSimulada,
    regras_de_exemplo,
)

FonteFake = FonteSimulada

__all__ = [
    "CODIGOS_ESTACOES_SIMULADAS",
    "FonteFake",
    "FonteSimulada",
    "regras_de_exemplo",
]
