"""Composição da aplicação: liga as portas às implementações concretas."""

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
    UsuarioRepositorio,
)
from app.aplicacao.preferencias import GerenciarPreferencias
from app.aplicacao.sincronizacao import SincronizarEstacoes
from app.configuracao import (
    arquivo_cenario_simulado,
    arquivo_regras,
    base_url_ana,
    credenciais_ana,
    duracao_sessao,
    intervalo_entre_avisos,
    limite_de_locais,
    timeout_ana,
    tipo_repositorio,
    url_banco,
)
from app.dominio.alerta import RegraAlerta
from app.dominio.enums import OrigemDados
from app.dominio.notificacao import LimiteDeAvisos
from app.dominio.tempo import agora_utc
from app.dominio.usuario import Usuario
from app.infra.agendador import AgendadorColeta
from app.infra.fontes.ana import FonteAna
from app.infra.fontes.fake import CODIGOS_ESTACOES_SIMULADAS
from app.infra.fontes.openmeteo import FonteOpenMeteo
from app.infra.fontes.simulada import ARQUIVO_CENARIO, FonteSimulada, regras_de_exemplo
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
        arquivo = arquivo_regras()
        regras = regras_de_exemplo(arquivo) if arquivo is not None else ()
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
) -> Container:
    if fonte is None:
        fonte = criar_fonte(relogio)
        if fonte_previsao is None:
            fonte_previsao = FonteOpenMeteo()
    if repositorios is None:
        arquivo = arquivo_regras()
        regras = regras_de_exemplo(arquivo) if arquivo is not None else fonte.regras_iniciais()
        repositorios = criar_repositorios(regras=regras)
    if fonte.origem_dados is OrigemDados.REAL:
        repositorios.estacoes.remover_varias(CODIGOS_ESTACOES_SIMULADAS)
    avisar = AvisarLocaisAfetados(
        repositorios.estacoes,
        repositorios.locais,
        repositorios.usuarios,
        repositorios.preferencias,
        repositorios.notificacoes,
        # O email de verdade chega com o #210; até lá, os avisos vão para o log.
        [CanalDeLog()] if canais is None else canais,
        limite=LimiteDeAvisos(intervalo_entre_avisos()),
        relogio=relogio,
    )
    monitorar = MonitorarEstacoes(
        repositorios.medicoes,
        repositorios.regras,
        repositorios.alertas,
        fonte_previsao=fonte_previsao,
        relogio=relogio,
        observadores=[avisar],
    )
    coletar = ColetarMedicoes(
        fonte,
        repositorios.estacoes,
        repositorios.medicoes,
        monitorar,
        relogio=relogio,
    )
    consulta = ConsultarDados(
        repositorios.estacoes,
        repositorios.medicoes,
        repositorios.alertas,
        repositorios.regras,
    )
    return Container(
        consulta=consulta,
        sincronizar=SincronizarEstacoes(fonte, repositorios.estacoes, relogio=relogio),
        coletar=coletar,
        chuva_mensal=CompararChuvaComNormal(
            repositorios.estacoes,
            repositorios.medicoes,
            normais or NormaisInmet(),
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
        carregar_na_inicializacao=fonte.carregar_na_inicializacao,
        origem_dados=fonte.origem_dados,
    )


def carga_inicial(container: Container) -> None:
    """Sincroniza estações; fontes pequenas também carregam séries de exemplo."""
    if container.carregar_na_inicializacao:
        container.sincronizar.executar()
        executar_ciclo(container)


def executar_ciclo(container: Container, *, esperar: bool = True) -> int | None:
    """Coleta as estações monitoradas e reavalia os alertas, sem sincronizar inventário.

    Os alertas que mudam geram os avisos dos locais salvos (`AvisarLocaisAfetados`). O
    ciclo também apaga as sessões de login vencidas. Dois ciclos nunca rodam juntos: com
    `esperar=False`, devolve `None` na hora se outro ciclo está em andamento.
    """
    if not container.trava_do_ciclo.acquire(blocking=esperar):
        return None
    try:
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
