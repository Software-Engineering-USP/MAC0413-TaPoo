"""Locais salvos da pessoa autenticada (issue #203).

Toda operação recebe o usuário dono da sessão. Um local de outra conta é tratado como
inexistente (404), para a API não revelar ids de outras pessoas.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import cast
from uuid import UUID

from app.aplicacao.consulta import ConsultarDados
from app.aplicacao.erros import LimiteDeLocaisAtingido, LocalSalvoNaoEncontrado
from app.aplicacao.portas import LocalSalvoRepositorio
from app.dominio.erros import DadoInvalido
from app.dominio.geografia import Coordenada
from app.dominio.local_salvo import RAIO_PADRAO_KM, Localizacao, LocalSalvo
from app.dominio.situacao import SituacaoLocal
from app.dominio.tempo import agora_utc
from app.dominio.usuario import Usuario

LIMITE_PADRAO_DE_LOCAIS = 20

# Distingue "não mexer no nome do lugar" de "apagar o nome" (None) numa atualização.
MANTER = object()


class GerenciarLocaisSalvos:
    def __init__(
        self,
        locais: LocalSalvoRepositorio,
        consulta: ConsultarDados,
        *,
        limite_por_usuario: int = LIMITE_PADRAO_DE_LOCAIS,
        relogio: Callable[[], datetime] = agora_utc,
    ) -> None:
        if limite_por_usuario <= 0:
            raise ValueError("o limite de locais por usuário precisa ser positivo")
        self._locais = locais
        self._consulta = consulta
        self._limite = limite_por_usuario
        self._relogio = relogio

    @property
    def limite_por_usuario(self) -> int:
        return self._limite

    def listar(self, usuario: Usuario) -> list[LocalSalvo]:
        return self._locais.do_usuario(usuario.id)

    def obter(self, usuario: Usuario, local_id: UUID) -> LocalSalvo:
        local = self._locais.por_id(local_id)
        if local is None or local.usuario_id != usuario.id:
            raise LocalSalvoNaoEncontrado(local_id)
        return local

    def criar(
        self,
        usuario: Usuario,
        rotulo: str,
        latitude: float,
        longitude: float,
        raio_km: float = RAIO_PADRAO_KM,
        nome_local: str | None = None,
    ) -> LocalSalvo:
        existentes = self._locais.do_usuario(usuario.id)
        local = LocalSalvo(
            usuario.id,
            rotulo,
            Localizacao(Coordenada(latitude, longitude), nome_local),
            raio_km=raio_km,
            criado_em=self._instante_de_criacao(existentes),
        )
        if len(existentes) >= self._limite:
            raise LimiteDeLocaisAtingido(self._limite)
        self._locais.salvar(local)
        return local

    def atualizar(
        self,
        usuario: Usuario,
        local_id: UUID,
        *,
        rotulo: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        raio_km: float | None = None,
        nome_local: object = MANTER,
    ) -> LocalSalvo:
        """Muda só o que foi informado. Latitude e longitude vêm juntas."""
        local = self.obter(usuario, local_id)
        if (latitude is None) != (longitude is None):
            raise DadoInvalido("latitude e longitude precisam ser informadas juntas")
        if rotulo is not None:
            local.renomear(rotulo)
        if raio_km is not None:
            local.alterar_raio(raio_km)
        if latitude is not None or nome_local is not MANTER:
            coordenada = (
                Coordenada(latitude, longitude)
                if latitude is not None and longitude is not None
                else local.localizacao.coordenada
            )
            nome = (
                local.localizacao.nome_local
                if nome_local is MANTER
                else cast(str | None, nome_local)
            )
            local.mover(Localizacao(coordenada, nome))
        self._locais.salvar(local)
        return local

    def remover(self, usuario: Usuario, local_id: UUID) -> None:
        self.obter(usuario, local_id)
        self._locais.remover(local_id)

    def _instante_de_criacao(self, existentes: list[LocalSalvo]) -> datetime:
        """Agora, mas sempre depois do último local da conta.

        A lista sai ordenada por `criado_em`; dois locais no mesmo instante (relógio
        parado, ou de baixa resolução) ficariam na ordem dos ids, que é aleatória.
        """
        agora = self._relogio()
        if existentes:
            agora = max(agora, existentes[-1].criado_em + timedelta(microseconds=1))
        return agora

    def situacao(self, local: LocalSalvo) -> SituacaoLocal:
        return self.situacoes([local])[0]

    def situacoes(self, locais: list[LocalSalvo]) -> list[SituacaoLocal]:
        """Situação de cada local, com as estações dentro do raio dele."""
        return [
            SituacaoLocal(
                local,
                tuple(
                    situacao
                    for situacao, _ in self._consulta.estacoes_proximas(
                        local.localizacao.coordenada, local.raio_km
                    )
                ),
            )
            for local in locais
        ]
