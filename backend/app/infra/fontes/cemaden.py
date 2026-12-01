"""Adaptador das leituras de chuva da Plataforma de Entrega de Dados (PED) do Cemaden (#245).

O inventário continua vindo da ANA, que também lista as estações do Cemaden. Esta fonte
só busca as leituras delas. Detalhes da API, conferidos em 2026-12-01, em `docs/apis.md`.
"""

from __future__ import annotations

import json
import logging
import time
import unicodedata
from collections import defaultdict, deque
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.aplicacao.filtros import FiltroEstacoes
from app.aplicacao.portas import EstacaoRepositorio, FonteDadosHidrologicos
from app.dominio.enums import NivelConsistencia, ProvedorLeituras
from app.dominio.erros import FonteIndisponivel
from app.dominio.estacao import Estacao
from app.dominio.medicao import Medicao, MedicaoChuva
from app.dominio.periodo import Periodo
from app.dominio.tempo import exigir_utc

logger = logging.getLogger(__name__)

_URL_TOKEN_PADRAO = "https://sgaa.cemaden.gov.br/SGAA/rest/controle-token/tokens"
_URL_DADOS_PADRAO = "https://sws.cemaden.gov.br/PED/rest"
_REDE_CEMADEN = 11
_SENSOR_CHUVA = 10
_TIPO_PLUVIOMETRICA = "pluviometrica"
# A API aceita até 31 dias por consulta (mais que isso é HTTP 400). Janelas do tamanho
# máximo gastam menos requisições, que são limitadas: um mês custa uma só. O tempo de
# resposta varia muito: a mesma consulta de um mês levou de 2 s a 80 s.
_JANELA_MAXIMA = timedelta(days=31)
# A API aceita 12 requisições por minuto; o segundo a mais é margem para o relógio de lá.
_REQUISICOES_POR_MINUTO = 12
_INTERVALO_DO_LIMITE = 61.0
# Períodos recentes (a coleta periódica) saem de uma consulta da UF inteira, guardada por
# alguns minutos: um ciclo gasta uma requisição por UF, não uma por estação.
_JANELA_DA_UF = timedelta(hours=6)
_VALIDADE_DA_UF = timedelta(minutes=5)
# O que a coleta periódica pede para trás: cabe na consulta da UF com folga, então nem a
# primeira coleta de uma estação (que pediria 2 dias) gasta uma requisição só dela.
_JANELA_DA_COLETA = timedelta(hours=5)
# O token vale 4 h; renovamos antes, e também sempre que a API o recusar (401).
_VALIDADE_TOKEN = timedelta(hours=3, minutes=50)
# O cadastro nacional (cerca de 5.700 estações, 3 MB) muda pouco. Já respondeu em 1,6 s
# e em 62 s; como é diário, tem um timeout próprio, maior.
_VALIDADE_CADASTRO = timedelta(hours=24)
_TIMEOUT_CADASTRO = 120.0
_PAUSA_APOS_FALHA = timedelta(minutes=5)
_FORMATO_DATA_PED = "%Y%m%d%H%M"
_MAX_CONSULTAS_SIMULTANEAS = 5


class ErroFonteCemaden(FonteIndisponivel):
    """Falha de autenticação, comunicação ou interpretação da resposta do Cemaden."""


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.casefold())
    return " ".join("".join(c for c in decomposto if not unicodedata.combining(c)).split())


def _nome_local(estacao: Estacao) -> str:
    """A ANA nomeia as estações do Cemaden como "MUNICÍPIO_Nome"; o Cemaden, só "Nome"."""
    return _normalizar(estacao.nome.split("_", 1)[-1])


def _tem_prefixo(item: dict[str, Any], prefixo: str) -> bool:
    """O código do Cemaden é o prefixo da ANA seguido de exatamente uma letra."""
    codigo = str(item.get("codestacao", ""))
    return codigo.startswith(prefixo) and len(codigo) == len(prefixo) + 1


