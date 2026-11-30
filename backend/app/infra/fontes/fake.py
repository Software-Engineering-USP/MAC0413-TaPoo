"""Compatibilidade com o nome legado da fonte sintética."""

from app.infra.fontes.simulada import (
    CODIGO_ESTACAO_CAMPINAS,
    CODIGO_ESTACAO_OURO_PRETO,
    CODIGO_ESTACAO_PETROPOLIS,
    CODIGO_ESTACAO_TIETE,
    CODIGO_ESTACAO_VELHAS,
    CODIGOS_ESTACOES_SIMULADAS,
    FonteSimulada,
    regras_de_exemplo,
)

FonteFake = FonteSimulada

__all__ = [
    "CODIGOS_ESTACOES_SIMULADAS",
    "CODIGO_ESTACAO_CAMPINAS",
    "CODIGO_ESTACAO_OURO_PRETO",
    "CODIGO_ESTACAO_PETROPOLIS",
    "CODIGO_ESTACAO_TIETE",
    "CODIGO_ESTACAO_VELHAS",
    "FonteFake",
    "FonteSimulada",
    "regras_de_exemplo",
]
