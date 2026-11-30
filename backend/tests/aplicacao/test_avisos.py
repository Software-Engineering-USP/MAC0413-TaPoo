"""Avisos para os locais salvos afetados por um alerta (#209), com um canal falso."""

import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.api.dependencias import Repositorios, criar_repositorios
from app.aplicacao.avisos import AvisarLocaisAfetados
from app.aplicacao.coleta import ColetarMedicoes
from app.aplicacao.monitoramento import MonitorarEstacoes
from app.aplicacao.portas import CanalDeNotificacao, ObservadorDeAlertas
from app.dominio.alerta import RegraCotaReferencia
from app.dominio.enums import CanalNotificacao, Severidade, TipoEstacao, TipoMudancaAlerta
from app.dominio.estacao import Estacao
from app.dominio.geografia import Coordenada
from app.dominio.local_salvo import Localizacao, LocalSalvo
from app.dominio.medicao import MedicaoNivel
from app.dominio.municipio import Municipio
from app.dominio.notificacao import Aviso, LimiteDeAvisos, MudancaDeAlerta
from app.dominio.preferencia import PreferenciaDeNotificacao
from app.dominio.usuario import Usuario
from tests.aplicacao.fakes import FonteStub

AGORA = datetime(2026, 1, 10, 12, tzinfo=UTC)
EMAIL = CanalNotificacao.EMAIL

ESTACAO = Estacao(
    1,
    "Rio Tietê - SP",
    TipoEstacao.FLUVIOMETRICA,
    Coordenada(-23.55, -46.63),
    Municipio("São Paulo", "SP"),
)
# ~5 km ao norte da estação, e ~110 km dela.
PERTO = Coordenada(-23.505, -46.63)
LONGE = Coordenada(-22.55, -46.63)


class CanalFalso(CanalDeNotificacao):
    def __init__(self, *, falhar: bool = False) -> None:
        self.enviados: list[Aviso] = []
        self.falhar = falhar

    @property
    def canal(self) -> CanalNotificacao:
        return EMAIL

    def enviar(self, aviso: Aviso) -> None:
        if self.falhar:
            raise ConnectionError("provedor de email fora do ar")
        self.enviados.append(aviso)


class Cenario:
    """Estação com regra de cota 300/400/500 cm, coleta, monitoramento e avisos."""

    def __init__(self, *, canal: CanalFalso | None = None, intervalo=timedelta(hours=6)) -> None:
        self.agora = AGORA
        self.repos: Repositorios = criar_repositorios(
            "memoria", regras=[RegraCotaReferencia(1, 300, 400, 500)]
        )
        self.repos.estacoes.salvar_varias([ESTACAO])
        self.canal = canal or CanalFalso()
        self.fonte = FonteStub([ESTACAO], [])
        self.avisar = AvisarLocaisAfetados(
            self.repos.estacoes,
            self.repos.locais,
            self.repos.usuarios,
            self.repos.preferencias,
            self.repos.notificacoes,
            [self.canal],
            limite=LimiteDeAvisos(intervalo),
            relogio=lambda: self.agora,
        )
        self.monitorar = MonitorarEstacoes(
            self.repos.medicoes,
            self.repos.regras,
            self.repos.alertas,
            relogio=lambda: self.agora,
            observadores=[self.avisar],
        )
        self.coletar = ColetarMedicoes(
            self.fonte,
            self.repos.estacoes,
            self.repos.medicoes,
            self.monitorar,
            relogio=lambda: self.agora,
        )

    def usuario(
        self,
        email: str = "ana@exemplo.com",
        *,
        ativa: bool = True,
        minima: Severidade = Severidade.ATENCAO,
    ) -> Usuario:
        usuario = Usuario("Ana", email, criado_em=AGORA - timedelta(days=1))
        self.repos.usuarios.salvar(usuario)
        self.repos.preferencias.salvar(
            PreferenciaDeNotificacao(usuario.id, ativa=ativa, severidade_minima=minima)
        )
        return usuario

    def local(self, usuario: Usuario, onde: Coordenada = PERTO, rotulo: str = "Casa") -> LocalSalvo:
        local = LocalSalvo(
            usuario.id, rotulo, Localizacao(onde), raio_km=10, criado_em=AGORA - timedelta(days=1)
        )
        self.repos.locais.salvar(local)
        return local

    def nivel(self, valor: float, depois: timedelta = timedelta(0)) -> None:
        """Avança o relógio, registra uma leitura de nível e roda a coleta da estação."""
        self.agora = AGORA + depois
        self.fonte.medicoes.append(MedicaoNivel(1, self.agora, valor))
        self.coletar.executar(1)


