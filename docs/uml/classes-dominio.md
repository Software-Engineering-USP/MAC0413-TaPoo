# Diagrama de classes - domínio (`backend/app/dominio`)

O domínio não importa nada das outras camadas. Ele concentra as entidades, os objetos
de valor imutáveis (`@dataclass(frozen=True)`), os enums e as regras de alerta.

## Estações, geografia e situação

```mermaid
classDiagram
    direction LR
    class Estacao {
      <<Entity>>
      +int codigo
      +str nome
      +TipoEstacao tipo
      +Coordenada coordenada
      +Municipio municipio
      +str? rio
      +bool operando
      +bool telemetrica
      +datetime atualizado_em
      +ProvedorLeituras? provedor_leituras
      +str? codigo_adicional
      +uf() str
      +mede(grandeza) bool
    }
    class Coordenada {
      <<ValueObject>>
      +float latitude
      +float longitude
      +distancia_km(outra) float
    }
    class Municipio {
      <<ValueObject>>
      +str nome
      +str uf
      +chave() tuple
      +corresponde(nome, uf) bool
    }
    class SituacaoEstacao {
      <<ValueObject>>
      +Estacao estacao
      +Alerta? alerta
      +bool leituras_integradas
      +severidade() Severidade
    }
    class SituacaoMunicipio {
      <<ValueObject>>
      +Municipio municipio
      +tuple~SituacaoEstacao~ estacoes
      +severidade() Severidade
      +alertas() list~Alerta~
    }
    class TipoEstacao {
      <<Enumeration>>
      FLUVIOMETRICA
      PLUVIOMETRICA
    }
    class ProvedorLeituras {
      <<Enumeration>>
      ANA
      CEMADEN
    }
    Estacao *-- Coordenada
    Estacao *-- Municipio
    Estacao --> TipoEstacao
    Estacao --> "0..1" ProvedorLeituras
    SituacaoEstacao o-- Estacao
    SituacaoEstacao o-- "0..1" Alerta
    SituacaoMunicipio *-- Municipio
    SituacaoMunicipio o-- "1..*" SituacaoEstacao
```

`Estacao` usa o enum `TipoEstacao` em vez de subclasses - a justificativa está em
[`../decisoes.md`](../decisoes.md) e em [`../relatorio-poo.md`](../relatorio-poo.md).
`Municipio` compara pelo nome normalizado (sem acento e maiúsculas) e pela UF.
`provedor_leituras` diz quem publica as leituras da estação (decisão 10): a
sincronização marca `CEMADEN` quando a operadora no inventário da ANA é o Cemaden e
`ANA` nas demais; estação não telemétrica fica sem provedor. `codigo_adicional` guarda o
`Codigo_Adicional` da ANA, usado para achar o código da estação no Cemaden.

## Medições, séries e períodos

```mermaid
classDiagram
    direction TB
    class Medicao {
      <<Abstract>>
      +int codigo_estacao
      +datetime data_hora_utc
      +float valor
      +OrigemDado origem
      +NivelConsistencia consistencia
      +str? status_fonte
      +datetime? atualizado_na_fonte_em
      +grandeza() Grandeza*
      +unidade() str
      +chave() tuple
    }
    class MedicaoChuva {
      +grandeza() Grandeza
    }
    class MedicaoNivel {
      +grandeza() Grandeza
    }
    class MedicaoVazao {
      +grandeza() Grandeza
    }
    Medicao <|-- MedicaoChuva
    Medicao <|-- MedicaoNivel
    Medicao <|-- MedicaoVazao

    class SerieTemporal {
      +int codigo_estacao
      +Grandeza grandeza
      +list~Medicao~ medicoes
      +adicionar(medicao)
      +vazia() bool
      +unidade() str
      +no_periodo(periodo) SerieTemporal
      +ultimo() Medicao?
      +maximo() Medicao?
      +acumulado(janela) float
      +variacao(janela) float
    }
    SerieTemporal o-- "*" Medicao

    class Periodo {
      <<ValueObject>>
      +datetime inicio
      +datetime fim
      +ultimos(duracao, ate) Periodo$
      +duracao() timedelta
      +contem(instante) bool
      +dividir(max_dias) list~Periodo~
    }
    SerieTemporal ..> Periodo : no_periodo

    class PrevisaoChuva {
      <<ValueObject>>
      +datetime data_hora_utc
      +float chuva_mm
    }

    class Grandeza {
      <<Enumeration>>
      CHUVA
      NIVEL
      VAZAO
      +unidade() str
      +rotulo() str
    }
    class OrigemDado {
      <<Enumeration>>
      TELEMETRICA
      CONVENCIONAL
      SATELITE
    }
    class NivelConsistencia {
      <<Enumeration>>
      BRUTO
      CONSISTIDO
    }
    Medicao --> Grandeza
    Medicao --> OrigemDado
    Medicao --> NivelConsistencia
```

