"""Regra genérica de chuva forte, com limites ajustados ao clima do lugar.

Só as estações com regra cadastrada geravam alerta, e a maioria das pluviométricas (como
todas as do Cemaden) não tem nenhuma. Esta regra dá a elas um alerta de chuva forte em
24 h, com limites que dependem de quanto costuma chover ali: a normal 1991–2020 da
estação do INMET mais próxima.

Os percentuais e os pisos são uma heurística do HyBRo, não um critério oficial. Os
pisos seguram os limites em lugares e meses secos, onde uma fração da normal daria
poucos milímetros. Exemplos com normais reais:

- Belém, março (normal 506 mm): 101 / 177 / 253 mm em 24 h;
- Curitiba, janeiro (226 mm): 45 / 79 / 113 mm;
- Petrolina, qualquer mês (419 mm por ano): os pisos, 30 / 50 / 80 mm.
"""

from datetime import timedelta

from app.dominio.alerta import LimitesClassificacao, RegraChuvaAcumulada
from app.dominio.erros import DadoInvalido

JANELA_CHUVA_PELO_CLIMA = timedelta(hours=24)
# Fração da base (atenção, alerta, emergência) e o mínimo de cada limite, em mm.
PERCENTUAIS_CHUVA_PELO_CLIMA = (0.20, 0.35, 0.50)
PISOS_CHUVA_PELO_CLIMA_MM = (30.0, 50.0, 80.0)

_MESES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)


def limites_chuva_pelo_clima(
    normal_do_mes_mm: float, normal_anual_mm: float | None
) -> tuple[float, float, float]:
    """Limites de atenção, alerta e emergência para a chuva de 24 h.

    A base é a normal do mês, ou a média mensal do ano se ela for maior: num mês seco,
    a normal do mês sozinha daria limites baixos demais para um lugar que chove bem no
    resto do ano.
    """
    if normal_do_mes_mm < 0 or (normal_anual_mm is not None and normal_anual_mm < 0):
        raise DadoInvalido("chuva normal não pode ser negativa")
    base = max(normal_do_mes_mm, (normal_anual_mm or 0.0) / 12)
    atencao, alerta, emergencia = (
        round(max(percentual * base, piso), 1)
        for percentual, piso in zip(
            PERCENTUAIS_CHUVA_PELO_CLIMA, PISOS_CHUVA_PELO_CLIMA_MM, strict=True
        )
    )
    return atencao, alerta, emergencia


class RegraChuvaPeloClima(RegraChuvaAcumulada):
    """Chuva acumulada em 24 h contra limites tirados da normal climatológica local.

    Vale para estações sem regra de chuva própria; quem a cria é
    `RegrasComPadraoDeChuva`. A descrição dos limites diz de onde eles vieram.
    """

    def __init__(
        self,
        codigo_estacao: int,
        *,
        referencia: str,
        mes: int,
        normal_do_mes_mm: float,
        normal_anual_mm: float | None,
    ) -> None:
        if not 1 <= mes <= 12:
            raise DadoInvalido(f"mês fora do intervalo [1, 12]: {mes}")
        super().__init__(
            codigo_estacao,
            JANELA_CHUVA_PELO_CLIMA,
            *limites_chuva_pelo_clima(normal_do_mes_mm, normal_anual_mm),
        )
        self.referencia = referencia
        self.mes = mes

    def limites(self) -> LimitesClassificacao:
        base = super().limites()
        return LimitesClassificacao(
            grandeza=base.grandeza,
            tipo=base.tipo,
            descricao=(
                "Limites genéricos de chuva em 24 h, pelo clima local "
                f"(normal de {_MESES[self.mes - 1]} do INMET em {self.referencia})"
            ),
            unidade=base.unidade,
            atencao=base.atencao,
            alerta=base.alerta,
            emergencia=base.emergencia,
            janela_horas=base.janela_horas,
        )
