import json
from pathlib import Path

from app.dominio.alerta import RegraCotaReferencia
from app.infra.fontes.simulada import regras_de_exemplo

ARQUIVO_REGRAS_PILOTO = (
    Path(__file__).resolve().parents[2]
    / "app"
    / "infra"
    / "fontes"
    / "dados"
    / "regras-piloto-sgb-mundau.json"
)


def test_regras_piloto_sao_carregadas_com_cotas_documentadas() -> None:
    dados = json.loads(ARQUIVO_REGRAS_PILOTO.read_text(encoding="utf-8"))
    regras = regras_de_exemplo(ARQUIVO_REGRAS_PILOTO)

    assert dados["metadados"]["data_referencia"] == "2023-11"
    assert len(dados["estacoes"]) == len(regras) == 8
    assert {estacao["codigo_estacao"] for estacao in dados["estacoes"]} == {
        regra.codigo_estacao for regra in regras
    }
    assert all(isinstance(regra, RegraCotaReferencia) for regra in regras)

    por_codigo = {regra.codigo_estacao: regra for regra in regras}
    assert {
        codigo: (
            regra.cota_atencao_cm,
            regra.cota_alerta_cm,
            regra.cota_inundacao_cm,
        )
        for codigo, regra in por_codigo.items()
    } == {
        39715000: (170, 210, None),
        39575000: (250, 300, None),
        39720000: (250, 320, 420),
        39690000: (230, 330, None),
        39700000: (450, 531, 698),
        39740000: (350, 450, 580),
        39760000: (370, 496, 596),
        39770000: (650, 730, 860),
    }
