"""Contrato dos repositórios de usuários e locais salvos (#201).

Roda contra as mesmas implementações da fixture `repos` (`conftest.py`): memória, SQLite e,
com `TEST_DATABASE_URL`, Postgres.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.api.dependencias import Repositorios
from app.aplicacao.erros import EmailJaCadastrado, UsuarioNaoEncontrado
from app.dominio.enums import StatusUsuario
from app.dominio.geografia import Coordenada
from app.dominio.local_salvo import Localizacao, LocalSalvo
from app.dominio.usuario import Usuario
from app.infra.persistencia.modelos_orm import LocalizacaoModelo
from app.infra.persistencia.repositorios_sql import BancoDeDados

T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)
USP = Coordenada(-23.5613, -46.7303)


def usuario(email: str = "ana@exemplo.com", **kw) -> Usuario:
    kw.setdefault("criado_em", T0)
    return Usuario(kw.pop("nome", "Ana"), email, **kw)


def local(dono: Usuario, rotulo: str = "USP", minutos: int = 0, **kw) -> LocalSalvo:
    kw.setdefault("localizacao", Localizacao(USP, "Cidade Universitária"))
    return LocalSalvo(dono.id, rotulo, criado_em=T0 + timedelta(minutes=minutos), **kw)


def localizacoes_no_banco(repos: Repositorios) -> int | None:
    """Quantas localizações há no banco; `None` no repositório em memória."""
    sessoes = getattr(repos.locais, "_sessoes", None)
    if sessoes is None:
        return None
    with sessoes() as sessao:
        return sessao.scalar(select(func.count()).select_from(LocalizacaoModelo))


# --- Usuários ---------------------------------------------------------------------


def test_usuario_ida_e_volta(repos: Repositorios) -> None:
    original = usuario()
    repos.usuarios.salvar(original)
    assert repos.usuarios.por_id(original.id) == original
    assert repos.usuarios.por_id(uuid4()) is None


def test_por_email_nao_diferencia_maiusculas(repos: Repositorios) -> None:
    original = usuario("ana@exemplo.com")
    repos.usuarios.salvar(original)
    assert repos.usuarios.por_email("  ANA@Exemplo.com ") == original
    assert repos.usuarios.por_email("bia@exemplo.com") is None


def test_usuario_atualizado_pelo_id(repos: Repositorios) -> None:
    original = usuario()
    repos.usuarios.salvar(original)
    original.nome = "Ana Maria"
    original.suspender()
    repos.usuarios.salvar(original)
    salvo = repos.usuarios.por_id(original.id)
    assert (salvo.nome, salvo.status) == ("Ana Maria", StatusUsuario.SUSPENSO)


def test_alterar_usuario_lido_nao_altera_o_salvo(repos: Repositorios) -> None:
    original = usuario()
    repos.usuarios.salvar(original)
    repos.usuarios.por_id(original.id).suspender()
    assert repos.usuarios.por_id(original.id).ativo


def test_email_repetido_em_outra_conta_e_recusado(repos: Repositorios) -> None:
    repos.usuarios.salvar(usuario("ana@exemplo.com"))
    outra_ana = usuario("ANA@exemplo.com", nome="Outra Ana")
    with pytest.raises(EmailJaCadastrado):
        repos.usuarios.salvar(outra_ana)


def test_trocar_para_email_de_outra_conta_e_recusado(repos: Repositorios) -> None:
    repos.usuarios.salvar(usuario("ana@exemplo.com"))
    bia = usuario("bia@exemplo.com")
    repos.usuarios.salvar(bia)
    bia.email = "ana@exemplo.com"
    with pytest.raises(EmailJaCadastrado):
        repos.usuarios.salvar(bia)
    assert repos.usuarios.por_id(bia.id).email == "bia@exemplo.com"


def test_remover_usuario(repos: Repositorios) -> None:
    original = usuario()
    repos.usuarios.salvar(original)
    assert repos.usuarios.remover(original.id) is True
    assert repos.usuarios.por_id(original.id) is None
    assert repos.usuarios.remover(original.id) is False


# --- Locais salvos ----------------------------------------------------------------


def test_local_ida_e_volta_com_localizacao(repos: Repositorios) -> None:
    dono = usuario()
    repos.usuarios.salvar(dono)
    original = local(dono, raio_km=7.5)
    repos.locais.salvar(original)
    assert repos.locais.por_id(original.id) == original
    assert repos.locais.por_id(uuid4()) is None


def test_local_de_usuario_inexistente_e_recusado(repos: Repositorios) -> None:
    sem_dono = local(usuario())
    with pytest.raises(UsuarioNaoEncontrado):
        repos.locais.salvar(sem_dono)


def test_locais_do_usuario_em_ordem_de_criacao_e_isolados(repos: Repositorios) -> None:
    ana, bia = usuario("ana@exemplo.com"), usuario("bia@exemplo.com")
    repos.usuarios.salvar(ana)
    repos.usuarios.salvar(bia)
    segundo, primeiro = local(ana, "Trabalho", minutos=5), local(ana, "Casa", minutos=1)
    repos.locais.salvar(segundo)
    repos.locais.salvar(primeiro)
    repos.locais.salvar(local(bia, "Escola"))

    assert [x.rotulo for x in repos.locais.do_usuario(ana.id)] == ["Casa", "Trabalho"]
    assert [x.rotulo for x in repos.locais.do_usuario(bia.id)] == ["Escola"]
    assert repos.locais.do_usuario(uuid4()) == []


def test_local_atualizado_pelo_id(repos: Repositorios) -> None:
    dono = usuario()
    repos.usuarios.salvar(dono)
    original = local(dono)
    repos.locais.salvar(original)
    original.renomear("Campus")
    original.alterar_raio(3)
    repos.locais.salvar(original)
    assert repos.locais.por_id(original.id) == original
    assert len(repos.locais.do_usuario(dono.id)) == 1


def test_mover_local_troca_a_localizacao_e_apaga_a_antiga(repos: Repositorios) -> None:
    dono = usuario()
    repos.usuarios.salvar(dono)
    original = local(dono)
    repos.locais.salvar(original)
    nova = Localizacao(Coordenada(-23.55, -46.63), "Sé")
    original.mover(nova)
    repos.locais.salvar(original)

    assert repos.locais.por_id(original.id).localizacao == nova
    assert localizacoes_no_banco(repos) in (None, 1)


def test_remover_local_apaga_a_localizacao(repos: Repositorios) -> None:
    dono = usuario()
    repos.usuarios.salvar(dono)
    fica, sai = local(dono, "Fica"), local(dono, "Sai", minutos=1)
    repos.locais.salvar(fica)
    repos.locais.salvar(sai)

    assert repos.locais.remover(sai.id) is True
    assert repos.locais.remover(sai.id) is False
    assert [x.id for x in repos.locais.do_usuario(dono.id)] == [fica.id]
    assert localizacoes_no_banco(repos) in (None, 1)


def test_remover_usuario_remove_os_locais_dele(repos: Repositorios) -> None:
    ana, bia = usuario("ana@exemplo.com"), usuario("bia@exemplo.com")
    repos.usuarios.salvar(ana)
    repos.usuarios.salvar(bia)
    do_ana = local(ana)
    repos.locais.salvar(do_ana)
    repos.locais.salvar(local(bia))

    repos.usuarios.remover(ana.id)

    assert repos.locais.por_id(do_ana.id) is None
    assert repos.locais.do_usuario(ana.id) == []
    assert len(repos.locais.do_usuario(bia.id)) == 1
    assert localizacoes_no_banco(repos) in (None, 1)


def test_cascata_do_banco_apaga_locais_do_usuario() -> None:
    """Só para SQL: a chave estrangeira apaga os locais mesmo sem passar pelo repositório."""
    from sqlalchemy import delete

    from app.api.dependencias import repositorios_sql
    from app.infra.persistencia.modelos_orm import UsuarioModelo

    banco = BancoDeDados("sqlite://")
    repos = repositorios_sql(banco)
    dono = usuario()
    repos.usuarios.salvar(dono)
    repos.locais.salvar(local(dono))
    with banco.sessoes.begin() as sessao:
        sessao.execute(delete(UsuarioModelo).where(UsuarioModelo.id == dono.id))
    assert repos.locais.do_usuario(dono.id) == []
    banco.engine.dispose()
