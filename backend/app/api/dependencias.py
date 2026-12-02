"""Composição da aplicação: liga as portas às implementações concretas.

É o único lugar que conhece `app.infra`. Trocar memória por SQL (`REPO`), ou
`FonteSimulada` por `FonteAna`, muda só este arquivo.
"""

import logging
import os
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.aplicacao.autenticacao import Autenticacao
from app.aplicacao.avisos import AvisarLocaisAfetados
from app.aplicacao.chuva_mensal import CompararChuvaComNormal
from app.aplicacao.coleta import ColetarMedicoes
from app.aplicacao.consulta import ConsultarDados
from app.aplicacao.erros import NaoAutenticado
from app.aplicacao.fonte_roteada import FonteRoteada
from app.aplicacao.locais_salvos import GerenciarLocaisSalvos
from app.aplicacao.monitoramento import MonitorarEstacoes
from app.aplicacao.portas import (
    AlertaRepositorio,
    CanalDeNotificacao,
    CredencialRepositorio,
    EstacaoRepositorio,
    FonteDadosHidrologicos,
    FonteDePrevisao,
    HasherDeSenha,
    LocalSalvoRepositorio,
    MedicaoRepositorio,
    NormaisClimatologicas,
    NotificacaoRepositorio,
    PreferenciaRepositorio,
    RegraRepositorio,
    SessaoRepositorio,
    TokensDeDescadastro,
    UsuarioRepositorio,
)
from app.aplicacao.preferencias import Descadastrar, GerenciarPreferencias
from app.aplicacao.regras_padrao import RegrasComPadraoDeChuva
from app.aplicacao.sincronizacao import VALIDADE_CACHE, SincronizarEstacoes
from app.configuracao import (
    ConfigEmail,
    arquivo_cenario_simulado,
    arquivo_regras,
    base_url_ana,
    configuracao_email,
    credenciais_ana,
    credenciais_cemaden,
    duracao_sessao,
    intervalo_entre_avisos,
    limite_de_locais,
    segredo_descadastro,
    timeout_ana,
    tipo_repositorio,
    url_banco,
)
from app.dominio.alerta import RegraAlerta
from app.dominio.enums import OrigemDados, ProvedorLeituras
from app.dominio.erros import FonteIndisponivel
from app.dominio.notificacao import LimiteDeAvisos
from app.dominio.tempo import agora_utc
from app.dominio.usuario import Usuario
from app.infra.agendador import AgendadorColeta
from app.infra.fontes.ana import FonteAna
from app.infra.fontes.cemaden import FonteCemaden
from app.infra.fontes.openmeteo import FonteOpenMeteo
from app.infra.fontes.simulada import (
    ARQUIVO_CENARIO,
    CODIGOS_ESTACOES_SIMULADAS,
    FonteSimulada,
    exigir_estacoes_conhecidas,
    regras_de_exemplo,
)
from app.infra.memoria.repositorios import (
    AlertaRepositorioMemoria,
    CredencialRepositorioMemoria,
    EstacaoRepositorioMemoria,
    LocalSalvoRepositorioMemoria,
    MedicaoRepositorioMemoria,
    NotificacaoRepositorioMemoria,
    PreferenciaRepositorioMemoria,
    RegraRepositorioMemoria,
    SessaoRepositorioMemoria,
    UsuarioRepositorioMemoria,
)
from app.infra.normais.inmet import NormaisInmet
from app.infra.notificacao.email import CanalEmail, EnviadorSmtp
from app.infra.notificacao.log import CanalDeLog
from app.infra.persistencia.repositorios_sql import (
    AlertaRepositorioSql,
    BancoDeDados,
    CredencialRepositorioSql,
    EstacaoRepositorioSql,
    LocalSalvoRepositorioSql,
    MedicaoRepositorioSql,
    NotificacaoRepositorioSql,
    PreferenciaRepositorioSql,
    SessaoRepositorioSql,
    UsuarioRepositorioSql,
)
from app.infra.seguranca.argon2 import HasherArgon2
from app.infra.seguranca.tokens import TokensDeDescadastroHmac

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Container:
    consulta: ConsultarDados
    sincronizar: SincronizarEstacoes
    coletar: ColetarMedicoes
    chuva_mensal: CompararChuvaComNormal
    autenticacao: Autenticacao
    locais_salvos: GerenciarLocaisSalvos
    preferencias: GerenciarPreferencias
    relogio: Callable[[], datetime]
    carregar_na_inicializacao: bool = True
    origem_dados: OrigemDados = OrigemDados.REAL
    # Descadastro dos avisos pelo link do email; `None` sem `DESCADASTRO_SEGREDO`.
    descadastro: Descadastrar | None = None
    # Estações com regra de alerta; o ciclo confere se a fonte as conhece.
    codigos_com_regra: frozenset[int] = frozenset()
    # Códigos de regra que a fonte não conhece: avisados uma vez, sem nova consulta.
    regras_sem_estacao: set[int] = field(default_factory=set)
    # Estações com regra cujas leituras nenhuma fonte busca: avisadas uma vez (#243).
    regras_sem_leituras: set[int] = field(default_factory=set)
    # O agendador e `POST /interno/ciclo` podem pedir um ciclo ao mesmo tempo.
    trava_do_ciclo: threading.Lock = field(default_factory=threading.Lock)