Todas as datas são exigidas em UTC (`dominio/tempo.py::exigir_utc`). `classe_de_medicao(grandeza)`
devolve a subclasse certa de `Medicao` para uma grandeza (usada pelos adaptadores).

## Regras de alerta e alertas (Strategy)

```mermaid
classDiagram
    direction TB
    class RegraAlerta {
      <<Abstract>>
      +int? id
      +int codigo_estacao
      +bool ativa
      +timedelta validade_leitura
      +timedelta tolerancia_relogio
      +grandeza() Grandeza*
      +usa_serie() bool
      +avaliar(entrada) Severidade*
      +descrever(severidade, entrada) str*
      +limites() LimitesClassificacao*
      +possui_dados(entrada) bool
      +medicao_gatilho(entrada) Medicao?
    }
    class RegraCotaReferencia {
      +float cota_atencao_cm
      +float cota_alerta_cm
      +float? cota_inundacao_cm
    }
    class RegraChuvaAcumulada {
      +timedelta janela
      +float limite_moderado_mm
      +float limite_alto_mm
      +float limite_extremo_mm
    }
    class RegraChuvaPrevisao {
      +Coordenada coordenada
      +timedelta janela
      +float limite_moderado_mm
      +float limite_alto_mm
      +float limite_extremo_mm
    }
    class RegraChuvaPeloClima {
      +str referencia
      +int mes
      +limites() LimitesClassificacao
    }
    RegraAlerta <|-- RegraCotaReferencia
    RegraAlerta <|-- RegraChuvaAcumulada
    RegraAlerta <|-- RegraChuvaPrevisao
    RegraChuvaAcumulada <|-- RegraChuvaPeloClima

    class ContextoAvaliacao {
      <<ValueObject>>
      +Mapping series
      +datetime agora
      +tuple~PrevisaoChuva~? previsoes_chuva
    }
    class LimitesClassificacao {
      <<ValueObject>>
      +Grandeza grandeza
      +TipoRegraAlerta tipo
      +str descricao
      +str unidade
      +float atencao
      +float alerta
      +float? emergencia
      +float? janela_horas
    }
    RegraAlerta ..> ContextoAvaliacao : avalia
    RegraAlerta ..> LimitesClassificacao : cria

    class AvaliadorAlertas {
      +avaliar(series, ativo, agora, previsoes_chuva) Alerta?
      +avaliar_regras(series, previsoes_chuva, agora) AvaliacaoDeSituacao
    }
    AvaliadorAlertas o-- "*" RegraAlerta

    class AvaliacaoDeSituacao {
      <<ValueObject>>
      +tuple~FatorAvaliacao~ fatores
      +int regras_sem_dados
      +severidade() Severidade
      +mensagem() str
      +fator_mais_grave() FatorAvaliacao?
    }
    class FatorAvaliacao {
      <<ValueObject>>
      +str descricao
      +Severidade severidade
      +int codigo_estacao
      +Medicao? medicao_gatilho
    }
    AvaliacaoDeSituacao *-- "*" FatorAvaliacao
    AvaliadorAlertas ..> AvaliacaoDeSituacao : cria

    class Alerta {
      <<Entity>>
      +UUID id
      +int codigo_estacao
      +Severidade severidade
      +str mensagem
      +datetime emitido_em
      +Medicao? medicao_gatilho
      +StatusAlerta status
      +datetime? encerrado_em
      +tuple~FatorAvaliacao~ fatores
      +ativo() bool
      +escalar(nova, mensagem, gatilho, fatores)
      +atualizar_motivos(mensagem, gatilho, fatores) bool
      +encerrar(quando)
    }
    AvaliadorAlertas ..> Alerta : emite / escala / encerra
    Alerta *-- "*" FatorAvaliacao

    class Severidade {
      <<Enumeration>>
      NORMAL
      ATENCAO
      ALERTA
      EMERGENCIA
      +nivel() int
      +rotulo() str
    }
    class StatusAlerta {
      <<Enumeration>>
      ATIVO
      ENCERRADO
    }
    class TipoRegraAlerta {
      <<Enumeration>>
      COTA
      CHUVA_ACUMULADA
      CHUVA_PREVISTA
    }
    Alerta --> Severidade
    Alerta --> StatusAlerta
    LimitesClassificacao --> TipoRegraAlerta
```

