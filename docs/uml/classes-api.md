# Diagrama de classes — API (`backend/app/api` e `backend/app/main.py`)

A camada de API é fina: as rotas recebem os casos de uso por injeção de dependência
(`Depends`), chamam um método e convertem o resultado em um esquema Pydantic. Ela é a
única camada que conhece FastAPI.

## Composition root

```mermaid
classDiagram
    direction LR
    class Container {
      <<FrozenDataclass>>
      +ConsultarDados consulta
      +SincronizarEstacoes sincronizar
      +ColetarMedicoes coletar
      +CompararChuvaComNormal chuva_mensal
      +Callable relogio
      +bool carregar_na_inicializacao
      +OrigemDados origem_dados
    }
    class Repositorios {
      <<FrozenDataclass>>
      +EstacaoRepositorio estacoes
      +MedicaoRepositorio medicoes
      +AlertaRepositorio alertas
      +RegraRepositorio regras
    }
    class dependencias {
      <<Module>>
      +criar_fonte(relogio) FonteDadosHidrologicos
      +criar_repositorios(tipo, url, regras) Repositorios
      +montar_container(fonte, relogio, fonte_previsao, repositorios, normais) Container
      +carga_inicial(container)
      +executar_ciclo(container) int
      +criar_agendador(container, intervalo) AgendadorColeta
    }
    dependencias ..> Container : monta
    dependencias ..> Repositorios : monta
    dependencias ..> FonteDadosHidrologicos : escolhe por FONTE
    Container *-- ConsultarDados
    Container *-- SincronizarEstacoes
    Container *-- ColetarMedicoes
    Container *-- CompararChuvaComNormal
```

`create_app()` (em `main.py`) recebe a fábrica do container como parâmetro: em
produção é `montar_container`, nos testes é uma fábrica com fonte e repositórios
controlados. No `lifespan` o container é criado, a carga inicial é feita e o
`AgendadorColeta` é iniciado; no encerramento o agendador é parado.

## Rotas

| Módulo | Rotas | Casos de uso usados |
|---|---|---|
| `main.py` | `GET /health`, `GET /metadados` | — |
| `routers/estacoes.py` | `GET /estacoes`, `/estacoes/proximas`, `/estacoes/{codigo}`, `/medicoes`, `/chuva-mensal`, `/limites`, `/alertas` | `ConsultarDados`, `SincronizarEstacoes`, `ColetarMedicoes`, `CompararChuvaComNormal` |
| `routers/alertas.py` | `GET /alertas?uf=` | `ConsultarDados` |
| `routers/municipios.py` | `GET /municipios/{uf}/{nome}/situacao` | `ConsultarDados` |
| `routers/auth.py` | `POST /auth/cadastro`, `/auth/login`, `/auth/logout`, `GET /auth/me` | `Autenticacao` |
| `routers/me.py` | `GET/POST /me/locais`, `GET/PATCH/DELETE /me/locais/{id}`, `GET /me/notificacoes`, `PUT /me/notificacoes/{canal}` | `GerenciarLocaisSalvos`, `GerenciarPreferencias` |
| `routers/interno.py` | `POST /interno/ciclo` (protegida por `CICLO_TOKEN`) | `MonitorarEstacoes` |
| `routers/notificacoes.py` | `GET/POST /notificacoes/descadastro` (token assinado) | `GerenciarPreferencias` |
| `erros.py` | `registrar_handlers(app)` | Traduz `RecursoNaoEncontrado`→404, `ErroAplicacao`→400, `CredenciaisInvalidas`/sessão→401, `ContaSuspensa`→403, `EmailJaCadastrado`→409, `DadoInvalido`/validação→422, `FonteIndisponivel`→503 com `Retry-After` |

## Esquemas de resposta (`schemas.py`)

```mermaid
classDiagram
    direction TB
    class BaseModel
    <<Pydantic>> BaseModel
    class EstacaoOut {
      +int codigo
      +str nome
      +TipoEstacao tipo
      +float latitude
      +float longitude
      +str uf
      +str municipio
      +str? rio
      +bool operando
      +bool telemetrica
      +list~Grandeza~ grandezas
      +Severidade severidade
      +str severidade_rotulo
      +AlertaOut? alerta
      +de(situacao) EstacaoOut$
    }
    class EstacaoProximaOut {
      +float distancia_km
      +com_distancia(situacao, distancia_km) EstacaoProximaOut$
    }
    class AlertaOut {
      +UUID id
      +int codigo_estacao
      +Severidade severidade
      +str severidade_rotulo
      +StatusAlerta status
      +str mensagem
      +list~FatorAvaliacaoOut~ fatores
      +datetime emitido_em
      +datetime? encerrado_em
      +de(alerta) AlertaOut$
    }
    class FatorAvaliacaoOut {
      +str descricao
      +Severidade severidade
      +str severidade_rotulo
    }
    class SerieOut {
      +int codigo_estacao
      +Grandeza grandeza
      +str grandeza_rotulo
      +str unidade
      +datetime inicio
      +datetime fim
      +list~MedicaoOut~ medicoes
    }
    class MedicaoOut {
      +datetime data_hora_utc
      +float valor
      +NivelConsistencia consistencia
      +str? status_fonte
      +OrigemDado origem
      +datetime? atualizado_na_fonte_em
    }
    class LimiteEstacaoOut {
      +Grandeza grandeza
      +TipoRegraAlerta tipo
      +str descricao
      +str unidade
      +float? janela_horas
      +float atencao
      +float alerta
      +float? emergencia
    }
    class SituacaoMunicipioOut {
      +str uf
      +str municipio
      +Severidade severidade
      +str severidade_rotulo
      +list~EstacaoOut~ estacoes
    }
    class ChuvaMensalOut {
      +int codigo_estacao
      +int ano
      +int mes
      +float acumulado_mm
      +int medicoes
      +float normal_mm
      +float? percentual
      +ClassificacaoChuva classificacao
      +str classificacao_rotulo
      +bool atualizado
      +NormalReferenciaOut referencia
    }
    class NormalReferenciaOut {
      +int codigo
      +str nome
      +str uf
      +float latitude
      +float longitude
      +float distancia_km
      +str fonte
    }
    BaseModel <|-- EstacaoOut
    EstacaoOut <|-- EstacaoProximaOut
    BaseModel <|-- AlertaOut
    BaseModel <|-- FatorAvaliacaoOut
    BaseModel <|-- SerieOut
    BaseModel <|-- MedicaoOut
    BaseModel <|-- LimiteEstacaoOut
    BaseModel <|-- SituacaoMunicipioOut
    BaseModel <|-- ChuvaMensalOut
    BaseModel <|-- NormalReferenciaOut
    EstacaoOut o-- "0..1" AlertaOut
    AlertaOut *-- "*" FatorAvaliacaoOut
    SerieOut *-- "*" MedicaoOut
    SituacaoMunicipioOut *-- "*" EstacaoOut
    ChuvaMensalOut *-- NormalReferenciaOut
```

Cada esquema tem um construtor de classe `de(...)` que converte o objeto de domínio
correspondente; o domínio nunca conhece os esquemas. Os formatos com exemplos estão em
[`../contrato-api.md`](../contrato-api.md), gerado da API em execução.