@dataclass(frozen=True, slots=True)
class Repositorios:
    estacoes: EstacaoRepositorio
    medicoes: MedicaoRepositorio
    alertas: AlertaRepositorio
    regras: RegraRepositorio
    usuarios: UsuarioRepositorio
    locais: LocalSalvoRepositorio
    credenciais: CredencialRepositorio
    sessoes: SessaoRepositorio
    preferencias: PreferenciaRepositorio
    notificacoes: NotificacaoRepositorio


def criar_fonte(relogio: Callable[[], datetime] = agora_utc) -> FonteDadosHidrologicos:
    """Escolhe a `FonteDadosHidrologicos` pela variável de ambiente `FONTE`.

    `FONTE=ana` exige credenciais. `FONTE=fake`/`simulada` usa o cenário JSON.
    Sem `FONTE`, mantém o comportamento anterior: ANA com credenciais, simulada sem.
    """
    credencial = credenciais_ana()
    var = (os.getenv("FONTE") or "").strip().casefold()
    if var not in ("", "ana", "fake", "simulada"):
        raise RuntimeError("FONTE precisa ser um de: ana, fake, simulada.")
    if var == "ana":
        if credencial is None:
            raise RuntimeError("FONTE=ana exige ANA_IDENTIFICADOR e ANA_SENHA.")
        return FonteAna(*credencial, base_url=base_url_ana(), timeout=timeout_ana())
    if var in ("fake", "simulada"):
        return FonteSimulada(relogio(), arquivo=arquivo_cenario_simulado() or ARQUIVO_CENARIO)
    if credencial is not None:
        return FonteAna(*credencial, base_url=base_url_ana(), timeout=timeout_ana())
    return FonteSimulada(relogio(), arquivo=arquivo_cenario_simulado() or ARQUIVO_CENARIO)


def fontes_de_leituras(
    fonte: FonteDadosHidrologicos, estacoes: EstacaoRepositorio
) -> dict[ProvedorLeituras, FonteDadosHidrologicos]:
    """Que fonte busca as leituras de cada provedor (#242).

    A fonte do inventário atende os provedores que ela declara. Com inventário real e
    `CEMADEN_EMAIL`/`CEMADEN_SENHA`, o Cemaden ganha a sua fonte (#245). Provedor sem
    entrada fica como "leituras não integradas".
    """
    fontes: dict[ProvedorLeituras, FonteDadosHidrologicos] = dict.fromkeys(
        fonte.provedores_de_leituras, fonte
    )
    credencial = credenciais_cemaden()
    if (
        credencial is not None
        and fonte.origem_dados is OrigemDados.REAL
        and ProvedorLeituras.CEMADEN not in fontes
    ):
        fontes[ProvedorLeituras.CEMADEN] = FonteCemaden(*credencial, estacoes)
    return fontes


def regras_do_arquivo() -> list[RegraAlerta] | None:
    """Regras de `REGRAS_ARQUIVO`, ou `None` quando a variável não está definida."""
    arquivo = arquivo_regras()
    return None if arquivo is None else regras_de_exemplo(arquivo)


