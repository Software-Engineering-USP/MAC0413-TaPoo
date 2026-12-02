import json
import logging
from datetime import UTC, datetime

import pytest

from app import configuracao
from app.api.dependencias import (
    criar_fonte,
    criar_repositorios,
    executar_ciclo,
    fontes_de_leituras,
    montar_container,
)
from app.aplicacao.filtros import FiltroEstacoes
from app.dominio.enums import OrigemDados, ProvedorLeituras, TipoEstacao
from app.dominio.erros import FonteIndisponivel
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.municipio import Municipio
from app.dominio.regra_chuva_clima import RegraChuvaPeloClima
from app.infra.fontes.ana import FonteAna
from app.infra.fontes.cemaden import FonteCemaden
from app.infra.fontes.simulada import FonteSimulada


@pytest.fixture(autouse=True)
def nao_carregar_env_local(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mantém os testes de seleção da fonte independentes do `.env` de quem os roda."""
    monkeypatch.setattr(configuracao, "_carregar_env_local", lambda: None)


def test_fonte_ana_exige_credencial(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FONTE", "ana")
    monkeypatch.delenv("ANA_IDENTIFICADOR", raising=False)
    monkeypatch.delenv("ANA_SENHA", raising=False)
    with pytest.raises(RuntimeError, match="ANA_IDENTIFICADOR"):
        criar_fonte()


def test_fonte_ana_retorna_fonte_ana(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FONTE", "ana")
    monkeypatch.setenv("ANA_IDENTIFICADOR", "id")
    monkeypatch.setenv("ANA_SENHA", "senha")
    assert isinstance(criar_fonte(), FonteAna)


def test_fonte_simulada_retorna_fonte_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FONTE", "simulada")
    assert isinstance(criar_fonte(), FonteSimulada)


def test_fonte_desconhecida_falha_com_erro_explicito(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FONTE", "anaa")
    with pytest.raises(RuntimeError, match="FONTE precisa ser um de"):
        criar_fonte()


def test_sem_fonte_env_e_com_credencial_ana(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FONTE", raising=False)
    monkeypatch.setenv("ANA_IDENTIFICADOR", "id")
    monkeypatch.setenv("ANA_SENHA", "senha")
    assert isinstance(criar_fonte(), FonteAna)


def test_sem_fonte_env_e_sem_credencial_ana(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FONTE", raising=False)
    monkeypatch.delenv("ANA_IDENTIFICADOR", raising=False)
    monkeypatch.delenv("ANA_SENHA", raising=False)
    assert isinstance(criar_fonte(), FonteSimulada)


def test_fonte_simulada_carrega_caminho_configurado(monkeypatch, tmp_path) -> None:
    arquivo = tmp_path / "cenario.json"
    arquivo.write_text(
        json.dumps(
            {
                "estacoes": [
                    {
                        "codigo": 123,
                        "nome": "Estação configurada",
                        "tipo": "PLUVIOMETRICA",
                        "latitude": -23.5,
                        "longitude": -46.6,
                        "uf": "SP",
                        "municipio": "São Paulo",
                        "perfis": {},
                    }
                ],
                "regras": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("FONTE", "simulada")
    monkeypatch.setenv("CENARIO_SIMULADO", str(arquivo))

    fonte = criar_fonte()

    assert isinstance(fonte, FonteSimulada)
    assert [estacao.codigo for estacao in fonte.listar_estacoes(FiltroEstacoes())] == [123]


def test_fonte_ana_nao_usa_regras_ficticias_sem_arquivo_configurado(monkeypatch) -> None:
    monkeypatch.setenv("FONTE", "ana")
    monkeypatch.setenv("ANA_IDENTIFICADOR", "id")
    monkeypatch.setenv("ANA_SENHA", "senha")
    monkeypatch.delenv("REGRAS_ARQUIVO", raising=False)

    assert criar_repositorios("memoria").regras.da_estacao(90000001) == []


def test_fonte_ana_carrega_regras_do_arquivo_configurado(monkeypatch, tmp_path) -> None:
    arquivo = tmp_path / "regras.json"
    arquivo.write_text(
        json.dumps(
            {
                "regras": [
                    {
                        "tipo": "cota_referencia",
                        "codigo_estacao": 123,
                        "cota_atencao_cm": 100,
                        "cota_alerta_cm": 200,
                        "cota_inundacao_cm": 300,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("FONTE", "ana")
    monkeypatch.setenv("ANA_IDENTIFICADOR", "id")
    monkeypatch.setenv("ANA_SENHA", "senha")
    monkeypatch.setenv("REGRAS_ARQUIVO", str(arquivo))

    regras = criar_repositorios("memoria").regras.da_estacao(123)

    assert len(regras) == 1
    assert regras[0].codigo_estacao == 123


AGORA = datetime(2026, 1, 10, 12, tzinfo=UTC)


def _arquivo_regras(tmp_path, *codigos: int):
    arquivo = tmp_path / "regras.json"
    regras = [
        {"tipo": "cota_referencia", "codigo_estacao": c, "cota_atencao_cm": 1, "cota_alerta_cm": 2}
        for c in codigos
    ]
    arquivo.write_text(json.dumps({"regras": regras}), encoding="utf-8")
    return arquivo


def test_regras_do_arquivo_com_a_simulada_exigem_estacoes_do_cenario(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("REGRAS_ARQUIVO", str(_arquivo_regras(tmp_path, 90000001, 123)))
    monkeypatch.setenv("REPO", "memoria")
    with pytest.raises(ValueError, match="não existem no cenário: 123"):
        montar_container(FonteSimulada(AGORA), relogio=lambda: AGORA)


class FonteRealStub(FonteSimulada):
    """Fonte "real" com as estações do cenário e contagem das buscas por código."""

    carregar_na_inicializacao = False

    def __init__(self, *, fora_do_ar: bool = False) -> None:
        super().__init__(AGORA)
        self.buscas: list[int] = []
        self.fora_do_ar = fora_do_ar

    @property
    def origem_dados(self) -> OrigemDados:
        return OrigemDados.REAL

    def buscar_estacao(self, codigo: int):
        self.buscas.append(codigo)
        if self.fora_do_ar:
            raise FonteIndisponivel("ANA fora do ar")
        return super().buscar_estacao(codigo)


def test_ciclo_traz_estacoes_das_regras_e_avisa_codigo_desconhecido_uma_vez(
    monkeypatch, tmp_path, caplog
) -> None:
    monkeypatch.setenv("REGRAS_ARQUIVO", str(_arquivo_regras(tmp_path, 90000001, 123)))
    monkeypatch.setenv("REPO", "memoria")
    fonte = FonteRealStub()
    container = montar_container(fonte, relogio=lambda: AGORA)
    assert container.codigos_com_regra == {90000001, 123}
    assert container.consulta._estacoes.por_codigo(90000001) is None

    with caplog.at_level(logging.WARNING):
        executar_ciclo(container)
        executar_ciclo(container)

    # A estação com regra passa a ser conhecida (e coletada) sem abrir o estado no mapa.
    assert container.consulta._estacoes.por_codigo(90000001) is not None
    # O código desconhecido é consultado e avisado só uma vez.
    assert fonte.buscas == [123, 90000001]
    avisos = [r.getMessage() for r in caplog.records if "123" in r.getMessage()]
    assert avisos == ["há regra de alerta para a estação 123, mas a fonte não a conhece"]


def test_ciclo_segue_quando_a_fonte_esta_fora_do_ar(monkeypatch, tmp_path, caplog) -> None:
    monkeypatch.setenv("REGRAS_ARQUIVO", str(_arquivo_regras(tmp_path, 90000001)))
    monkeypatch.setenv("REPO", "memoria")
    container = montar_container(FonteRealStub(fora_do_ar=True), relogio=lambda: AGORA)
    with caplog.at_level(logging.WARNING):
        assert executar_ciclo(container) == 0
    assert "não foi possível conferir as estações das regras" in caplog.text


class FonteRealSoComAna(FonteRealStub):
    """Fonte "real" que conhece uma estação do Cemaden, mas só busca leituras da ANA."""

    provedores_de_leituras = frozenset({ProvedorLeituras.ANA})

    def buscar_estacao(self, codigo: int):
        if codigo != 2346728:
            return super().buscar_estacao(codigo)
        self.buscas.append(codigo)
        return Estacao(
            codigo,
            "SÃO PAULO_Pinheiros",
            TipoEstacao.PLUVIOMETRICA,
            Coordenada(-23.56, -46.70),
            Municipio("São Paulo", "SP"),
            provedor_leituras=ProvedorLeituras.CEMADEN,
        )


def test_ciclo_avisa_uma_vez_regra_de_estacao_sem_fonte_de_leituras(
    monkeypatch, tmp_path, caplog
) -> None:
    monkeypatch.setenv("REGRAS_ARQUIVO", str(_arquivo_regras(tmp_path, 90000001, 2346728)))
    monkeypatch.setenv("REPO", "memoria")
    container = montar_container(FonteRealSoComAna(), relogio=lambda: AGORA)

    with caplog.at_level(logging.WARNING):
        executar_ciclo(container)
        executar_ciclo(container)

    avisos = [r.getMessage() for r in caplog.records if "2346728" in r.getMessage()]
    esperado = (
        "há regra de alerta para a estação 2346728, mas as leituras dela vêm do CEMADEN, "
        "que ainda não está integrado"
    )
    assert avisos == [esperado]
    # A estação fica conhecida (aparece no mapa), mas nada é coletado para ela.
    assert container.consulta.situacao_estacao(2346728).leituras_integradas is False
    assert not any("90000001" in aviso for aviso in (r.getMessage() for r in caplog.records))


def test_regra_generica_de_chuva_so_com_dados_reais(monkeypatch) -> None:
    """A fluviométrica telemétrica mede chuva: com dados reais, ganha a regra genérica.

    O cenário de demonstração já traz as regras dele e continua igual.
    """
    monkeypatch.delenv("REGRAS_ARQUIVO", raising=False)
    monkeypatch.setenv("REPO", "memoria")

    real = montar_container(FonteRealStub(), relogio=lambda: AGORA)
    real.sincronizar.garantir(90000001)
    cota, regra = real.consulta.regras_estacao(90000001)
    assert type(cota).__name__ == "RegraCotaReferencia"
    assert isinstance(regra, RegraChuvaPeloClima)
    assert regra.mes == 1  # janeiro, pelo relógio do container
    assert "normal de janeiro do INMET" in regra.limites().descricao

    simulado = montar_container(FonteSimulada(AGORA), relogio=lambda: AGORA)
    simulado.sincronizar.garantir(90000001)
    tipos = [type(r).__name__ for r in simulado.consulta.regras_estacao(90000001)]
    assert tipos == ["RegraCotaReferencia"]


def test_cemaden_ganha_fonte_com_credenciais_e_inventario_real(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    estacoes = criar_repositorios().estacoes
    real, simulada = FonteRealSoComAna(), FonteSimulada(AGORA)

    monkeypatch.setenv("CEMADEN_EMAIL", "")
    monkeypatch.setenv("CEMADEN_SENHA", "")
    assert set(fontes_de_leituras(real, estacoes)) == {ProvedorLeituras.ANA}

    monkeypatch.setenv("CEMADEN_EMAIL", "grupo@example.com")
    monkeypatch.setenv("CEMADEN_SENHA", "senha")
    fontes = fontes_de_leituras(real, estacoes)
    assert fontes[ProvedorLeituras.ANA] is real
    assert isinstance(fontes[ProvedorLeituras.CEMADEN], FonteCemaden)
    # A fonte simulada inventa as próprias leituras, inclusive as do Cemaden.
    assert fontes_de_leituras(simulada, estacoes) == dict.fromkeys(ProvedorLeituras, simulada)


def test_container_com_cemaden_integra_as_leituras_dele(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CEMADEN_EMAIL", "grupo@example.com")
    monkeypatch.setenv("CEMADEN_SENHA", "senha")
    container = montar_container(FonteRealSoComAna(), relogio=lambda: AGORA)
    assert container.coletar._fonte.provedores_de_leituras == set(ProvedorLeituras)
