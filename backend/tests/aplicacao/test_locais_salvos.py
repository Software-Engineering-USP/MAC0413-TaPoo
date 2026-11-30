from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.api.dependencias import Repositorios, criar_repositorios
from app.aplicacao.consulta import ConsultarDados
from app.aplicacao.erros import LimiteDeLocaisAtingido, LocalSalvoNaoEncontrado
from app.aplicacao.locais_salvos import GerenciarLocaisSalvos
from app.aplicacao.preferencias import GerenciarPreferencias
from app.dominio.alerta import Alerta
from app.dominio.enums import CanalNotificacao, Severidade, TipoEstacao
from app.dominio.erros import DadoInvalido
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.municipio import Municipio
from app.dominio.usuario import Usuario

T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)
SE = (-23.55, -46.63)


@pytest.fixture
def repos() -> Repositorios:
    repos = criar_repositorios("memoria")
    tiete = Estacao(
        1, "Tietê", TipoEstacao.FLUVIOMETRICA, Coordenada(-23.52, -46.63), Municipio("SP", "SP")
    )
    repos.estacoes.salvar_varias([tiete])
    repos.alertas.salvar(Alerta(1, Severidade.ALERTA, "cheia", emitido_em=T0))
    return repos


def conta(repos: Repositorios, email: str = "ana@exemplo.com") -> Usuario:
    usuario = Usuario("Ana", email, criado_em=T0)
    repos.usuarios.salvar(usuario)
    return usuario


def servico(repos: Repositorios, limite: int = 20) -> GerenciarLocaisSalvos:
    consulta = ConsultarDados(repos.estacoes, repos.medicoes, repos.alertas)
    return GerenciarLocaisSalvos(
        repos.locais, consulta, limite_por_usuario=limite, relogio=lambda: T0
    )


def test_criar_e_listar(repos) -> None:
    ana = conta(repos)
    locais = servico(repos)
    criado = locais.criar(ana, "Casa", *SE, raio_km=5, nome_local="Sé")
    assert criado.criado_em == T0
    assert locais.listar(ana) == [criado]
    assert locais.obter(ana, criado.id) == criado


def test_locais_criados_no_mesmo_instante_ficam_na_ordem_de_criacao(repos) -> None:
    ana = conta(repos)
    locais = servico(repos)  # relógio parado em T0
    rotulos = [f"Local {i}" for i in range(8)]
    for rotulo in rotulos:
        locais.criar(ana, rotulo, *SE)
    salvos = locais.listar(ana)
    assert [x.rotulo for x in salvos] == rotulos
    assert salvos[0].criado_em == T0


def test_local_de_outra_conta_e_tratado_como_inexistente(repos) -> None:
    ana, bia = conta(repos), conta(repos, "bia@exemplo.com")
    locais = servico(repos)
    da_ana = locais.criar(ana, "Casa", *SE)
    assert locais.listar(bia) == []
    with pytest.raises(LocalSalvoNaoEncontrado):
        locais.obter(bia, da_ana.id)
    with pytest.raises(LocalSalvoNaoEncontrado):
        locais.atualizar(bia, da_ana.id, rotulo="Invadido")
    with pytest.raises(LocalSalvoNaoEncontrado):
        locais.remover(bia, da_ana.id)
    assert locais.obter(ana, da_ana.id).rotulo == "Casa"


def test_id_inexistente(repos) -> None:
    ana = conta(repos)
    locais = servico(repos)
    inexistente = uuid4()
    with pytest.raises(LocalSalvoNaoEncontrado):
        locais.obter(ana, inexistente)


def test_limite_de_locais(repos) -> None:
    ana = conta(repos)
    locais = servico(repos, limite=2)
    locais.criar(ana, "Um", *SE)
    locais.criar(ana, "Dois", *SE)
    with pytest.raises(LimiteDeLocaisAtingido, match="2"):
        locais.criar(ana, "Três", *SE)
    assert len(locais.listar(ana)) == 2