def regras_configuradas(fonte: FonteDadosHidrologicos) -> list[RegraAlerta]:
    """Regras do container: as de `REGRAS_ARQUIVO`, se definido; senão, as da fonte.

    Com a fonte simulada, uma regra para estação que o cenário não tem é erro de
    configuração. Com uma fonte real, a conferência fica para a carga inicial, que
    consulta a fonte (`conferir_estacoes_das_regras`).
    """
    regras = regras_do_arquivo()
    if regras is None:
        return list(fonte.regras_iniciais())
    if fonte.origem_dados is OrigemDados.SIMULADO and isinstance(fonte, FonteSimulada):
        exigir_estacoes_conhecidas(regras, fonte.codigos(), arquivo_regras())
    return regras


def criar_repositorios(
    tipo: str | None = None,
    url: str | None = None,
    regras: Iterable[RegraAlerta] | None = None,
) -> Repositorios:
    """Escolhe repositórios por `REPO=memoria|sql` e `DATABASE_URL` no caso SQL.

    O container fornece `regras` da fonte selecionada; sem valor explícito, respeita
    `REGRAS_ARQUIVO` quando configurado.
    """
    if regras is None:
        regras = regras_do_arquivo() or ()
    if (tipo or tipo_repositorio()) == "sql":
        return repositorios_sql(BancoDeDados(url or url_banco()), regras)
    usuarios = UsuarioRepositorioMemoria()
    locais = LocalSalvoRepositorioMemoria(usuarios)
    return Repositorios(
        EstacaoRepositorioMemoria(),
        MedicaoRepositorioMemoria(),
        AlertaRepositorioMemoria(),
        RegraRepositorioMemoria(regras),
        usuarios,
        locais,
        CredencialRepositorioMemoria(usuarios),
        SessaoRepositorioMemoria(usuarios),
        PreferenciaRepositorioMemoria(usuarios),
        NotificacaoRepositorioMemoria(usuarios, locais),
    )


def repositorios_sql(banco: BancoDeDados, regras: Iterable[RegraAlerta] = ()) -> Repositorios:
    """Repositórios SQL sobre `banco`, aplicando antes as migrações pendentes."""
    banco.migrar()
    return Repositorios(
        EstacaoRepositorioSql(banco),
        MedicaoRepositorioSql(banco),
        AlertaRepositorioSql(banco),
        RegraRepositorioMemoria(regras),
        UsuarioRepositorioSql(banco),
        LocalSalvoRepositorioSql(banco),
        CredencialRepositorioSql(banco),
        SessaoRepositorioSql(banco),
        PreferenciaRepositorioSql(banco),
        NotificacaoRepositorioSql(banco),
    )


FONTES_DOS_DADOS = {
    OrigemDados.REAL: "Agência Nacional de Águas (ANA), com previsão de chuva da Open-Meteo",
    OrigemDados.SIMULADO: "dados simulados de demonstração, que não são medições reais",
}


def criar_canais(origem: OrigemDados, config: ConfigEmail | None) -> list[CanalDeNotificacao]:
    """Email por SMTP quando configurado; senão, os avisos só vão para o log."""
    if config is None:
        return [CanalDeLog()]
    enviador = EnviadorSmtp(
        config.host,
        config.porta,
        config.remetente,
        usuario=config.usuario,
        senha=config.senha,
        seguranca=config.seguranca,
    )
    return [
        CanalEmail(
            enviador,
            TokensDeDescadastroHmac(config.segredo_descadastro),
            url_app=config.url_app,
            url_api=config.url_api,
            fonte_dos_dados=FONTES_DOS_DADOS[origem],
        )
    ]