def test_alerta_novo_avisa_o_dono_do_local_no_raio() -> None:
    c = Cenario()
    ana = c.usuario()
    casa = c.local(ana)

    c.nivel(420)

    [aviso] = c.canal.enviados
    assert aviso.usuario.id == ana.id
    assert aviso.locais == (casa,)
    assert aviso.estacao.codigo == 1
    assert aviso.mudanca.tipo is TipoMudancaAlerta.ABERTO
    assert aviso.mudanca.severidade is Severidade.ALERTA
    [registro] = c.repos.notificacoes.do_usuario(ana.id)
    assert (registro.local_id, registro.severidade, registro.enviada_em) == (
        casa.id,
        Severidade.ALERTA,
        AGORA,
    )


def test_agravamento_avisa_de_novo_mesmo_dentro_do_intervalo() -> None:
    c = Cenario()
    c.local(c.usuario())
    c.nivel(320)
    c.nivel(520, timedelta(minutes=15))

    assert [a.mudanca.tipo for a in c.canal.enviados] == [
        TipoMudancaAlerta.ABERTO,
        TipoMudancaAlerta.AGRAVADO,
    ]
    assert c.canal.enviados[1].mudanca.severidade_anterior is Severidade.ATENCAO


def test_mesma_severidade_nao_reenvia() -> None:
    c = Cenario()
    c.local(c.usuario())
    c.nivel(420)
    # Leituras novas mudam a explicação do alerta, mas não a severidade.
    c.nivel(430, timedelta(minutes=15))
    c.nivel(440, timedelta(hours=7))

    assert len(c.canal.enviados) == 1


def test_severidade_abaixo_da_preferencia_nao_avisa() -> None:
    c = Cenario()
    c.local(c.usuario(minima=Severidade.EMERGENCIA))
    c.nivel(420)
    assert c.canal.enviados == []


def test_preferencia_desligada_ou_ausente_nao_avisa() -> None:
    c = Cenario()
    c.local(c.usuario(ativa=False))
    sem_preferencia = Usuario("Bia", "bia@exemplo.com", criado_em=AGORA)
    c.repos.usuarios.salvar(sem_preferencia)
    c.local(sem_preferencia)

    c.nivel(520)

    assert c.canal.enviados == []


def test_estacao_fora_do_raio_nao_avisa() -> None:
    c = Cenario()
    c.local(c.usuario(), LONGE)
    c.nivel(520)
    assert c.canal.enviados == []


def test_conta_suspensa_nao_recebe_aviso() -> None:
    c = Cenario()
    ana = c.usuario()
    c.local(ana)
    ana.suspender()
    c.repos.usuarios.salvar(ana)

    c.nivel(520)

    assert c.canal.enviados == []


def test_dois_locais_da_mesma_pessoa_saem_num_aviso_so() -> None:
    c = Cenario()
    ana, bia = c.usuario(), c.usuario("bia@exemplo.com")
    casa = c.local(ana, rotulo="Casa")
    trabalho = c.local(ana, Coordenada(-23.56, -46.64), rotulo="Trabalho")
    c.local(bia)

    c.nivel(420)

    por_pessoa = {a.usuario.id: a.locais for a in c.canal.enviados}
    assert {local.id for local in por_pessoa[ana.id]} == {casa.id, trabalho.id}
    assert len(por_pessoa[bia.id]) == 1
    assert len(c.repos.notificacoes.do_usuario(ana.id)) == 2


