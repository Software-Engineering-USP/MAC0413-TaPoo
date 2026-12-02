"""Leitura simples de configuração por ambiente e arquivo local `.env`."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

_ARQUIVO_ENV = Path(__file__).resolve().parents[2] / ".env"


def _carregar_env_local() -> None:
    """Carrega `.env` no desenvolvimento sem substituir variáveis já exportadas."""
    if not _ARQUIVO_ENV.is_file():
        return
    for linha in _ARQUIVO_ENV.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        nome, valor = linha.split("=", 1)
        nome, valor = nome.strip(), valor.strip().strip("\"'")
        if nome:
            os.environ.setdefault(nome, valor)


def credenciais_ana() -> tuple[str, str] | None:
    """Retorna credenciais completas; rejeita configuração parcial."""
    _carregar_env_local()
    identificador = os.getenv("ANA_IDENTIFICADOR", "").strip()
    senha = os.getenv("ANA_SENHA", "")
    if bool(identificador) != bool(senha):
        raise RuntimeError("Preencha ANA_IDENTIFICADOR e ANA_SENHA juntos no arquivo .env.")
    return (identificador, senha) if identificador and senha else None


def credenciais_cemaden() -> tuple[str, str] | None:
    """E-mail e senha do PED do Cemaden (#245); sem elas, o Cemaden fica sem leituras."""
    _carregar_env_local()
    email = os.getenv("CEMADEN_EMAIL", "").strip()
    senha = os.getenv("CEMADEN_SENHA", "")
    if bool(email) != bool(senha):
        raise RuntimeError("Preencha CEMADEN_EMAIL e CEMADEN_SENHA juntos no arquivo .env.")
    return (email, senha) if email and senha else None


def base_url_ana() -> str:
    _carregar_env_local()
    return (
        os.getenv(
            "ANA_BASE_URL",
            "https://www.ana.gov.br/hidrowebservice/EstacoesTelemetricas",
        )
        .strip()
        .rstrip("/")
    )


def intervalo_coleta() -> timedelta | None:
    """Intervalo da coleta periódica (`COLETA_INTERVALO_MINUTOS`, padrão 15); 0 desliga."""
    _carregar_env_local()
    try:
        minutos = float(os.getenv("COLETA_INTERVALO_MINUTOS", "15"))
    except ValueError as erro:
        raise RuntimeError("COLETA_INTERVALO_MINUTOS precisa ser um número.") from erro
    # `float` aceita "nan" e "inf": NaN passaria nas comparações abaixo e desligaria o
    # agendador sem aviso, e infinito estouraria `timedelta` com `OverflowError`.
    if not math.isfinite(minutos):
        raise RuntimeError("COLETA_INTERVALO_MINUTOS precisa ser um número finito.")
    if minutos < 0:
        raise RuntimeError("COLETA_INTERVALO_MINUTOS não pode ser negativo.")
    return timedelta(minutes=minutos) if minutos > 0 else None


def timeout_ana() -> float:
    _carregar_env_local()
    try:
        valor = float(os.getenv("ANA_TIMEOUT_SEGUNDOS", "20"))
    except ValueError as erro:
        raise RuntimeError("ANA_TIMEOUT_SEGUNDOS precisa ser um número.") from erro
    if valor <= 0:
        raise RuntimeError("ANA_TIMEOUT_SEGUNDOS precisa ser maior que zero.")
    return valor


def arquivo_cenario_simulado() -> Path | None:
    """Caminho opcional do JSON com estações e perfis da fonte simulada."""
    _carregar_env_local()
    caminho = os.getenv("CENARIO_SIMULADO", "").strip()
    return Path(caminho).expanduser() if caminho else None


def arquivo_regras() -> Path | None:
    """Arquivo de regras; ANA não usa os limiares fictícios do cenário de demonstração."""
    _carregar_env_local()
    caminho = os.getenv("REGRAS_ARQUIVO", "").strip()
    return Path(caminho).expanduser() if caminho else None


REPOSITORIOS = ("memoria", "sql")


def tipo_repositorio() -> str:
    """Onde os dados ficam: `REPO=memoria` (padrão, some ao reiniciar) ou `REPO=sql`."""
    _carregar_env_local()
    valor = os.getenv("REPO", "memoria").strip().casefold() or "memoria"
    if valor not in REPOSITORIOS:
        raise RuntimeError(f"REPO precisa ser um de: {', '.join(REPOSITORIOS)}.")
    return valor


def url_banco() -> str:
    """URL do banco usado com `REPO=sql`. Sem `DATABASE_URL`, um SQLite local."""
    _carregar_env_local()
    return os.getenv("DATABASE_URL", "").strip() or "sqlite:///tapoo.db"


def duracao_sessao() -> timedelta:
    """Validade de uma sessão de login (`SESSAO_DIAS`, padrão 30)."""
    _carregar_env_local()
    try:
        dias = float(os.getenv("SESSAO_DIAS", "30"))
    except ValueError as erro:
        raise RuntimeError("SESSAO_DIAS precisa ser um número.") from erro
    if not math.isfinite(dias) or dias <= 0:
        raise RuntimeError("SESSAO_DIAS precisa ser um número maior que zero.")
    return timedelta(days=dias)


def limite_de_locais() -> int:
    """Quantos locais cada conta pode salvar (`LOCAIS_POR_USUARIO`, padrão 20)."""
    _carregar_env_local()
    valor = os.getenv("LOCAIS_POR_USUARIO", "20").strip()
    try:
        limite = int(valor)
    except ValueError as erro:
        raise RuntimeError("LOCAIS_POR_USUARIO precisa ser um número inteiro.") from erro
    if limite <= 0:
        raise RuntimeError("LOCAIS_POR_USUARIO precisa ser maior que zero.")
    return limite


def intervalo_entre_avisos() -> timedelta:
    """Tempo mínimo entre dois avisos do mesmo local (`AVISO_INTERVALO_HORAS`, padrão 6).

    Um alerta mais grave que o último aviso sai mesmo antes do intervalo; 0 tira o limite.
    """
    _carregar_env_local()
    try:
        horas = float(os.getenv("AVISO_INTERVALO_HORAS", "6"))
    except ValueError as erro:
        raise RuntimeError("AVISO_INTERVALO_HORAS precisa ser um número.") from erro
    if not math.isfinite(horas) or horas < 0:
        raise RuntimeError("AVISO_INTERVALO_HORAS precisa ser um número finito e não negativo.")
    return timedelta(hours=horas)


def token_do_ciclo() -> str | None:
    """Segredo de `POST /interno/ciclo` (`CICLO_TOKEN`). Sem ele, a rota responde 404."""
    _carregar_env_local()
    token = os.getenv("CICLO_TOKEN", "").strip()
    if token and len(token) < TAMANHO_MINIMO_TOKEN_CICLO:
        raise RuntimeError(
            f"CICLO_TOKEN precisa ter ao menos {TAMANHO_MINIMO_TOKEN_CICLO} caracteres."
        )
    return token or None


# Um token aleatório de 32 caracteres (ex.: `openssl rand -hex 16`) não é adivinhável.
TAMANHO_MINIMO_TOKEN_CICLO = 32


# Mesmo critério do CICLO_TOKEN: 32 caracteres aleatórios não são adivinháveis.
TAMANHO_MINIMO_SEGREDO_DESCADASTRO = 32


def segredo_descadastro() -> str | None:
    """Segredo que assina os links de descadastro (`DESCADASTRO_SEGREDO`).

    Sem ele, a rota de descadastro responde 404 e não há canal de email.
    """
    _carregar_env_local()
    segredo = os.getenv("DESCADASTRO_SEGREDO", "").strip()
    if segredo and len(segredo) < TAMANHO_MINIMO_SEGREDO_DESCADASTRO:
        raise RuntimeError(
            "DESCADASTRO_SEGREDO precisa ter ao menos "
            f"{TAMANHO_MINIMO_SEGREDO_DESCADASTRO} caracteres."
        )
    return segredo or None


@dataclass(frozen=True, slots=True)
class ConfigEmail:
    host: str
    porta: int
    remetente: str
    usuario: str | None
    senha: str | None
    seguranca: str
    url_app: str
    url_api: str
    segredo_descadastro: str


def configuracao_email() -> ConfigEmail | None:
    """Canal de email por `CANAL_EMAIL=smtp|log`; `None` quer dizer "só no log".

    Sem `CANAL_EMAIL`, o email liga sozinho quando `SMTP_HOST` está definido, como a
    `FONTE` faz com as credenciais da ANA. Ligado, ele exige o remetente, as URLs do app
    e da API (para os links) e o segredo dos links de descadastro.
    """
    _carregar_env_local()
    escolha = os.getenv("CANAL_EMAIL", "").strip().casefold()
    if escolha not in ("", "log", "smtp"):
        raise RuntimeError("CANAL_EMAIL precisa ser log ou smtp.")
    host = os.getenv("SMTP_HOST", "").strip()
    if escolha == "log" or (escolha == "" and not host):
        return None

    valores = {
        nome: os.getenv(nome, "").strip()
        for nome in ("SMTP_HOST", "SMTP_REMETENTE", "APP_URL", "API_URL_PUBLICA")
    }
    faltando = [nome for nome, valor in valores.items() if not valor]
    segredo = segredo_descadastro()
    if segredo is None:
        faltando.append("DESCADASTRO_SEGREDO")
    if faltando:
        raise RuntimeError("O canal de email (SMTP) exige: " + ", ".join(faltando) + ".")

    seguranca = os.getenv("SMTP_SEGURANCA", "starttls").strip().casefold() or "starttls"
    if seguranca not in ("starttls", "ssl"):
        raise RuntimeError("SMTP_SEGURANCA precisa ser starttls ou ssl.")
    porta_padrao = "465" if seguranca == "ssl" else "587"
    try:
        porta = int(os.getenv("SMTP_PORTA", "").strip() or porta_padrao)
    except ValueError as erro:
        raise RuntimeError("SMTP_PORTA precisa ser um número inteiro.") from erro

    return ConfigEmail(
        host=valores["SMTP_HOST"],
        porta=porta,
        remetente=valores["SMTP_REMETENTE"],
        usuario=os.getenv("SMTP_USUARIO", "").strip() or None,
        senha=os.getenv("SMTP_SENHA") or None,
        seguranca=seguranca,
        url_app=valores["APP_URL"],
        url_api=valores["API_URL_PUBLICA"],
        segredo_descadastro=segredo,
    )