def resolver_codigo(estacao: Estacao, cadastro: Iterable[dict[str, Any]]) -> str | None:
    """Código do Cemaden (ex.: 355030853A) da estação que a ANA lista como 355030853.

    O `Codigo_Adicional` da ANA é o código do Cemaden sem a letra final, mas o mesmo
    prefixo pode ter várias letras (pluviométrica, hidrológica, geotécnica, ou duas
    pluviométricas). Desempata pelo tipo e depois pelo nome.
    """
    prefixo = (estacao.codigo_adicional or "").strip()
    if not prefixo:
        return None
    candidatas = [item for item in cadastro if _tem_prefixo(item, prefixo)]
    for filtro in (
        lambda item: True,
        lambda item: (
            _normalizar(str(item.get("tipoestacao_descricao") or "")) == _TIPO_PLUVIOMETRICA
        ),
        lambda item: _normalizar(str(item.get("nome") or "")) == _nome_local(estacao),
    ):
        candidatas = [item for item in candidatas if filtro(item)]
        if len(candidatas) == 1:
            return str(candidatas[0]["codestacao"])
    return None


Registro = dict[str, str]


def ler_chuva_por_estacao(texto: str) -> dict[str, list[Registro]]:
    """Linhas de chuva de `/pcds/dados_pcd` ou `/pcds/dados_rede`, por código do Cemaden.

    As duas respondem texto com `;` e horário em UTC, depois de um aviso ("OBS.: PCD com
    horario UTC!"). Sem dados, a API responde 202 com "Info / Nenhum resultado…".
    """
    linhas = [linha.strip() for linha in texto.splitlines()]
    try:
        inicio = next(i for i, linha in enumerate(linhas) if linha.startswith("cod.estacao;"))
    except StopIteration:
        return {}
    colunas = linhas[inicio].split(";")
    por_estacao: dict[str, list[Registro]] = defaultdict(list)
    for linha in linhas[inicio + 1 :]:
        registro = dict(zip(colunas, linha.split(";"), strict=False))
        if linha and registro.get("sensor") == "chuva":
            por_estacao[registro.get("cod.estacao", "")].append(registro)
    return dict(por_estacao)


def interpretar_dados_pcd(texto: str, codigo: int) -> list[MedicaoChuva]:
    """Chuva de uma resposta da API como medições da estação `codigo` (da ANA)."""
    registros = [r for lista in ler_chuva_por_estacao(texto).values() for r in lista]
    return _medicoes(registros, codigo)