def test_alerta_novo_respeita_o_intervalo_do_local() -> None:
    c = Cenario()
    c.local(c.usuario())
    c.nivel(420)
    c.nivel(100, timedelta(hours=1))  # encerra
    c.nivel(420, timedelta(hours=2))  # outro alerta, mesma severidade: dentro de 6 h
    assert len(c.canal.enviados) == 1

    c.nivel(100, timedelta(hours=3))
    c.nivel(420, timedelta(hours=8))  # depois de 6 h desde o aviso
    assert len(c.canal.enviados) == 2


def test_encerramento_nao_avisa() -> None:
    c = Cenario()
    c.local(c.usuario())
    c.nivel(420)
    c.nivel(100, timedelta(hours=1))
    assert len(c.canal.enviados) == 1


def test_falha_no_canal_nao_derruba_a_coleta(caplog) -> None:
    c = Cenario(canal=CanalFalso(falhar=True))
    ana = c.usuario()
    c.local(ana)

    with caplog.at_level(logging.ERROR):
        c.nivel(420)

    assert len(c.repos.alertas.ativos()) == 1
    assert "falhou" in caplog.text
    # Sem registro: a falha não conta como aviso entregue.
    assert c.repos.notificacoes.do_usuario(ana.id) == []


def test_falha_para_uma_pessoa_nao_impede_as_outras() -> None:
    class FalhaUmaVez(CanalFalso):
        def enviar(self, aviso: Aviso) -> None:
            if not self.falhar:
                self.falhar = True
                raise ConnectionError("timeout")
            self.enviados.append(aviso)

    c = Cenario(canal=FalhaUmaVez())
    c.local(c.usuario())
    c.local(c.usuario("bia@exemplo.com"))

    c.nivel(420)

    assert len(c.canal.enviados) == 1


def test_observador_que_falha_nao_derruba_a_coleta_nem_os_outros(caplog) -> None:
    class Quebrado(ObservadorDeAlertas):
        def ao_mudar(self, mudanca: MudancaDeAlerta) -> None:
            raise RuntimeError("bug")

    class Anotador(ObservadorDeAlertas):
        def __init__(self) -> None:
            self.mudancas: list[MudancaDeAlerta] = []

        def ao_mudar(self, mudanca: MudancaDeAlerta) -> None:
            self.mudancas.append(mudanca)

    c = Cenario()
    anotador = Anotador()
    c.monitorar = MonitorarEstacoes(
        c.repos.medicoes,
        c.repos.regras,
        c.repos.alertas,
        relogio=lambda: c.agora,
        observadores=[Quebrado(), anotador],
    )
    c.coletar = ColetarMedicoes(
        c.fonte, c.repos.estacoes, c.repos.medicoes, c.monitorar, relogio=lambda: c.agora
    )

    c.nivel(420)
    c.nivel(430, timedelta(minutes=15))  # só a explicação muda: nenhum evento
    c.nivel(100, timedelta(hours=1))

    assert [m.tipo for m in anotador.mudancas] == [
        TipoMudancaAlerta.ABERTO,
        TipoMudancaAlerta.ENCERRADO,
    ]
    assert "Quebrado falhou" in caplog.text


def test_estacao_fora_do_inventario_e_ignorada(caplog) -> None:
    c = Cenario()
    mudanca = MudancaDeAlerta(TipoMudancaAlerta.ABERTO, uuid4(), 999, Severidade.ALERTA, "x", AGORA)
    assert c.avisar.avisar(mudanca) == 0
    assert "999" in caplog.text


def test_sem_canais_nao_consulta_nada() -> None:
    c = Cenario()
    sem_canais = AvisarLocaisAfetados(
        c.repos.estacoes,
        c.repos.locais,
        c.repos.usuarios,
        c.repos.preferencias,
        c.repos.notificacoes,
        [],
    )
    mudanca = MudancaDeAlerta(TipoMudancaAlerta.ABERTO, uuid4(), 1, Severidade.ALERTA, "x", AGORA)
    assert sem_canais.avisar(mudanca) == 0


def test_intervalo_zero_ainda_nao_repete_o_mesmo_alerta() -> None:
    c = Cenario(intervalo=timedelta(0))
    c.local(c.usuario())
    c.nivel(420)
    c.nivel(430, timedelta(minutes=15))
    assert len(c.canal.enviados) == 1