Cada regra é uma estratégia intercambiável: o `AvaliadorAlertas` não sabe qual regra
está avaliando, só combina os resultados e fica com o mais grave (`Severidade` é
ordenável por `nivel`). `RegraChuvaPrevisao` é a única que não usa a série observada
(`usa_serie() == False`): ela soma a chuva prevista na janela a partir de `agora`.

`RegraChuvaPeloClima` (`dominio/regra_chuva_clima.py`, decisão 13) é uma
`RegraChuvaAcumulada` de 24 h cujos limites saem de `limites_chuva_pelo_clima()`: 20 %,
35 % e 50 % do maior valor entre a normal do mês e a média mensal do ano
(`NormalClimatologica.chuva_anual_mm() / 12`), com pisos de 30, 50 e 80 mm
(`PERCENTUAIS_CHUVA_PELO_CLIMA`, `PISOS_CHUVA_PELO_CLIMA_MM`). Ela só sobrescreve
`limites()`, para a descrição dizer que os limites são genéricos e de qual normal do INMET
vieram. Quem a cria é `RegrasComPadraoDeChuva`, na camada de aplicação.

As regras de série observada só usam leituras recentes: sem leitura nas últimas 6 h
(`validade_leitura`, constante `VALIDADE_LEITURA`), a regra fica sem dados em vez de
tratar uma leitura antiga como o estado atual (#188). `AvaliacaoDeSituacao.regras_sem_dados`
conta essas regras, e o `AvaliadorAlertas` só encerra um alerta ativo quando todas as
regras observadas têm dados recentes e estão normais; a falta de previsão não impede o
encerramento (#189). `RegraCotaReferencia` aceita `cota_inundacao_cm` vazia, para
estações cuja referência oficial não publica cota de inundação: nesse caso a regra
chega no máximo a `ALERTA`, e `LimitesClassificacao.emergencia` fica `None`.

## Contas, locais salvos e avisos

```mermaid
classDiagram
    direction TB
    class Usuario {
      <<Entity>>
      +UUID id
      +str nome
      +str email
      +datetime criado_em
      +StatusUsuario status
      +ativo() bool
      +suspender()
      +reativar()
    }
    class Sessao {
      <<Entity>>
      +UUID id
      +UUID usuario_id
      +str token_hash
      +datetime criada_em
      +datetime expira_em
      +expirada(agora) bool
    }
    class LocalSalvo {
      <<Entity>>
      +UUID id
      +UUID usuario_id
      +str rotulo
      +Localizacao localizacao
      +float raio_km
      +datetime criado_em
      +renomear(rotulo)
      +alterar_raio(raio_km)
      +mover(localizacao)
      +contem(coordenada) bool
    }
    class Localizacao {
      <<Entity>>
      +UUID id
      +Coordenada coordenada
      +str? nome_local
      +latitude() float
      +longitude() float
    }
    class SituacaoLocal {
      <<ValueObject>>
      +LocalSalvo local
      +tuple~SituacaoEstacao~ estacoes
      +severidade() Severidade?
    }
    class PreferenciaDeNotificacao {
      <<Entity>>
      +UUID id
      +UUID usuario_id
      +CanalNotificacao canal
      +bool ativa
      +Severidade severidade_minima
      +configurar(ativa, severidade_minima)
      +desligar()
      +avisa(severidade) bool
    }
    class MudancaDeAlerta {
      <<ValueObject>>
      +TipoMudancaAlerta tipo
      +UUID alerta_id
      +int codigo_estacao
      +Severidade severidade
      +str mensagem
      +datetime ocorrida_em
      +Severidade? severidade_anterior
      +entre(anterior, alerta, quando) MudancaDeAlerta?$
      +merece_aviso() bool
    }
    class Aviso {
      <<ValueObject>>
      +Usuario usuario
      +MudancaDeAlerta mudanca
      +Estacao estacao
      +tuple~LocalSalvo~ locais
    }
    class Notificacao {
      <<Entity>>
      +UUID id
      +UUID usuario_id
      +UUID local_id
      +UUID alerta_id
      +CanalNotificacao canal
      +Severidade severidade
      +datetime enviada_em
    }
    class LimiteDeAvisos {
      <<ValueObject>>
      +timedelta intervalo
      +permite(ultima, mudanca, agora) bool
    }
    class StatusUsuario {
      <<Enumeration>>
      ATIVO
      SUSPENSO
    }
    class CanalNotificacao {
      <<Enumeration>>
      EMAIL
    }
    class TipoMudancaAlerta {
      <<Enumeration>>
      ABERTO
      AGRAVADO
      ENCERRADO
    }
    Usuario --> StatusUsuario
    Sessao ..> Usuario : usuario_id
    LocalSalvo ..> Usuario : usuario_id
    LocalSalvo *-- Localizacao
    Localizacao *-- Coordenada
    SituacaoLocal o-- LocalSalvo
    SituacaoLocal o-- "*" SituacaoEstacao
    PreferenciaDeNotificacao ..> Usuario : usuario_id
    PreferenciaDeNotificacao --> CanalNotificacao
    MudancaDeAlerta --> TipoMudancaAlerta
    MudancaDeAlerta ..> Alerta : entre
    Aviso o-- Usuario
    Aviso o-- MudancaDeAlerta
    Aviso o-- Estacao
    Aviso o-- "1..*" LocalSalvo
    Notificacao ..> LocalSalvo : local_id
    Notificacao ..> Alerta : alerta_id
    Notificacao --> CanalNotificacao
    LimiteDeAvisos ..> Notificacao : última por local
    LimiteDeAvisos ..> MudancaDeAlerta
```

As entidades guardam o id do usuário (`usuario_id`) em vez de uma referência ao
objeto, como no banco: um local salvo não carrega a conta inteira. O hash da senha
fica fora de `Usuario`, numa credencial separada da camada de aplicação, e a `Sessao`
guarda só o SHA-256 do token (`docs/decisoes.md`, decisões 5 e 6). `MudancaDeAlerta.entre`
compara o alerta antes e depois de uma avaliação e devolve a mudança (abertura,
agravamento ou encerramento); só abertura e agravamento merecem aviso. `LimiteDeAvisos`
impede um segundo aviso sobre o mesmo local antes de `intervalo`, a menos que a
severidade suba (decisão 8).

## Climatologia (chuva do mês)

```mermaid
classDiagram
    direction LR
    class NormalClimatologica {
      <<ValueObject>>
      +int codigo
      +str nome
      +str uf
      +Coordenada coordenada
      +tuple~float?~ chuva_mensal_mm
      +chuva_do_mes(mes) float?
      +chuva_anual_mm() float?
    }
    class ChuvaMensal {
      <<ValueObject>>
      +int codigo_estacao
      +int ano
      +int mes
      +float acumulado_mm
      +int medicoes
      +NormalClimatologica referencia
      +float distancia_km
      +bool atualizado
      +normal_mm() float?
      +percentual() float?
      +classificacao() ClassificacaoChuva
    }
    class ClassificacaoChuva {
      <<Enumeration>>
      SEM_DADOS
      ABAIXO
      NORMAL
      ACIMA
      +de_percentual(percentual) ClassificacaoChuva$
      +rotulo() str
    }
    ChuvaMensal o-- NormalClimatologica : referencia
    ChuvaMensal --> ClassificacaoChuva
    NormalClimatologica *-- Coordenada
```

`ABAIXO` < 80 % da normal, `NORMAL` de 80 % a 120 %, `ACIMA` > 120 %; `SEM_DADOS`
quando o mês não tem nenhuma leitura.

## Exceções

```mermaid
classDiagram
    direction LR
    Exception <|-- ErroDominio
    ErroDominio <|-- DadoInvalido
    ValueError <|-- DadoInvalido
    ErroDominio <|-- FonteIndisponivel
    class OrigemDados {
      <<Enumeration>>
      REAL
      SIMULADO
    }
```

`DadoInvalido` é lançada quando uma invariante é violada (coordenada fora do intervalo,
período invertido, data sem fuso, raio fora do limite…) e vira HTTP 422 na API.
`FonteIndisponivel` vira 503. O enum `OrigemDados` diz se a fonte ativa é real ou
simulada (`GET /metadados`).
