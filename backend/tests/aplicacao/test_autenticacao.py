from datetime import UTC, datetime, timedelta

import pytest

from app.api.dependencias import Repositorios, criar_repositorios
from app.aplicacao.autenticacao import Autenticacao, hash_do_token
from app.aplicacao.erros import (
    ContaSuspensa,
    CredenciaisInvalidas,
    EmailJaCadastrado,
    SessaoInvalida,
)
from app.aplicacao.portas import HasherDeSenha
from app.dominio.erros import DadoInvalido
from tests.seguranca import hasher_rapido

T0 = datetime(2026, 1, 1, 12, tzinfo=UTC)
SENHA = "senha-secreta"


class Relogio:
    def __init__(self) -> None:
        self.agora = T0

    def __call__(self) -> datetime:
        return self.agora


class HasherContador(HasherDeSenha):
    """Registra as chamadas, para conferir que o login sem conta também verifica a senha."""

    def __init__(self, precisa_atualizar: bool = False) -> None:
        self._real = hasher_rapido()
        self._precisa_atualizar = precisa_atualizar
        self.verificacoes = 0
        self.gerados = 0

    def gerar(self, senha: str) -> str:
        self.gerados += 1
        return self._real.gerar(senha)

    def verificar(self, senha_hash: str, senha: str) -> bool:
        self.verificacoes += 1
        return self._real.verificar(senha_hash, senha)

    def precisa_atualizar(self, senha_hash: str) -> bool:
        return self._precisa_atualizar


@pytest.fixture
def repos() -> Repositorios:
    return criar_repositorios("memoria")


@pytest.fixture
def relogio() -> Relogio:
    return Relogio()


def servico(repos: Repositorios, relogio: Relogio, hasher: HasherDeSenha | None = None):
    return Autenticacao(
        repos.usuarios,
        repos.credenciais,
        repos.sessoes,
        hasher or hasher_rapido(),
        duracao_sessao=timedelta(days=7),
        relogio=relogio,
    )


def test_cadastro_cria_usuario_credencial_e_sessao(repos, relogio) -> None:
    aberta = servico(repos, relogio).cadastrar("Ana", " Ana@Exemplo.com ", SENHA)

    assert aberta.usuario.email == "ana@exemplo.com"
    assert aberta.usuario.criado_em == T0
    assert aberta.expira_em == T0 + timedelta(days=7)
    assert repos.usuarios.por_email("ana@exemplo.com") == aberta.usuario
    senha_hash = repos.credenciais.hash_da_senha(aberta.usuario.id)
    assert senha_hash is not None
    assert SENHA not in senha_hash
    # O banco guarda só o hash do token.
    assert repos.sessoes.por_token_hash(aberta.token) is None
    assert repos.sessoes.por_token_hash(hash_do_token(aberta.token)) is not None


def test_falha_no_hash_nao_deixa_conta_sem_senha(repos, relogio) -> None:
    """Revisão do #213: a conta só é gravada junto com a credencial."""

    class HasherQuebrado(HasherContador):
        def gerar(self, senha: str) -> str:
            raise RuntimeError("argon2 sem memória")

    quebrado = servico(repos, relogio, HasherQuebrado())
    with pytest.raises(RuntimeError):
        quebrado.cadastrar("Ana", "ana@exemplo.com", SENHA)

    assert repos.usuarios.por_email("ana@exemplo.com") is None
    aberta = servico(repos, relogio).cadastrar("Ana", "ana@exemplo.com", SENHA)
    assert repos.credenciais.hash_da_senha(aberta.usuario.id) is not None


def test_cadastro_com_email_repetido_e_recusado(repos, relogio) -> None:
    autenticacao = servico(repos, relogio)
    autenticacao.cadastrar("Ana", "ana@exemplo.com", SENHA)
    with pytest.raises(EmailJaCadastrado):
        autenticacao.cadastrar("Outra", "ANA@exemplo.com", SENHA)


def test_cadastro_com_senha_curta_nao_cria_nada(repos, relogio) -> None:
    autenticacao = servico(repos, relogio)
    with pytest.raises(DadoInvalido, match="senha"):
        autenticacao.cadastrar("Ana", "ana@exemplo.com", "curta")
    assert repos.usuarios.por_email("ana@exemplo.com") is None


def test_login_abre_uma_sessao_nova_a_cada_vez(repos, relogio) -> None:
    autenticacao = servico(repos, relogio)
    cadastro = autenticacao.cadastrar("Ana", "ana@exemplo.com", SENHA)
    login = autenticacao.entrar("ANA@exemplo.com", SENHA)
    assert login.usuario.id == cadastro.usuario.id
    assert login.token != cadastro.token
    assert autenticacao.usuario_da_sessao(cadastro.token).id == cadastro.usuario.id
    assert autenticacao.usuario_da_sessao(login.token).id == cadastro.usuario.id


