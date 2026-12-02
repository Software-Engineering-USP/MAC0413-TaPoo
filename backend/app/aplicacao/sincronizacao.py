import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from threading import Lock

from app.aplicacao.filtros import FiltroEstacoes
from app.aplicacao.portas import EstacaoRepositorio, FonteDadosHidrologicos
from app.dominio.erros import FonteIndisponivel
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada, ufs_na_regiao
from app.dominio.tempo import agora_utc

logger = logging.getLogger(__name__)

# Depois de uma falha, quanto tempo usar só o inventário local antes de tentar a fonte.
ESPERA_APOS_FALHA = timedelta(seconds=60)
# Tempo durante o qual um escopo já sincronizado não precisa regravar o banco.
VALIDADE_CACHE = timedelta(hours=6)


class SincronizarEstacoes:
    """Copia o inventário de estações da fonte para o repositório local.

    Se a fonte cair e já houver estações locais para o filtro, segue com elas em vez de
    falhar; depois de uma falha, passa `espera_apos_falha` sem consultar a fonte, para
    que pedidos seguidos não esperem o timeout cada um. Com `validade_cache`, evita
    regravar o mesmo escopo no banco a cada requisição.
    """

    def __init__(
        self,
        fonte: FonteDadosHidrologicos,
        estacoes: EstacaoRepositorio,
        *,
        espera_apos_falha: timedelta = ESPERA_APOS_FALHA,
        validade_cache: timedelta | None = None,
        relogio: Callable[[], datetime] = agora_utc,
    ) -> None:
        self._fonte = fonte
        self._estacoes = estacoes
        self._espera_apos_falha = espera_apos_falha
        self._validade_cache = validade_cache
        self._relogio = relogio
        self._ultima_falha: datetime | None = None
        self._sincronizado_em: dict[str | None, datetime] = {}
        self._trava = Lock()

    def executar(self, filtro: FiltroEstacoes | None = None) -> int:
        filtro = filtro or FiltroEstacoes()
        escopo = filtro.uf.upper() if filtro.uf else None
        with self._trava:
            if self._em_cache(escopo):
                return 0
            if self._em_espera() and self._tem_locais(filtro):
                return 0
            try:
                estacoes = self._fonte.listar_estacoes(filtro)
            except FonteIndisponivel as erro:
                self._ultima_falha = self._relogio()
                if not self._tem_locais(filtro):
                    raise
                logger.warning("inventário da fonte indisponível; usando o local: %s", erro)
                return 0
            self._ultima_falha = None
            salvas = self._estacoes.salvar_varias(estacoes)
            self._sincronizado_em[escopo] = self._relogio()
            return salvas

    def executar_na_regiao(self, centro: Coordenada, raio_km: float) -> int:
        """Sincroniza apenas as UFs cuja área alcança `raio_km` em volta de `centro`."""
        total = 0
        for uf in ufs_na_regiao(centro, raio_km):
            total += self.executar(FiltroEstacoes(uf=uf))
        return total

    def garantir(self, codigo: int) -> Estacao | None:
        estacao = self._estacoes.por_codigo(codigo)
        if estacao is not None:
            return estacao
        estacao = self._fonte.buscar_estacao(codigo)
        if estacao is not None:
            self._estacoes.salvar_varias([estacao])
        return estacao

    def _em_cache(self, escopo: str | None) -> bool:
        if self._validade_cache is None:
            return False
        agora = self._relogio()
        for chave in (None, escopo):
            quando = self._sincronizado_em.get(chave)
            if quando is not None and agora - quando < self._validade_cache:
                return True
        return False

    def _em_espera(self) -> bool:
        return (
            self._ultima_falha is not None
            and self._relogio() - self._ultima_falha < self._espera_apos_falha
        )

    def _tem_locais(self, filtro: FiltroEstacoes) -> bool:
        return bool(self._estacoes.buscar(filtro))
