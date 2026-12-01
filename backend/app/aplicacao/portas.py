"""Portas da aplicação (docs/diagramas-de-classe-ana.md, seção 6).

Os serviços dependem apenas destas interfaces. Implementações concretas ficam em
`app/infra` (repositórios em memória e fontes fake ou ANA); repositórios SQL podem ser
adicionados sem alterar os serviços.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from datetime import datetime, timedelta
from uuid import UUID

from app.aplicacao.filtros import FiltroEstacoes
from app.dominio.alerta import Alerta, RegraAlerta
from app.dominio.enums import CanalNotificacao, Grandeza, OrigemDados, ProvedorLeituras
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.local_salvo import LocalSalvo
from app.dominio.medicao import Medicao, PrevisaoChuva, SerieTemporal
from app.dominio.normal_climatologica import NormalClimatologica
from app.dominio.notificacao import Aviso, MudancaDeAlerta, Notificacao
from app.dominio.periodo import Periodo
from app.dominio.preferencia import PreferenciaDeNotificacao
from app.dominio.sessao import Sessao
from app.dominio.usuario import Usuario


class FonteDadosHidrologicos(ABC):
    carregar_na_inicializacao = True

    @property
    def origem_dados(self) -> OrigemDados:
        """Identifica se a implementação entrega dados reais ou simulados."""
        return OrigemDados.REAL

    def regras_iniciais(self) -> list[RegraAlerta]:
        """Regras de alerta que acompanham a fonte; fontes reais não trazem nenhuma."""
        return []

    @property
    def provedores_de_leituras(self) -> frozenset[ProvedorLeituras]:
        """Provedores cujas leituras esta fonte sabe buscar (#242).

        O padrão, todos, serve às fontes que inventam ou guardam as próprias leituras
        (fake, simulada). Uma fonte real declara só o provedor que ela consulta.
        """
        return frozenset(ProvedorLeituras)

    def janela_maxima_da_coleta(self, codigo: int) -> timedelta | None:
        """Até quanto tempo para trás a coleta periódica deve pedir as leituras da estação.

        `None` (o padrão) deixa a coleta decidir: a janela inicial na primeira vez e,
        depois, desde a última leitura. Uma fonte com limite de requisições pode pedir
        uma janela menor, que caiba na consulta mais barata dela (#245).
        """
        return None

    @abstractmethod
    def listar_estacoes(self, filtro: FiltroEstacoes) -> list[Estacao]: ...

    @abstractmethod
    def buscar_estacao(self, codigo: int) -> Estacao | None: ...

    @abstractmethod
    def buscar_medicoes(
        self, codigo: int, periodo: Periodo, alteradas_desde: datetime | None = None
    ) -> list[Medicao]: ...


class EstacaoRepositorio(ABC):
    @abstractmethod
    def salvar_varias(self, estacoes: Iterable[Estacao]) -> int: ...

    @abstractmethod
    def por_codigo(self, codigo: int) -> Estacao | None: ...

    @abstractmethod
    def buscar(self, filtro: FiltroEstacoes) -> list[Estacao]: ...

    @abstractmethod
    def monitoradas(self) -> list[Estacao]:
        """Estações operando e telemétricas, cujas medições são coletadas."""

    @abstractmethod
    def remover_varias(self, codigos: Iterable[int]) -> int:
        """Remove as estações informadas.

        A porta não promete remover dados dependentes; repositórios SQL aplicam a
        cascata definida pelas chaves estrangeiras.
        """


class FonteDePrevisao(ABC):
    """Fonte de previsão de chuva por coordenada (a porta externa, Open-Meteo)."""

    @abstractmethod
    def buscar_previsao(self, coordenada: Coordenada) -> list[PrevisaoChuva]:
        """Previsão de chuva por hora, em ordem cronológica."""


class MedicaoRepositorio(ABC):
    @abstractmethod
    def salvar_varias(self, medicoes: Iterable[Medicao]) -> int:
        """Insere ou atualiza pela chave natural (`Medicao.chave()`)."""

    @abstractmethod
    def serie(self, codigo: int, grandeza: Grandeza, periodo: Periodo) -> SerieTemporal: ...

    @abstractmethod
    def ultima_atualizacao(self, codigo: int) -> datetime | None: ...


class AlertaRepositorio(ABC):
    @abstractmethod
    def salvar(self, alerta: Alerta) -> None: ...

    @abstractmethod
    def ativo_da_estacao(self, codigo: int) -> Alerta | None: ...

    @abstractmethod
    def ativos(self) -> list[Alerta]: ...

    @abstractmethod
    def historico_da_estacao(self, codigo: int, limite: int | None = None) -> list[Alerta]:
        """Alertas ativos e encerrados da estação, do mais recente para o mais antigo."""


class RegraRepositorio(ABC):
    @abstractmethod
    def da_estacao(self, codigo: int) -> list[RegraAlerta]: ...


class NormaisClimatologicas(ABC):
    """Base de referência de chuva esperada por mês (ex.: normais do INMET)."""

    @abstractmethod
    def todas(self) -> list[NormalClimatologica]: ...


class UsuarioRepositorio(ABC):
    """Contas de usuário (docs/class-diagrams.md, diagrama 2)."""

    @abstractmethod
    def salvar(self, usuario: Usuario) -> None:
        """Insere ou atualiza pelo `id`.

        Lança `EmailJaCadastrado` se outro usuário já usa o mesmo email.
        """

    @abstractmethod
    def por_id(self, usuario_id: UUID) -> Usuario | None: ...

    @abstractmethod
    def por_email(self, email: str) -> Usuario | None:
        """Busca pelo email normalizado (sem diferenciar maiúsculas)."""

    @abstractmethod
    def remover(self, usuario_id: UUID) -> bool:
        """Remove o usuário e os locais salvos dele. Diz se havia algo para remover."""


class LocalSalvoRepositorio(ABC):
    """Locais salvos, sempre junto com a `Localizacao` para onde apontam."""

    @abstractmethod
    def salvar(self, local: LocalSalvo) -> None:
        """Insere ou atualiza pelo `id`. Lança `UsuarioNaoEncontrado` se o dono não existe."""

    @abstractmethod
    def por_id(self, local_id: UUID) -> LocalSalvo | None: ...

    @abstractmethod
    def do_usuario(self, usuario_id: UUID) -> list[LocalSalvo]:
        """Locais do usuário, do mais antigo para o mais recente."""

    @abstractmethod
    def remover(self, local_id: UUID) -> bool:
        """Remove o local e a localização dele. Diz se havia algo para remover."""

    @abstractmethod
    def que_contem(self, coordenada: Coordenada) -> list[LocalSalvo]:
        """Locais de todos os usuários cujo raio contém o ponto (borda inclusa)."""


class HasherDeSenha(ABC):
    """Transforma a senha num hash lento e salgado, e confere uma senha contra ele."""

    @abstractmethod
    def gerar(self, senha: str) -> str: ...

    @abstractmethod
    def verificar(self, senha_hash: str, senha: str) -> bool:
        """`False` para senha errada ou hash ilegível; nunca lança por causa da senha."""

    @abstractmethod
    def precisa_atualizar(self, senha_hash: str) -> bool:
        """Se o hash foi gerado com parâmetros mais fracos que os atuais."""


class CredencialRepositorio(ABC):
    """Hash da senha de cada usuário, separado de `Usuario` (docs/decisoes.md, decisão 5)."""

    @abstractmethod
    def cadastrar(self, usuario: Usuario, senha_hash: str) -> None:
        """Grava um usuário novo e o hash da senha dele juntos: os dois ou nenhum.

        Lança `EmailJaCadastrado` se outro usuário já usa o mesmo email.
        """

    @abstractmethod
    def salvar(self, usuario_id: UUID, senha_hash: str) -> None:
        """Grava ou troca o hash. Lança `UsuarioNaoEncontrado` se o usuário não existe."""

    @abstractmethod
    def hash_da_senha(self, usuario_id: UUID) -> str | None: ...


class SessaoRepositorio(ABC):
    @abstractmethod
    def salvar(self, sessao: Sessao) -> None:
        """Lança `UsuarioNaoEncontrado` se o dono não existe."""

    @abstractmethod
    def por_token_hash(self, token_hash: str) -> Sessao | None: ...

    @abstractmethod
    def remover(self, sessao_id: UUID) -> bool: ...

    @abstractmethod
    def remover_do_usuario(self, usuario_id: UUID) -> int:
        """Encerra todas as sessões do usuário; devolve quantas eram."""

    @abstractmethod
    def remover_expiradas(self, agora: datetime) -> int: ...


class PreferenciaRepositorio(ABC):
    """Preferências de notificação: no máximo uma por usuário e canal."""

    @abstractmethod
    def salvar(self, preferencia: PreferenciaDeNotificacao) -> None:
        """Insere ou atualiza pelo par (usuário, canal).

        Lança `UsuarioNaoEncontrado` se o usuário não existe.
        """

    @abstractmethod
    def do_usuario(self, usuario_id: UUID) -> list[PreferenciaDeNotificacao]:
        """Preferências gravadas do usuário, na ordem dos canais."""

    @abstractmethod
    def do_canal(
        self, usuario_id: UUID, canal: CanalNotificacao
    ) -> PreferenciaDeNotificacao | None: ...


class NotificacaoRepositorio(ABC):
    """Avisos já entregues, para não repetir o mesmo aviso e limitar a frequência."""

    @abstractmethod
    def salvar(self, notificacao: Notificacao) -> None:
        """O usuário, o local e o alerta da notificação precisam existir."""

    @abstractmethod
    def ultima_do_local(self, local_id: UUID, canal: CanalNotificacao) -> Notificacao | None:
        """A notificação mais recente sobre o local por este canal."""

    @abstractmethod
    def do_usuario(self, usuario_id: UUID) -> list[Notificacao]:
        """Notificações do usuário, da mais recente para a mais antiga."""


class ObservadorDeAlertas(ABC):
    """Quem reage às mudanças de alerta publicadas por `MonitorarEstacoes` (Observer)."""

    @abstractmethod
    def ao_mudar(self, mudanca: MudancaDeAlerta) -> None: ...


class TokensDeDescadastro(ABC):
    """Links de descadastro: dizem de quem é o aviso e o canal, sem exigir login (#210)."""

    @abstractmethod
    def gerar(self, usuario_id: UUID, canal: CanalNotificacao) -> str: ...

    @abstractmethod
    def ler(self, token: str) -> tuple[UUID, CanalNotificacao]:
        """Devolve o dono e o canal do token, ou lança `TokenInvalido`."""


class CanalDeNotificacao(ABC):
    """Entrega avisos por um meio (email no #210). Cada canal atende um `CanalNotificacao`."""

    @property
    @abstractmethod
    def canal(self) -> CanalNotificacao: ...

    @abstractmethod
    def enviar(self, aviso: Aviso) -> None:
        """Entrega o aviso ou lança uma exceção; quem chama registra a falha e segue."""