def montar_container(
    fonte: FonteDadosHidrologicos | None = None,
    relogio: Callable[[], datetime] = agora_utc,
    fonte_previsao: FonteDePrevisao | None = None,
    repositorios: Repositorios | None = None,
    normais: NormaisClimatologicas | None = None,
    hasher: HasherDeSenha | None = None,
    duracao_da_sessao: timedelta | None = None,
    limite_de_locais_por_usuario: int | None = None,
    canais: Iterable[CanalDeNotificacao] | None = None,
    tokens_descadastro: TokensDeDescadastro | None = None,
) -> Container:
    if fonte is None:
        fonte = criar_fonte(relogio)
        if fonte_previsao is None:
            fonte_previsao = FonteOpenMeteo()
    regras: list[RegraAlerta] = []
    if repositorios is None:
        regras = regras_configuradas(fonte)
        repositorios = criar_repositorios(regras=regras)
    if fonte.origem_dados is OrigemDados.REAL:
        repositorios.estacoes.remover_varias(CODIGOS_ESTACOES_SIMULADAS)
    # O inventário segue direto da fonte; as leituras passam pelo provedor da estação.
    leituras = FonteRoteada(
        fonte, fontes_de_leituras(fonte, repositorios.estacoes), repositorios.estacoes
    )
    normais = normais or NormaisInmet()
    # Com dados reais, estação sem regra de chuva ganha a genérica pelo clima local. O
    # cenário de demonstração já traz as regras dele.
    regras_avaliadas: RegraRepositorio = (
        RegrasComPadraoDeChuva(repositorios.regras, repositorios.estacoes, normais, relogio=relogio)
        if fonte.origem_dados is OrigemDados.REAL
        else repositorios.regras
    )
    avisar = AvisarLocaisAfetados(
        repositorios.estacoes,
        repositorios.locais,
        repositorios.usuarios,
        repositorios.preferencias,
        repositorios.notificacoes,
        criar_canais(fonte.origem_dados, configuracao_email()) if canais is None else canais,
        limite=LimiteDeAvisos(intervalo_entre_avisos()),
        relogio=relogio,
    )
    monitorar = MonitorarEstacoes(
        repositorios.medicoes,
        regras_avaliadas,
        repositorios.alertas,
        fonte_previsao=fonte_previsao,
        relogio=relogio,
        observadores=[avisar],
    )
    coletar = ColetarMedicoes(
        leituras,
        repositorios.estacoes,
        repositorios.medicoes,
        monitorar,
        relogio=relogio,
    )
    consulta = ConsultarDados(
        repositorios.estacoes,
        repositorios.medicoes,
        repositorios.alertas,
        regras_avaliadas,
        provedores_integrados=leituras.provedores_de_leituras,
    )
    return Container(
        consulta=consulta,
        sincronizar=SincronizarEstacoes(
            fonte,
            repositorios.estacoes,
            validade_cache=VALIDADE_CACHE,
            relogio=relogio,
        ),
        coletar=coletar,
        chuva_mensal=CompararChuvaComNormal(
            repositorios.estacoes,
            repositorios.medicoes,
            normais,
            coletar,
            relogio=relogio,
        ),
        autenticacao=Autenticacao(
            repositorios.usuarios,
            repositorios.credenciais,
            repositorios.sessoes,
            hasher or HasherArgon2(),
            duracao_sessao=duracao_da_sessao or duracao_sessao(),
            relogio=relogio,
        ),
        locais_salvos=GerenciarLocaisSalvos(
            repositorios.locais,
            consulta,
            limite_por_usuario=limite_de_locais_por_usuario or limite_de_locais(),
            relogio=relogio,
        ),
        preferencias=GerenciarPreferencias(repositorios.preferencias),
        relogio=relogio,
        descadastro=_criar_descadastro(repositorios, tokens_descadastro),
        carregar_na_inicializacao=fonte.carregar_na_inicializacao,
        origem_dados=fonte.origem_dados,
        codigos_com_regra=frozenset(regra.codigo_estacao for regra in regras),
    )


def _criar_descadastro(
    repositorios: Repositorios, tokens: TokensDeDescadastro | None
) -> Descadastrar | None:
    if tokens is None:
        segredo = segredo_descadastro()
        tokens = TokensDeDescadastroHmac(segredo) if segredo else None
    return Descadastrar(repositorios.preferencias, tokens) if tokens else None


def carga_inicial(container: Container) -> None:
    """Sincroniza estações; fontes pequenas também carregam séries de exemplo."""
    if container.carregar_na_inicializacao:
        container.sincronizar.executar()
        executar_ciclo(container)