def _medicoes(registros: Iterable[Registro], codigo: int) -> list[MedicaoChuva]:
    """Linhas que não puderem ser lidas são ignoradas, como na fonte da ANA."""
    medicoes = []
    for registro in registros:
        try:
            data_hora = datetime.strptime(registro["datahora"], "%Y-%m-%d %H:%M:%S")
            qualificacao = (registro.get("qualificacao") or "").strip() or None
            medicoes.append(
                MedicaoChuva(
                    codigo_estacao=codigo,
                    data_hora_utc=data_hora.replace(tzinfo=UTC),
                    valor=float(registro["valor"]),
                    consistencia=NivelConsistencia.BRUTO,
                    status_fonte=qualificacao,
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return medicoes


class LimiteDeRequisicoes:
    """No máximo `maximo` requisições a cada `intervalo` segundos (janela deslizante).

    Quem passaria do limite espera a vez, em vez de levar um erro da API. As threads
    esperam em fila: a trava fica com quem está dormindo até a sua vez chegar.
    """

    def __init__(
        self,
        maximo: int = _REQUISICOES_POR_MINUTO,
        intervalo: float = _INTERVALO_DO_LIMITE,
        *,
        relogio: Callable[[], float] = time.monotonic,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._maximo = maximo
        self._intervalo = intervalo
        self._relogio = relogio
        self._dormir = dormir
        self._marcas: deque[float] = deque()
        self._lock = Lock()

    def aguardar(self) -> None:
        with self._lock:
            agora = self._descartar_antigas()
            if len(self._marcas) >= self._maximo:
                self._dormir(self._marcas[0] + self._intervalo - agora)
                agora = self._descartar_antigas()
            self._marcas.append(agora)

    def _descartar_antigas(self) -> float:
        agora = self._relogio()
        while self._marcas and self._marcas[0] <= agora - self._intervalo:
            self._marcas.popleft()
        return agora


class FonteCemaden(FonteDadosHidrologicos):
    """Busca a chuva das estações pluviométricas do Cemaden na API do PED.

    O login (e-mail e senha) gera um token de 4 h, renovado sozinho. As credenciais
    nunca entram em mensagens de erro nem no log.

    A API aceita 12 requisições por minuto. Para caber nisso, toda requisição passa pelo
    `LimiteDeRequisicoes`, a coleta lê a UF inteira de uma vez e períodos longos vão em
    janelas de 31 dias.
    """

    carregar_na_inicializacao = False
    provedores_de_leituras = frozenset({ProvedorLeituras.CEMADEN})

    def __init__(
        self,
        email: str,
        senha: str,
        estacoes: EstacaoRepositorio,
        *,
        url_token: str = _URL_TOKEN_PADRAO,
        url_dados: str = _URL_DADOS_PADRAO,
        timeout: float = 60.0,
        relogio: Callable[[], datetime] = lambda: datetime.now(UTC),
        limite: LimiteDeRequisicoes | None = None,
    ) -> None:
        if not email.strip() or not senha.strip():
            raise ValueError("e-mail e senha do Cemaden são obrigatórios")
        self._email = email.strip()
        self._senha = senha
        self._estacoes = estacoes
        self._url_token = url_token
        self._url_dados = url_dados.rstrip("/")
        self._timeout = timeout
        self._relogio = relogio
        self._token: str | None = None
        self._token_expira_em: datetime | None = None
        self._token_lock = Lock()
        self._cadastro: dict[str, list[dict[str, Any]]] | None = None
        self._cadastro_expira_em: datetime | None = None
        self._cadastro_lock = Lock()
        self._cadastro_falhou_em: datetime | None = None
        self._sem_correspondente: set[int] = set()
        self._limite = limite or LimiteDeRequisicoes()
        self._por_uf: dict[str, tuple[datetime, dict[str, list[Registro]]]] = {}
        self._por_uf_lock = Lock()

    # O inventário vem da ANA; esta fonte não lista estações.
    def listar_estacoes(self, filtro: FiltroEstacoes) -> list[Estacao]:
        return []

    def buscar_estacao(self, codigo: int) -> Estacao | None:
        return None

    def janela_maxima_da_coleta(self, codigo: int) -> timedelta | None:
        """A coleta pede só o que cabe na consulta da UF: uma requisição por UF por ciclo.

        Sem isso, a primeira coleta de cada estação (2 dias) e a de uma estação que ficou
        horas sem transmitir iriam, cada uma, para a consulta só da estação. Com centenas
        de estações, o primeiro ciclo levaria perto de uma hora no limite de 12 por minuto.
        O que for mais antigo continua disponível sob demanda (página e chuva do mês).
        """
        return _JANELA_DA_COLETA

    def buscar_medicoes(
        self, codigo: int, periodo: Periodo, alteradas_desde: datetime | None = None
    ) -> list[Medicao]:
        """Chuva da estação no período.

        Período recente (a coleta): sai da consulta da UF inteira, que serve às outras
        estações da UF por alguns minutos. Mais antigo: consulta só da estação, em janelas
        de até 31 dias. Estação sem correspondente no cadastro do Cemaden (≈10% das que a
        ANA lista, aparentemente desativadas) não tem leituras: devolve vazio, sem erro.
        """
        del alteradas_desde  # A API filtra pela data da leitura.
        periodo = Periodo(exigir_utc(periodo.inicio), exigir_utc(periodo.fim))
        estacao = self._estacoes.por_codigo(codigo)
        codigo_cemaden = None if estacao is None else self.codigo_cemaden(estacao)
        if estacao is None or codigo_cemaden is None:
            return []
        if estacao.uf and periodo.inicio >= self._relogio() - _JANELA_DA_UF + _VALIDADE_DA_UF:
            registros = self._chuva_recente_da_uf(estacao.uf).get(codigo_cemaden, [])
            medicoes_uf = _medicoes(registros, codigo)
            return sorted(
                (m for m in medicoes_uf if periodo.contem(m.data_hora_utc)),
                key=lambda m: m.data_hora_utc,
            )
        janelas = self._janelas(periodo)

        def consultar(janela: tuple[datetime, datetime]) -> str:
            inicio, fim = janela
            return self._get(
                "/pcds/dados_pcd",
                {
                    "rede": _REDE_CEMADEN,
                    "codigo": codigo_cemaden,
                    "sensor": _SENSOR_CHUVA,
                    "inicio": inicio.strftime(_FORMATO_DATA_PED),
                    "fim": fim.strftime(_FORMATO_DATA_PED),
                },
            )

        if len(janelas) == 1:
            respostas = [consultar(janelas[0])]
        else:
            # Se uma janela falhar, a busca inteira falha: só parte do mês subestimaria a
            # chuva acumulada sem aviso. O token é obtido antes, para todas o reusarem.
            self._obter_token()
            workers = min(len(janelas), _MAX_CONSULTAS_SIMULTANEAS)
            with ThreadPoolExecutor(max_workers=workers) as executor:
                respostas = list(executor.map(consultar, janelas))
        medicoes: dict[datetime, MedicaoChuva] = {}
        for texto in respostas:
            for medicao in interpretar_dados_pcd(texto, codigo):
                if periodo.contem(medicao.data_hora_utc):
                    medicoes[medicao.data_hora_utc] = medicao
        return [medicoes[data_hora] for data_hora in sorted(medicoes)]

    def _chuva_recente_da_uf(self, uf: str) -> dict[str, list[Registro]]:
        with self._por_uf_lock:
            agora = self._relogio()
            guardada = self._por_uf.get(uf)
            if guardada is not None and agora - guardada[0] < _VALIDADE_DA_UF:
                return guardada[1]
            texto = self._get(
                "/pcds/dados_rede",
                {
                    "rede": _REDE_CEMADEN,
                    "uf": uf,
                    "sensor": _SENSOR_CHUVA,
                    "inicio": (agora - _JANELA_DA_UF).strftime(_FORMATO_DATA_PED),
                    "fim": agora.strftime(_FORMATO_DATA_PED),
                },
            )
            por_estacao = ler_chuva_por_estacao(texto)
            self._por_uf[uf] = (agora, por_estacao)
            return por_estacao

    def codigo_cemaden(self, estacao: Estacao) -> str | None:
        codigo = estacao.codigo
        if not estacao.codigo_adicional:
            return None
        candidatas = self._cadastro_por_prefixo().get(estacao.codigo_adicional.strip(), [])
        encontrado = resolver_codigo(estacao, candidatas)
        if encontrado is None and codigo not in self._sem_correspondente:
            self._sem_correspondente.add(codigo)
            logger.warning(
                "estação %s (%s) sem correspondente único no cadastro do Cemaden",
                codigo,
                estacao.codigo_adicional,
            )
        return encontrado

    @staticmethod
    def _janelas(periodo: Periodo) -> list[tuple[datetime, datetime]]:
        janelas = []
        inicio = periodo.inicio
        while True:
            fim = min(inicio + _JANELA_MAXIMA, periodo.fim)
            janelas.append((inicio, fim))
            if fim >= periodo.fim:
                return janelas
            inicio = fim

    def _cadastro_por_prefixo(self) -> dict[str, list[dict[str, Any]]]:
        """Cadastro nacional por prefixo, baixado uma vez por dia.

        Se a renovação falhar, segue com o cadastro anterior. Sem nenhum, falha e só
        tenta de novo depois de `_PAUSA_APOS_FALHA`: senão cada estação do ciclo pediria
        o cadastro outra vez, gastando o limite de requisições num servidor lento.
        """
        with self._cadastro_lock:
            agora = self._relogio()
            expira_em = self._cadastro_expira_em
            if self._cadastro is not None and expira_em is not None and agora < expira_em:
                return self._cadastro
            if self._cadastro_falhou_em is not None and (
                agora - self._cadastro_falhou_em < _PAUSA_APOS_FALHA
            ):
                raise ErroFonteCemaden("O cadastro do Cemaden está indisponível.")
            try:
                self._cadastro = self._baixar_cadastro()
            except ErroFonteCemaden:
                if self._cadastro is None:
                    self._cadastro_falhou_em = agora
                    raise
                logger.warning("Cemaden: cadastro não renovado; seguindo com o anterior")
                self._cadastro_expira_em = agora + _PAUSA_APOS_FALHA
                return self._cadastro
            self._cadastro_falhou_em = None
            self._cadastro_expira_em = agora + _VALIDADE_CADASTRO
            return self._cadastro

    def _baixar_cadastro(self) -> dict[str, list[dict[str, Any]]]:
        texto = self._get(
            "/pcds-cadastro/dados-cadastrais",
            {"formato": "JSON"},
            timeout=max(self._timeout, _TIMEOUT_CADASTRO),
        )
        try:
            itens = json.loads(texto)
        except json.JSONDecodeError as erro:
            raise ErroFonteCemaden("O cadastro do Cemaden veio ilegível.") from erro
        if not isinstance(itens, list):
            raise ErroFonteCemaden("O cadastro do Cemaden veio em formato inesperado.")
        por_prefixo: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in itens:
            if isinstance(item, dict) and item.get("codestacao"):
                por_prefixo[str(item["codestacao"])[:-1]].append(item)
        return dict(por_prefixo)

    def _get(self, rota: str, parametros: dict[str, Any], *, timeout: float | None = None) -> str:
        url = f"{self._url_dados}{rota}?{urlencode(parametros)}"
        timeout = self._timeout if timeout is None else timeout
        for tentativa in range(2):
            token = self._obter_token()
            self._limite.aguardar()
            try:
                return self._abrir(Request(url, headers={"token": token}), rota, timeout)
            except HTTPError as erro:
                corpo = self._corpo_do_erro(erro)
                if tentativa == 0 and self._repetir_apos(erro.code, corpo, token, rota):
                    continue
                logger.warning("Cemaden %s: HTTP %s: %s", rota, erro.code, corpo[:200])
                raise ErroFonteCemaden(
                    f"A consulta à API do Cemaden falhou (HTTP {erro.code})."
                ) from erro
        raise ErroFonteCemaden("A consulta à API do Cemaden falhou depois de repetir.")

    def _repetir_apos(self, codigo_http: int, corpo: str, token: str, rota: str) -> bool:
        """Se vale tentar de novo depois deste erro HTTP (só na primeira tentativa).

        - 401 (token expirado) ou 400 sobre o token (em branco): pede outro token.
        - 5xx: o servidor às vezes responde 500 e, na tentativa seguinte, 200.
        """
        if codigo_http == 401 or "token" in corpo.casefold():
            self._invalidar_token(token)
            return True
        if codigo_http >= 500:
            logger.info("Cemaden %s: HTTP %s; tentando de novo", rota, codigo_http)
            return True
        return False

    def _abrir(self, requisicao: Request, rota: str, timeout: float) -> str:
        """Faz a requisição; erros HTTP sobem para `_get`, os de rede viram erro da fonte."""
        try:
            with urlopen(requisicao, timeout=timeout) as resposta:
                return resposta.read().decode("utf-8")
        except HTTPError:
            raise
        except TimeoutError as erro:
            raise self._erro_de_tempo(rota, timeout) from erro
        except URLError as erro:
            if isinstance(erro.reason, TimeoutError):
                raise self._erro_de_tempo(rota, timeout) from erro
            logger.warning("Cemaden %s: falha de rede: %s", rota, erro.reason)
            raise ErroFonteCemaden("A consulta à API do Cemaden falhou (rede).") from erro
        except (OSError, UnicodeDecodeError) as erro:
            logger.warning("Cemaden %s: resposta ilegível: %s", rota, type(erro).__name__)
            raise ErroFonteCemaden("A consulta à API do Cemaden falhou.") from erro

    @staticmethod
    def _erro_de_tempo(rota: str, timeout: float) -> ErroFonteCemaden:
        logger.warning("Cemaden %s: sem resposta em %gs", rota, timeout)
        return ErroFonteCemaden(f"O Cemaden não respondeu à consulta em {timeout:g} segundos.")

    @staticmethod
    def _corpo_do_erro(erro: HTTPError) -> str:
        try:
            return erro.read().decode("utf-8", errors="replace").strip()
        except OSError:
            return ""
        finally:
            erro.close()

    def _obter_token(self) -> str:
        with self._token_lock:
            agora = self._relogio()
            if self._token and self._token_expira_em and agora < self._token_expira_em:
                return self._token
            corpo = json.dumps({"email": self._email, "password": self._senha}).encode()
            requisicao = Request(
                self._url_token,
                data=corpo,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                method="POST",
            )
            self._limite.aguardar()
            try:
                with urlopen(requisicao, timeout=self._timeout) as resposta:
                    dados = json.loads(resposta.read().decode("utf-8"))
            except HTTPError as erro:
                erro.close()
                logger.warning("Cemaden: autenticação recusada (HTTP %s)", erro.code)
                raise ErroFonteCemaden(
                    f"A autenticação no Cemaden foi recusada (HTTP {erro.code})."
                ) from erro
            except TimeoutError as erro:
                raise ErroFonteCemaden(
                    f"O Cemaden não respondeu à autenticação em {self._timeout:g} segundos."
                ) from erro
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as erro:
                raise ErroFonteCemaden("Não foi possível autenticar no Cemaden.") from erro
            token = dados.get("token") if isinstance(dados, dict) else None
            if not token:
                raise ErroFonteCemaden("A autenticação do Cemaden não retornou um token.")
            self._token = str(token)
            self._token_expira_em = agora + _VALIDADE_TOKEN
            return self._token

    def _invalidar_token(self, token: str) -> None:
        with self._token_lock:
            if self._token == token:
                self._token = None
                self._token_expira_em = None
