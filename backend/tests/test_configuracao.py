from datetime import timedelta

import pytest

from app import configuracao


def test_carregar_env_local_ignora_linhas_invalidas_e_preserva_ambiente(
    monkeypatch, tmp_path
) -> None:
    arquivo = tmp_path / ".env"
    arquivo.write_text(
        "\n# comentário\nSEM_IGUAL\n =sem_nome\nCHAVE = 'valor=completo'\nEXPORTADA=arquivo\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", arquivo)
    monkeypatch.delenv("CHAVE", raising=False)
    monkeypatch.setenv("EXPORTADA", "ambiente")

    configuracao._carregar_env_local()

    assert configuracao.os.environ["CHAVE"] == "valor=completo"
    assert configuracao.os.environ["EXPORTADA"] == "ambiente"
    assert "SEM_IGUAL" not in configuracao.os.environ


def test_carregar_env_local_sem_arquivo_nao_falha(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")

    configuracao._carregar_env_local()


def test_credenciais_ana_ausentes_parciais_e_completas(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.delenv("ANA_IDENTIFICADOR", raising=False)
    monkeypatch.delenv("ANA_SENHA", raising=False)
    assert configuracao.credenciais_ana() is None

    monkeypatch.setenv("ANA_IDENTIFICADOR", "usuario")
    with pytest.raises(RuntimeError, match="Preencha ANA_IDENTIFICADOR"):
        configuracao.credenciais_ana()

    monkeypatch.setenv("ANA_SENHA", "senha")
    assert configuracao.credenciais_ana() == ("usuario", "senha")


def test_credenciais_cemaden_ausentes_parciais_e_completas(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.delenv("CEMADEN_EMAIL", raising=False)
    monkeypatch.delenv("CEMADEN_SENHA", raising=False)
    assert configuracao.credenciais_cemaden() is None

    monkeypatch.setenv("CEMADEN_EMAIL", " grupo@example.com ")
    with pytest.raises(RuntimeError, match="Preencha CEMADEN_EMAIL"):
        configuracao.credenciais_cemaden()

    monkeypatch.setenv("CEMADEN_SENHA", "senha")
    assert configuracao.credenciais_cemaden() == ("grupo@example.com", "senha")


def test_base_url_ana_usa_padrao_e_normaliza_configuracao(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.delenv("ANA_BASE_URL", raising=False)
    assert configuracao.base_url_ana() == (
        "https://www.ana.gov.br/hidrowebservice/EstacoesTelemetricas"
    )

    monkeypatch.setenv("ANA_BASE_URL", " https://ana.example/api/// ")
    assert configuracao.base_url_ana() == "https://ana.example/api"


def test_timeout_ana_usa_padrao_e_aceita_numero_positivo(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.delenv("ANA_TIMEOUT_SEGUNDOS", raising=False)
    assert configuracao.timeout_ana() == 20

    monkeypatch.setenv("ANA_TIMEOUT_SEGUNDOS", "3.5")
    assert configuracao.timeout_ana() == 3.5


@pytest.mark.parametrize("valor", ["invalido", "0", "-1"])
def test_timeout_ana_rejeita_valores_invalidos(monkeypatch, tmp_path, valor) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.setenv("ANA_TIMEOUT_SEGUNDOS", valor)

    with pytest.raises(RuntimeError, match="ANA_TIMEOUT_SEGUNDOS"):
        configuracao.timeout_ana()


def test_tipo_repositorio_padrao_e_valores_aceitos(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.delenv("REPO", raising=False)
    assert configuracao.tipo_repositorio() == "memoria"

    monkeypatch.setenv("REPO", " SQL ")
    assert configuracao.tipo_repositorio() == "sql"

    monkeypatch.setenv("REPO", "")
    assert configuracao.tipo_repositorio() == "memoria"


def test_tipo_repositorio_rejeita_valor_desconhecido(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.setenv("REPO", "mongo")

    with pytest.raises(RuntimeError, match="REPO"):
        configuracao.tipo_repositorio()


def test_url_banco_usa_sqlite_local_sem_configuracao(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert configuracao.url_banco() == "sqlite:///tapoo.db"

    monkeypatch.setenv("DATABASE_URL", " postgresql://u:s@db/tapoo ")
    assert configuracao.url_banco() == "postgresql://u:s@db/tapoo"


def test_intervalo_coleta_padrao_valor_e_desligado(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.delenv("COLETA_INTERVALO_MINUTOS", raising=False)
    assert configuracao.intervalo_coleta() == timedelta(minutes=15)

    monkeypatch.setenv("COLETA_INTERVALO_MINUTOS", "0.5")
    assert configuracao.intervalo_coleta() == timedelta(seconds=30)

    monkeypatch.setenv("COLETA_INTERVALO_MINUTOS", "0")
    assert configuracao.intervalo_coleta() is None


@pytest.mark.parametrize("valor", ["invalido", "-1", "nan", "inf", "-inf"])
def test_intervalo_coleta_rejeita_valores_invalidos(monkeypatch, tmp_path, valor) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.setenv("COLETA_INTERVALO_MINUTOS", valor)

    with pytest.raises(RuntimeError, match="COLETA_INTERVALO_MINUTOS"):
        configuracao.intervalo_coleta()


def test_duracao_sessao_padrao_e_valor(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.delenv("SESSAO_DIAS", raising=False)
    assert configuracao.duracao_sessao() == timedelta(days=30)

    monkeypatch.setenv("SESSAO_DIAS", "0.5")
    assert configuracao.duracao_sessao() == timedelta(hours=12)


@pytest.mark.parametrize("valor", ["invalido", "0", "-1", "nan", "inf"])
def test_duracao_sessao_rejeita_valores_invalidos(monkeypatch, tmp_path, valor) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.setenv("SESSAO_DIAS", valor)

    with pytest.raises(RuntimeError, match="SESSAO_DIAS"):
        configuracao.duracao_sessao()


def test_limite_de_locais_padrao_e_valor(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.delenv("LOCAIS_POR_USUARIO", raising=False)
    assert configuracao.limite_de_locais() == 20

    monkeypatch.setenv("LOCAIS_POR_USUARIO", " 5 ")
    assert configuracao.limite_de_locais() == 5


@pytest.mark.parametrize("valor", ["invalido", "2.5", "0", "-1"])
def test_limite_de_locais_rejeita_valores_invalidos(monkeypatch, tmp_path, valor) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.setenv("LOCAIS_POR_USUARIO", valor)

    with pytest.raises(RuntimeError, match="LOCAIS_POR_USUARIO"):
        configuracao.limite_de_locais()


def test_intervalo_entre_avisos_padrao_valor_e_zero(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.delenv("AVISO_INTERVALO_HORAS", raising=False)
    assert configuracao.intervalo_entre_avisos() == timedelta(hours=6)

    monkeypatch.setenv("AVISO_INTERVALO_HORAS", "1.5")
    assert configuracao.intervalo_entre_avisos() == timedelta(minutes=90)

    monkeypatch.setenv("AVISO_INTERVALO_HORAS", "0")
    assert configuracao.intervalo_entre_avisos() == timedelta(0)


@pytest.mark.parametrize("valor", ["invalido", "-1", "nan", "inf"])
def test_intervalo_entre_avisos_rejeita_valores_invalidos(monkeypatch, tmp_path, valor) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.setenv("AVISO_INTERVALO_HORAS", valor)

    with pytest.raises(RuntimeError, match="AVISO_INTERVALO_HORAS"):
        configuracao.intervalo_entre_avisos()


def test_token_do_ciclo_ausente_ou_valido(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.delenv("CICLO_TOKEN", raising=False)
    assert configuracao.token_do_ciclo() is None

    monkeypatch.setenv("CICLO_TOKEN", "  ")
    assert configuracao.token_do_ciclo() is None

    monkeypatch.setenv("CICLO_TOKEN", " " + "a" * 32 + " ")
    assert configuracao.token_do_ciclo() == "a" * 32


def test_token_do_ciclo_curto_e_recusado(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    monkeypatch.setenv("CICLO_TOKEN", "curto")

    with pytest.raises(RuntimeError, match="CICLO_TOKEN"):
        configuracao.token_do_ciclo()


VARIAVEIS_EMAIL = (
    "CANAL_EMAIL",
    "SMTP_HOST",
    "SMTP_PORTA",
    "SMTP_USUARIO",
    "SMTP_SENHA",
    "SMTP_REMETENTE",
    "SMTP_SEGURANCA",
    "APP_URL",
    "API_URL_PUBLICA",
    "DESCADASTRO_SEGREDO",
)


@pytest.fixture
def ambiente_email(monkeypatch, tmp_path):
    monkeypatch.setattr(configuracao, "_ARQUIVO_ENV", tmp_path / "ausente")
    for nome in VARIAVEIS_EMAIL:
        monkeypatch.delenv(nome, raising=False)

    def completo(**extra: str) -> None:
        valores = {
            "SMTP_HOST": "smtp.test",
            "SMTP_REMETENTE": "avisos@hybro.test",
            "APP_URL": "https://app.test",
            "API_URL_PUBLICA": "https://api.test",
            "DESCADASTRO_SEGREDO": "s" * 32,
            **extra,
        }
        for nome, valor in valores.items():
            monkeypatch.setenv(nome, valor)

    return completo


def test_sem_smtp_o_email_fica_so_no_log(ambiente_email) -> None:
    assert configuracao.configuracao_email() is None
    assert configuracao.segredo_descadastro() is None


def test_canal_log_ignora_o_smtp_configurado(ambiente_email, monkeypatch) -> None:
    ambiente_email()
    monkeypatch.setenv("CANAL_EMAIL", "log")
    assert configuracao.configuracao_email() is None


def test_smtp_completo_com_porta_padrao_por_seguranca(ambiente_email, monkeypatch) -> None:
    ambiente_email(SMTP_USUARIO="u", SMTP_SENHA="p")
    config = configuracao.configuracao_email()
    assert config is not None
    assert (config.host, config.porta, config.seguranca) == ("smtp.test", 587, "starttls")
    assert (config.usuario, config.senha) == ("u", "p")
    assert (config.url_app, config.url_api) == ("https://app.test", "https://api.test")

    monkeypatch.setenv("SMTP_SEGURANCA", "SSL")
    assert configuracao.configuracao_email().porta == 465
    monkeypatch.setenv("SMTP_PORTA", "2525")
    assert configuracao.configuracao_email().porta == 2525


def test_smtp_exige_o_que_falta(ambiente_email, monkeypatch) -> None:
    monkeypatch.setenv("CANAL_EMAIL", "smtp")
    with pytest.raises(RuntimeError) as erro:
        configuracao.configuracao_email()
    for nome in (
        "SMTP_HOST",
        "SMTP_REMETENTE",
        "APP_URL",
        "API_URL_PUBLICA",
        "DESCADASTRO_SEGREDO",
    ):
        assert nome in str(erro.value)

    monkeypatch.delenv("CANAL_EMAIL")
    monkeypatch.setenv("SMTP_HOST", "smtp.test")  # o host sozinho já liga o email
    with pytest.raises(RuntimeError, match="SMTP_REMETENTE"):
        configuracao.configuracao_email()


@pytest.mark.parametrize(
    ("variavel", "valor", "mensagem"),
    [
        ("CANAL_EMAIL", "pombo", "CANAL_EMAIL"),
        ("SMTP_SEGURANCA", "tls", "SMTP_SEGURANCA"),
        ("SMTP_SEGURANCA", "nenhuma", "SMTP_SEGURANCA"),
        ("SMTP_PORTA", "abc", "SMTP_PORTA"),
        ("DESCADASTRO_SEGREDO", "curto", "32 caracteres"),
    ],
)
def test_configuracao_de_email_invalida(
    ambiente_email, monkeypatch, variavel: str, valor: str, mensagem: str
) -> None:
    ambiente_email()
    monkeypatch.setenv(variavel, valor)
    with pytest.raises(RuntimeError, match=mensagem):
        configuracao.configuracao_email()