def conferir_estacoes_das_regras(container: Container) -> None:
    """Traz da fonte as estações que têm regra; avisa as desconhecidas e as sem leituras.

    Com a ANA, as estações das regras (por exemplo, as estações-piloto de
    `REGRAS_ARQUIVO`) passam a ser coletadas mesmo sem ninguém abrir o estado delas no
    mapa. Um código digitado errado vira um aviso no log, uma vez, e não uma regra que
    nunca dispara em silêncio. Roda no ciclo, e não na inicialização, para uma fonte
    lenta não atrasar a subida da API; se ela estiver fora do ar, fica para o próximo.
    """
    for codigo in sorted(container.codigos_com_regra - container.regras_sem_estacao):
        try:
            estacao = container.sincronizar.garantir(codigo)
        except FonteIndisponivel as erro:
            logger.warning("não foi possível conferir as estações das regras: %s", erro)
            return
        if estacao is None:
            container.regras_sem_estacao.add(codigo)
            logger.warning(
                "há regra de alerta para a estação %s, mas a fonte não a conhece", codigo
            )
        elif (
            codigo not in container.regras_sem_leituras
            and not container.coletar.leituras_integradas(estacao)
        ):
            # A regra nunca seria avaliada: avisar, em vez de deixá-la calada.
            container.regras_sem_leituras.add(codigo)
            logger.warning(
                "há regra de alerta para a estação %s, mas as leituras dela vêm do %s, "
                "que ainda não está integrado",
                codigo,
                estacao.provedor_leituras,
            )


def executar_ciclo(container: Container, *, esperar: bool = True) -> int | None:
    """Coleta as estações monitoradas e reavalia os alertas, sem sincronizar inventário.

    Os alertas que mudam geram os avisos dos locais salvos (`AvisarLocaisAfetados`). O
    ciclo também apaga as sessões de login vencidas. Dois ciclos nunca rodam juntos: com
    `esperar=False`, devolve `None` na hora se outro ciclo está em andamento.
    """
    if not container.trava_do_ciclo.acquire(blocking=esperar):
        return None
    try:
        conferir_estacoes_das_regras(container)
        coletadas = container.coletar.executar_todas()
        container.autenticacao.limpar_sessoes_expiradas()
        return coletadas
    finally:
        container.trava_do_ciclo.release()


def criar_agendador(container: Container, intervalo: timedelta) -> AgendadorColeta:
    return AgendadorColeta(lambda: executar_ciclo(container), intervalo)


def _container(request: Request) -> Container:
    return request.app.state.container


def get_consulta(request: Request) -> ConsultarDados:
    return _container(request).consulta


def get_relogio(request: Request) -> Callable[[], datetime]:
    return _container(request).relogio


def get_coletar(request: Request) -> ColetarMedicoes:
    return _container(request).coletar


def get_sincronizar(request: Request) -> SincronizarEstacoes:
    return _container(request).sincronizar


def get_chuva_mensal(request: Request) -> CompararChuvaComNormal:
    return _container(request).chuva_mensal


def get_autenticacao(request: Request) -> Autenticacao:
    return _container(request).autenticacao


def get_locais_salvos(request: Request) -> GerenciarLocaisSalvos:
    return _container(request).locais_salvos


def get_preferencias(request: Request) -> GerenciarPreferencias:
    return _container(request).preferencias


# `auto_error=False`: sem o cabeçalho, quem responde é o handler de `NaoAutenticado`, no
# formato de erro da API, e não o 403 padrão do FastAPI.
_bearer = HTTPBearer(auto_error=False, description="Token devolvido pelo cadastro ou login.")


def token_atual(
    credenciais: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    if credenciais is None or not credenciais.credentials:
        raise NaoAutenticado()
    return credenciais.credentials


def usuario_atual(
    token: Annotated[str, Depends(token_atual)],
    autenticacao: Annotated[Autenticacao, Depends(get_autenticacao)],
) -> Usuario:
    """Dono da sessão do token: 401 sem sessão válida, 403 se a conta está suspensa."""
    return autenticacao.usuario_da_sessao(token)


Consulta = Annotated[ConsultarDados, Depends(get_consulta)]
Relogio = Annotated[Callable[[], datetime], Depends(get_relogio)]
Coletar = Annotated[ColetarMedicoes, Depends(get_coletar)]
Sincronizar = Annotated[SincronizarEstacoes, Depends(get_sincronizar)]
ChuvaDoMes = Annotated[CompararChuvaComNormal, Depends(get_chuva_mensal)]
Autenticar = Annotated[Autenticacao, Depends(get_autenticacao)]
TokenAtual = Annotated[str, Depends(token_atual)]
UsuarioAtual = Annotated[Usuario, Depends(usuario_atual)]
LocaisSalvos = Annotated[GerenciarLocaisSalvos, Depends(get_locais_salvos)]
Preferencias = Annotated[GerenciarPreferencias, Depends(get_preferencias)]
