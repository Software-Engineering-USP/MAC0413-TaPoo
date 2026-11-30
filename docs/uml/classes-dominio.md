# Diagrama de classes — domínio (`backend/app/dominio`)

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
    Estacao *-- Coordenada
    Estacao *-- Municipio
    Estacao --> TipoEstacao
    SituacaoEstacao o-- Estacao
    SituacaoEstacao o-- "0..1" Alerta
    SituacaoMunicipio *-- Municipio
    SituacaoMunicipio o-- "1..*" SituacaoEstacao
```

`Estacao` usa o enum `TipoEstacao` em vez de subclasses — a justificativa está em
[`../decisoes.md`](../decisoes.md) e em [`../relatorio-poo.md`](../relatorio-poo.md).
`Municipio` compara pelo nome normalizado (sem acento e maiúsculas) e pela UF.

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
      +no_periodo(periodo) SerieTemporal
      +ultimo() Medicao
      +maximo() Medicao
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
      +grandeza() Grandeza*
      +usa_serie() bool
      +avaliar(entrada) Severidade*
      +descrever(severidade, entrada) str*
      +limites() LimitesClassificacao*
      +possui_dados(entrada) bool
      +medicao_gatilho(entrada) Medicao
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
    RegraAlerta <|-- RegraCotaReferencia
    RegraAlerta <|-- RegraChuvaAcumulada
    RegraAlerta <|-- RegraChuvaPrevisao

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
      +fator_mais_grave() FatorAvaliacao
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
```

`DadoInvalido` é lançada quando uma invariante é violada (coordenada fora do intervalo,
período invertido, data sem fuso…) e vira HTTP 422 na API. `FonteIndisponivel` vira 503.
