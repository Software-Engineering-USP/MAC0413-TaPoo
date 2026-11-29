# Diagrama de classes — aplicação (`backend/app/aplicacao`)

A camada de aplicação define as **portas** (classes abstratas em `portas.py`) e os
**casos de uso**, que só conhecem as portas. Quem escolhe a implementação concreta de
cada porta é o composition root (`app/api/dependencias.py`), descrito em
[`classes-api.md`](classes-api.md).

## Portas

```mermaid
classDiagram
    direction LR
    class FonteDadosHidrologicos {
      <<Abstract>>
      +bool carregar_na_inicializacao
      +origem_dados() OrigemDados
      +regras_iniciais() list~RegraAlerta~
      +listar_estacoes(filtro) list~Estacao~*
      +buscar_estacao(codigo) Estacao?*
      +buscar_medicoes(codigo, periodo, alteradas_desde) list~Medicao~*
    }
    class FonteDePrevisao {
      <<Abstract>>
      +buscar_previsao(coordenada) list~PrevisaoChuva~*
    }
    class NormaisClimatologicas {
      <<Abstract>>
      +todas() list~NormalClimatologica~*
    }
    class EstacaoRepositorio {
      <<Abstract>>
      +salvar_varias(estacoes) int*
      +por_codigo(codigo) Estacao?*
      +buscar(filtro) list~Estacao~*
      +monitoradas() list~Estacao~*
      +remover_varias(codigos) int*
    }
    class MedicaoRepositorio {
      <<Abstract>>
      +salvar_varias(medicoes) int*
      +serie(codigo, grandeza, periodo) SerieTemporal*
      +ultima_atualizacao(codigo) datetime?*
    }
    class AlertaRepositorio {
      <<Abstract>>
      +salvar(alerta)*
      +ativo_da_estacao(codigo) Alerta?*
      +ativos() list~Alerta~*
      +historico_da_estacao(codigo, limite) list~Alerta~*
    }
    class RegraRepositorio {
      <<Abstract>>
      +da_estacao(codigo) list~RegraAlerta~*
    }
    class OrigemDados {
      <<Enumeration>>
      REAL
      SIMULADO
    }
    FonteDadosHidrologicos --> OrigemDados
```

## Casos de uso

```mermaid
classDiagram
    direction TB
    class SincronizarEstacoes {
      +executar(filtro) int
      +garantir(codigo) Estacao?
    }
    class ColetarMedicoes {
      +executar(codigo) int
      +executar_periodo(codigo, periodo) int
      +executar_todas() int
    }
    class MonitorarEstacoes {
      +executar(codigo) Alerta?
    }
    class ConsultarDados {
      +listar_estacoes(filtro) list~SituacaoEstacao~
      +estacao(codigo) Estacao
      +situacao_estacao(codigo) SituacaoEstacao
      +situacao_municipio(uf, municipio) SituacaoMunicipio
      +estacoes_proximas(centro, raio_km) list
      +serie(codigo, grandeza, periodo) SerieTemporal
      +alertas_ativos() list~Alerta~
      +regras_estacao(codigo) list~RegraAlerta~
      +historico_alertas(codigo, limite) list~Alerta~
    }
    class CompararChuvaComNormal {
      +executar(codigo) ChuvaMensal
      +referencia(coordenada, mes) tuple
    }
    class FiltroEstacoes {
      <<ValueObject>>
      +str? uf
      +TipoEstacao? tipo
      +bool apenas_telemetricas
      +str? municipio
      +str? texto
      +aceita(estacao) bool
    }

    SincronizarEstacoes --> FonteDadosHidrologicos
    SincronizarEstacoes --> EstacaoRepositorio
    ColetarMedicoes --> FonteDadosHidrologicos
    ColetarMedicoes --> EstacaoRepositorio
    ColetarMedicoes --> MedicaoRepositorio
    ColetarMedicoes --> MonitorarEstacoes : reavalia após coletar
    MonitorarEstacoes --> MedicaoRepositorio
    MonitorarEstacoes --> RegraRepositorio
    MonitorarEstacoes --> AlertaRepositorio
    MonitorarEstacoes --> "0..1" FonteDePrevisao
    MonitorarEstacoes ..> AvaliadorAlertas : cria por estação
    ConsultarDados --> EstacaoRepositorio
    ConsultarDados --> MedicaoRepositorio
    ConsultarDados --> AlertaRepositorio
    ConsultarDados --> "0..1" RegraRepositorio
    CompararChuvaComNormal --> EstacaoRepositorio
    CompararChuvaComNormal --> MedicaoRepositorio
    CompararChuvaComNormal --> NormaisClimatologicas
    CompararChuvaComNormal --> ColetarMedicoes : completa o mês
    SincronizarEstacoes ..> FiltroEstacoes
    ConsultarDados ..> FiltroEstacoes

    class FonteDadosHidrologicos
    <<Abstract>> FonteDadosHidrologicos
    class FonteDePrevisao
    <<Abstract>> FonteDePrevisao
    class NormaisClimatologicas
    <<Abstract>> NormaisClimatologicas
    class EstacaoRepositorio
    <<Abstract>> EstacaoRepositorio
    class MedicaoRepositorio
    <<Abstract>> MedicaoRepositorio
    class AlertaRepositorio
    <<Abstract>> AlertaRepositorio
    class RegraRepositorio
    <<Abstract>> RegraRepositorio
    class AvaliadorAlertas
    <<Dominio>> AvaliadorAlertas
```

Todos os casos de uso recebem um `relogio: Callable[[], datetime]` no construtor (padrão
`agora_utc`); os testes passam um relógio fixo para tornar o tempo determinístico.

## Erros de aplicação

```mermaid
classDiagram
    direction LR
    Exception <|-- ErroAplicacao
    ErroAplicacao <|-- RecursoNaoEncontrado
    RecursoNaoEncontrado <|-- EstacaoNaoEncontrada
    RecursoNaoEncontrado <|-- MunicipioNaoEncontrado
    RecursoNaoEncontrado <|-- NormalNaoEncontrada
    ErroAplicacao <|-- EstacaoSemChuva
```

Na API, `RecursoNaoEncontrado` vira 404 e os demais `ErroAplicacao` (como
`EstacaoSemChuva`) viram 400 (`app/api/erros.py`).