def test_limite_vale_por_conta(repos) -> None:
    ana, bia = conta(repos), conta(repos, "bia@exemplo.com")
    locais = servico(repos, limite=1)
    locais.criar(ana, "Um", *SE)
    assert locais.criar(bia, "Um", *SE).usuario_id == bia.id


def test_limite_precisa_ser_positivo(repos) -> None:
    consulta = ConsultarDados(repos.estacoes, repos.medicoes, repos.alertas)
    with pytest.raises(ValueError, match="limite"):
        GerenciarLocaisSalvos(repos.locais, consulta, limite_por_usuario=0)


def test_atualizar_so_o_que_foi_informado(repos) -> None:
    ana = conta(repos)
    locais = servico(repos)
    criado = locais.criar(ana, "Casa", *SE, raio_km=10, nome_local="Sé")

    locais.atualizar(ana, criado.id, rotulo="Lar")
    salvo = locais.obter(ana, criado.id)
    assert salvo.rotulo == "Lar"
    assert salvo.raio_km == pytest.approx(10)
    assert salvo.localizacao.nome_local == "Sé"

    locais.atualizar(ana, criado.id, raio_km=3, latitude=-22.9, longitude=-43.2)
    salvo = locais.obter(ana, criado.id)
    assert salvo.raio_km == pytest.approx(3)
    assert salvo.localizacao.coordenada == Coordenada(-22.9, -43.2)
    assert salvo.localizacao.nome_local == "Sé"


def test_atualizar_apaga_o_nome_do_lugar(repos) -> None:
    ana = conta(repos)
    locais = servico(repos)
    criado = locais.criar(ana, "Casa", *SE, nome_local="Sé")
    locais.atualizar(ana, criado.id, nome_local=None)
    salvo = locais.obter(ana, criado.id)
    assert salvo.localizacao.nome_local is None
    assert salvo.localizacao.coordenada == Coordenada(*SE)


def test_latitude_sem_longitude_e_recusada(repos) -> None:
    ana = conta(repos)
    locais = servico(repos)
    criado = locais.criar(ana, "Casa", *SE)
    with pytest.raises(DadoInvalido, match="juntas"):
        locais.atualizar(ana, criado.id, latitude=-22.9)


def test_remover(repos) -> None:
    ana = conta(repos)
    locais = servico(repos)
    criado = locais.criar(ana, "Casa", *SE)
    locais.remover(ana, criado.id)
    assert locais.listar(ana) == []


def test_situacao_usa_as_estacoes_no_raio(repos) -> None:
    ana = conta(repos)
    locais = servico(repos)
    perto = locais.criar(ana, "Perto", *SE, raio_km=5)
    longe = locais.criar(ana, "Longe", -22.9, -43.2, raio_km=5)

    situacao_perto, situacao_longe = locais.situacoes([perto, longe])

    assert situacao_perto.severidade is Severidade.ALERTA
    assert [s.estacao.codigo for s in situacao_perto.estacoes] == [1]
    assert situacao_longe.severidade is None
    assert locais.situacao(longe).estacoes == ()


# --- Preferências -----------------------------------------------------------------


def test_preferencias_sem_configuracao_aparecem_desligadas(repos) -> None:
    ana = conta(repos)
    [email] = GerenciarPreferencias(repos.preferencias).listar(ana)
    assert email.canal is CanalNotificacao.EMAIL
    assert email.ativa is False


def test_configurar_preferencia_e_persistida(repos) -> None:
    ana = conta(repos)
    preferencias = GerenciarPreferencias(repos.preferencias)
    preferencias.configurar(
        ana, CanalNotificacao.EMAIL, ativa=True, severidade_minima=Severidade.ATENCAO
    )
    preferencias.configurar(
        ana, CanalNotificacao.EMAIL, ativa=True, severidade_minima=Severidade.EMERGENCIA
    )
    [email] = preferencias.listar(ana)
    assert email.ativa is True
    assert email.severidade_minima is Severidade.EMERGENCIA
    assert len(repos.preferencias.do_usuario(ana.id)) == 1
