"""Contrato de `NotificacaoRepositorio` e de `LocalSalvoRepositorio.que_contem` (#209)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.api.dependencias import Repositorios
from app.aplicacao.erros import UsuarioNaoEncontrado
from app.dominio.alerta import Alerta
from app.dominio.enums import CanalNotificacao, Severidade, TipoEstacao
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.local_salvo import Localizacao, LocalSalvo
from app.dominio.municipio import Municipio
from app.dominio.notificacao import Notificacao
from app.dominio.usuario import Usuario

T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)
EMAIL = CanalNotificacao.EMAIL
SP = Coordenada(-23.55, -46.63)


def novo_usuario(repos: Repositorios, email: str = "ana@exemplo.com") -> Usuario:
    usuario = Usuario("Ana", email, criado_em=T0)
    repos.usuarios.salvar(usuario)
    return usuario


def novo_local(
    repos: Repositorios, usuario: Usuario, onde: Coordenada = SP, raio_km: float = 10
) -> LocalSalvo:
    local = LocalSalvo(usuario.id, "Casa", Localizacao(onde), raio_km=raio_km, criado_em=T0)
    repos.locais.salvar(local)
    return local


def novo_alerta(repos: Repositorios) -> Alerta:
    if repos.estacoes.por_codigo(1) is None:
        repos.estacoes.salvar_varias(
            [Estacao(1, "Rio", TipoEstacao.FLUVIOMETRICA, SP, Municipio("São Paulo", "SP"))]
        )
    alerta = Alerta(1, Severidade.ALERTA, "nível alto", emitido_em=T0)
    repos.alertas.salvar(alerta)
    return alerta


def notificacao(local: LocalSalvo, alerta: Alerta, quando: datetime = T0) -> Notificacao:
    return Notificacao(local.usuario_id, local.id, alerta.id, EMAIL, Severidade.ALERTA, quando)


def test_notificacao_ida_e_volta(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    local = novo_local(repos, ana)
    original = notificacao(local, novo_alerta(repos))
    repos.notificacoes.salvar(original)
    assert repos.notificacoes.ultima_do_local(local.id, EMAIL) == original
    assert repos.notificacoes.do_usuario(ana.id) == [original]


def test_ultima_do_local_e_a_mais_recente(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    local, outro = novo_local(repos, ana), novo_local(repos, ana)
    alerta = novo_alerta(repos)
    antiga = notificacao(local, alerta, T0)
    nova = notificacao(local, alerta, T0 + timedelta(hours=1))
    for n in (nova, antiga, notificacao(outro, alerta, T0 + timedelta(hours=2))):
        repos.notificacoes.salvar(n)

    assert repos.notificacoes.ultima_do_local(local.id, EMAIL) == nova
    assert [n.enviada_em for n in repos.notificacoes.do_usuario(ana.id)] == [
        T0 + timedelta(hours=2),
        T0 + timedelta(hours=1),
        T0,
    ]


def test_local_sem_notificacao(repos: Repositorios) -> None:
    local = novo_local(repos, novo_usuario(repos))
    assert repos.notificacoes.ultima_do_local(local.id, EMAIL) is None


def test_notificacoes_isoladas_por_usuario(repos: Repositorios) -> None:
    ana, bia = novo_usuario(repos), novo_usuario(repos, "bia@exemplo.com")
    repos.notificacoes.salvar(notificacao(novo_local(repos, ana), novo_alerta(repos)))
    assert repos.notificacoes.do_usuario(bia.id) == []


def test_notificacao_de_usuario_inexistente_e_recusada(repos: Repositorios) -> None:
    local = novo_local(repos, novo_usuario(repos))
    sem_dono = Notificacao(uuid4(), local.id, novo_alerta(repos).id, EMAIL, Severidade.ALERTA, T0)
    with pytest.raises(UsuarioNaoEncontrado):
        repos.notificacoes.salvar(sem_dono)


def test_remover_local_ou_usuario_remove_as_notificacoes(repos: Repositorios) -> None:
    ana = novo_usuario(repos)
    local, outro = novo_local(repos, ana), novo_local(repos, ana)
    alerta = novo_alerta(repos)
    repos.notificacoes.salvar(notificacao(local, alerta))
    repos.notificacoes.salvar(notificacao(outro, alerta))

    repos.locais.remover(local.id)
    assert repos.notificacoes.ultima_do_local(local.id, EMAIL) is None
    assert len(repos.notificacoes.do_usuario(ana.id)) == 1

    repos.usuarios.remover(ana.id)
    assert repos.notificacoes.do_usuario(ana.id) == []


def test_que_contem_acha_locais_de_todas_as_contas_no_raio(repos: Repositorios) -> None:
    ana, bia = novo_usuario(repos), novo_usuario(repos, "bia@exemplo.com")
    perto = novo_local(repos, ana, Coordenada(-23.505, -46.63), raio_km=10)  # ~5 km
    raio_curto = novo_local(repos, ana, Coordenada(-23.505, -46.63), raio_km=2)
    da_bia = novo_local(repos, bia, Coordenada(-23.55, -46.70), raio_km=10)  # ~7 km
    novo_local(repos, bia, Coordenada(-22.55, -46.63), raio_km=50)  # ~111 km

    achados = repos.locais.que_contem(SP)

    assert {x.id for x in achados} == {perto.id, da_bia.id}
    assert raio_curto.id not in {x.id for x in achados}
    assert next(x for x in achados if x.id == perto.id) == perto


def test_que_contem_inclui_a_borda_do_raio_maximo(repos: Repositorios) -> None:
    centro = Coordenada(0.0, 0.0)
    ana = novo_usuario(repos)
    # ~49,9 km a leste e ao norte: dentro da caixa do filtro do banco.
    leste = novo_local(repos, ana, Coordenada(0.0, 0.449), raio_km=50)
    norte = novo_local(repos, ana, Coordenada(0.449, 0.0), raio_km=50)
    assert {x.id for x in repos.locais.que_contem(centro)} == {leste.id, norte.id}


@pytest.mark.parametrize("centro", [Coordenada(89.9, 10.0), Coordenada(-10.0, 179.9)])
def test_que_contem_perto_do_polo_e_do_antimeridiano(
    repos: Repositorios, centro: Coordenada
) -> None:
    ana = novo_usuario(repos)
    vizinho = Coordenada(centro.latitude, -179.95 if centro.longitude > 179 else -170.0)
    local = novo_local(repos, ana, vizinho, raio_km=50)
    assert local.contem(centro)
    assert [x.id for x in repos.locais.que_contem(centro)] == [local.id]