def test_login_com_senha_errada(repos, relogio) -> None:
    autenticacao = servico(repos, relogio)
    autenticacao.cadastrar("Ana", "ana@exemplo.com", SENHA)
    with pytest.raises(CredenciaisInvalidas):
        autenticacao.entrar("ana@exemplo.com", "outra-senha")


def test_login_sem_conta_da_o_mesmo_erro_e_tambem_confere_a_senha(repos, relogio) -> None:
    hasher = HasherContador()
    contando = servico(repos, relogio, hasher)
    with pytest.raises(CredenciaisInvalidas) as sem_conta:
        contando.entrar("ninguem@exemplo.com", SENHA)
    assert hasher.verificacoes == 1

    autenticacao = servico(repos, relogio)
    autenticacao.cadastrar("Ana", "ana@exemplo.com", SENHA)
    with pytest.raises(CredenciaisInvalidas) as senha_errada:
        autenticacao.entrar("ana@exemplo.com", "outra-senha")
    assert str(sem_conta.value) == str(senha_errada.value)


def test_conta_suspensa_so_e_revelada_com_a_senha_certa(repos, relogio) -> None:
    autenticacao = servico(repos, relogio)
    usuario = autenticacao.cadastrar("Ana", "ana@exemplo.com", SENHA).usuario
    usuario.suspender()
    repos.usuarios.salvar(usuario)

    with pytest.raises(CredenciaisInvalidas):
        autenticacao.entrar("ana@exemplo.com", "outra-senha")
    with pytest.raises(ContaSuspensa):
        autenticacao.entrar("ana@exemplo.com", SENHA)


def test_suspender_corta_as_sessoes_abertas(repos, relogio) -> None:
    autenticacao = servico(repos, relogio)
    aberta = autenticacao.cadastrar("Ana", "ana@exemplo.com", SENHA)
    aberta.usuario.suspender()
    repos.usuarios.salvar(aberta.usuario)
    with pytest.raises(ContaSuspensa):
        autenticacao.usuario_da_sessao(aberta.token)


def test_login_atualiza_hash_com_parametros_antigos(repos, relogio) -> None:
    servico(repos, relogio).cadastrar("Ana", "ana@exemplo.com", SENHA)
    antigo = repos.credenciais.hash_da_senha(repos.usuarios.por_email("ana@exemplo.com").id)

    hasher = HasherContador(precisa_atualizar=True)
    usuario = servico(repos, relogio, hasher).entrar("ana@exemplo.com", SENHA).usuario

    assert hasher.gerados == 1
    novo = repos.credenciais.hash_da_senha(usuario.id)
    assert novo != antigo
    assert hasher_rapido().verificar(novo, SENHA)


def test_token_desconhecido_e_invalido(repos, relogio) -> None:
    autenticacao = servico(repos, relogio)
    with pytest.raises(SessaoInvalida):
        autenticacao.usuario_da_sessao("qualquer-coisa")


def test_sessao_expirada_e_invalida_e_apagada(repos, relogio) -> None:
    autenticacao = servico(repos, relogio)
    aberta = autenticacao.cadastrar("Ana", "ana@exemplo.com", SENHA)
    relogio.agora = T0 + timedelta(days=7)
    with pytest.raises(SessaoInvalida):
        autenticacao.usuario_da_sessao(aberta.token)
    assert repos.sessoes.por_token_hash(hash_do_token(aberta.token)) is None


def test_sessao_de_usuario_removido_e_invalida(repos, relogio) -> None:
    autenticacao = servico(repos, relogio)
    aberta = autenticacao.cadastrar("Ana", "ana@exemplo.com", SENHA)
    repos.usuarios.remover(aberta.usuario.id)
    with pytest.raises(SessaoInvalida):
        autenticacao.usuario_da_sessao(aberta.token)


def test_sair_invalida_so_aquela_sessao(repos, relogio) -> None:
    autenticacao = servico(repos, relogio)
    primeira = autenticacao.cadastrar("Ana", "ana@exemplo.com", SENHA)
    segunda = autenticacao.entrar("ana@exemplo.com", SENHA)
    autenticacao.sair(primeira.token)
    with pytest.raises(SessaoInvalida):
        autenticacao.usuario_da_sessao(primeira.token)
    assert autenticacao.usuario_da_sessao(segunda.token).id == segunda.usuario.id
    autenticacao.sair(primeira.token)  # sair de novo não é erro


def test_limpar_sessoes_expiradas(repos, relogio) -> None:
    autenticacao = servico(repos, relogio)
    autenticacao.cadastrar("Ana", "ana@exemplo.com", SENHA)
    assert autenticacao.limpar_sessoes_expiradas() == 0
    relogio.agora = T0 + timedelta(days=8)
    assert autenticacao.limpar_sessoes_expiradas() == 1


def test_duracao_da_sessao_precisa_ser_positiva(repos) -> None:
    hasher = hasher_rapido()
    zero = timedelta(0)
    with pytest.raises(ValueError, match="duração"):
        Autenticacao(repos.usuarios, repos.credenciais, repos.sessoes, hasher, duracao_sessao=zero)
