from app.infra.seguranca.argon2 import HasherArgon2
from tests.seguranca import hasher_rapido


def test_gerar_e_verificar() -> None:
    hasher = hasher_rapido()
    senha_hash = hasher.gerar("senha-secreta")
    assert senha_hash.startswith("$argon2id$")
    assert "senha-secreta" not in senha_hash
    assert hasher.verificar(senha_hash, "senha-secreta")
    assert not hasher.verificar(senha_hash, "outra-senha")


def test_mesma_senha_gera_hashes_diferentes() -> None:
    hasher = hasher_rapido()
    primeiro = hasher.gerar("senha-secreta")
    segundo = hasher.gerar("senha-secreta")
    assert primeiro != segundo


def test_hash_ilegivel_nao_lanca() -> None:
    hasher = hasher_rapido()
    assert not hasher.verificar("nao-e-um-hash", "senha")
    assert hasher.precisa_atualizar("nao-e-um-hash")


def test_hash_com_parametros_fracos_precisa_atualizar() -> None:
    fraco = hasher_rapido().gerar("senha-secreta")
    padrao = HasherArgon2()
    assert padrao.precisa_atualizar(fraco)
    assert padrao.verificar(fraco, "senha-secreta")
    assert not padrao.precisa_atualizar(padrao.gerar("senha-secreta"))
