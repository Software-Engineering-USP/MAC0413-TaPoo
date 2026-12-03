# Diagrama de classes - API (`backend/app/api` e `backend/app/main.py`)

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
      +Autenticacao autenticacao
      +GerenciarLocaisSalvos locais_salvos
      +GerenciarPreferencias preferencias
      +Descadastrar? descadastro
      +Callable relogio
      +bool carregar_na_inicializacao
      +OrigemDados origem_dados
      +frozenset~int~ codigos_com_regra
      +set~int~ regras_sem_estacao
      +set~int~ regras_sem_leituras
      +Lock trava_do_ciclo
    }
    class Repositorios {
      <<FrozenDataclass>>
      +EstacaoRepositorio estacoes
      +MedicaoRepositorio medicoes
      +AlertaRepositorio alertas
      +RegraRepositorio regras
      +UsuarioRepositorio usuarios
      +LocalSalvoRepositorio locais
      +CredencialRepositorio credenciais
      +SessaoRepositorio sessoes
      +PreferenciaRepositorio preferencias
      +NotificacaoRepositorio notificacoes
    }
    class dependencias {
      <<Module>>
      +criar_fonte(relogio) FonteDadosHidrologicos
      +fontes_de_leituras(fonte, estacoes) dict
      +regras_configuradas(fonte) list~RegraAlerta~
      +criar_repositorios(tipo, url, regras) Repositorios
      +criar_canais(origem, config) list~CanalDeNotificacao~
      +montar_container(fonte, relogio, fonte_previsao, repositorios, normais, hasher, ...) Container
      +carga_inicial(container)
      +conferir_estacoes_das_regras(container)
      +executar_ciclo(container) int?
      +criar_agendador(container, intervalo) AgendadorColeta
      +usuario_atual(...) Usuario
    }
    dependencias ..> Container : monta
    dependencias ..> Repositorios : monta
    dependencias ..> FonteDadosHidrologicos : escolhe por FONTE
    dependencias ..> FonteRoteada : leituras por provedor
    dependencias ..> FonteCemaden : com CEMADEN_EMAIL/SENHA
    dependencias ..> RegrasComPadraoDeChuva : só com fonte real
    dependencias ..> CanalDeNotificacao : email (SMTP) ou log
    Container *-- ConsultarDados
    Container *-- SincronizarEstacoes
    Container *-- ColetarMedicoes
    Container *-- CompararChuvaComNormal
    Container *-- Autenticacao
    Container *-- GerenciarLocaisSalvos
    Container *-- GerenciarPreferencias
    Container *-- "0..1" Descadastrar
```

`create_app()` (em `main.py`) recebe a fábrica do container como parâmetro: em
produção é `montar_container`, nos testes é uma fábrica com fonte e repositórios
controlados. No `lifespan` o container é criado, a carga inicial é feita e o
`AgendadorColeta` é iniciado; no encerramento o agendador é parado.

`montar_container` também liga o Observer: cria `AvisarLocaisAfetados` com os canais de
`criar_canais` (email quando há `SMTP_HOST`, senão log) e o registra como observador de
`MonitorarEstacoes`. Com uma fonte real, remove do banco as estações simuladas
(`900000xx`). As leituras passam por uma `FonteRoteada` montada com
`fontes_de_leituras()`: a fonte do inventário atende os provedores que declara e, com
inventário real e `CEMADEN_EMAIL`/`CEMADEN_SENHA`, o provedor `CEMADEN` ganha a
`FonteCemaden`. Também com fonte real, `MonitorarEstacoes` e `ConsultarDados` recebem as
regras embrulhadas em `RegrasComPadraoDeChuva`, que acrescenta a regra genérica de chuva
pelo clima local; com a fonte simulada, recebem as regras do cenário sem mudança. `usuario_atual` é a dependência das rotas autenticadas: lê o
`Authorization: Bearer`, valida a sessão em `Autenticacao` e devolve o `Usuario`.

## Rotas

| Módulo | Rotas | Casos de uso usados |
|---|---|---|
| `main.py` | `GET /health`, `GET /metadados` | - |
| `routers/estacoes.py` | `GET /estacoes`, `/estacoes/proximas`, `/estacoes/{codigo}`, `/medicoes`, `/chuva-mensal`, `/limites`, `/alertas` | `ConsultarDados`, `SincronizarEstacoes`, `ColetarMedicoes`, `CompararChuvaComNormal` |
| `routers/alertas.py` | `GET /alertas?uf=` | `ConsultarDados` |
| `routers/municipios.py` | `GET /municipios/{uf}/{nome}/situacao` | `ConsultarDados` |
| `routers/auth.py` | `POST /auth/cadastro`, `/auth/login`, `/auth/logout`; `GET /auth/me` | `Autenticacao` |
| `routers/me.py` | `GET`/`POST /me/locais`, `GET`/`PATCH`/`DELETE /me/locais/{id}`, `GET /me/notificacoes`, `PUT /me/notificacoes/{canal}` | `GerenciarLocaisSalvos`, `GerenciarPreferencias` (todas exigem `usuario_atual`) |
| `routers/notificacoes.py` | `GET`/`POST /notificacoes/descadastro?token=` | `Descadastrar` (página de confirmação e descadastro) |
| `routers/interno.py` | `POST /interno/ciclo` | `executar_ciclo`, protegido por `CICLO_TOKEN` |
| `erros.py` | `registrar_handlers(app)` | Traduz `NaoAutenticado`→401, `ContaSuspensa`→403, `RecursoNaoEncontrado`→404, `Conflito`→409, `ErroAplicacao`→400, `DadoInvalido`/`LimiteDeLocaisAtingido`/validação→422, `FonteIndisponivel`→503 com `Retry-After` |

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
      +ProvedorLeituras? provedor_leituras
      +bool leituras_integradas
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

### Contas, locais salvos e preferências

```mermaid
classDiagram
    direction TB
    class BaseModel
    <<Pydantic>> BaseModel
    class CadastroIn {
      +str nome
      +str email
      +str senha
    }
    class LoginIn {
      +str email
      +str senha
    }
    class UsuarioOut {
      +UUID id
      +str nome
      +str email
      +StatusUsuario status
      +datetime criado_em
      +de(usuario) UsuarioOut$
    }
    class SessaoOut {
      +str token
      +str tipo
      +datetime expira_em
      +UsuarioOut usuario
      +de(sessao) SessaoOut$
    }
    class LocalSalvoIn {
      +str rotulo
      +float latitude
      +float longitude
      +float raio_km
      +str? nome_local
    }
    class LocalSalvoPatch {
      +str? rotulo
      +float? latitude
      +float? longitude
      +float? raio_km
      +str? nome_local
    }
    class LocalSalvoOut {
      +UUID id
      +str rotulo
      +float latitude
      +float longitude
      +str? nome_local
      +float raio_km
      +datetime criado_em
      +SituacaoLocalOut situacao
      +de(situacao) LocalSalvoOut$
    }
    class SituacaoLocalOut {
      +Severidade? severidade
      +str? severidade_rotulo
      +int quantidade_estacoes
      +list~EstacaoProximaOut~ estacoes
      +de(situacao) SituacaoLocalOut$
    }
    class PreferenciaIn {
      +bool ativa
      +Severidade severidade_minima
    }
    class PreferenciaOut {
      +CanalNotificacao canal
      +bool ativa
      +Severidade severidade_minima
      +str severidade_minima_rotulo
      +de(preferencia) PreferenciaOut$
    }
    class CicloOut {
      +str ciclo
    }
    BaseModel <|-- CadastroIn
    BaseModel <|-- LoginIn
    BaseModel <|-- UsuarioOut
    BaseModel <|-- SessaoOut
    BaseModel <|-- LocalSalvoIn
    BaseModel <|-- LocalSalvoPatch
    BaseModel <|-- LocalSalvoOut
    BaseModel <|-- SituacaoLocalOut
    BaseModel <|-- PreferenciaIn
    BaseModel <|-- PreferenciaOut
    BaseModel <|-- CicloOut
    SessaoOut *-- UsuarioOut
    LocalSalvoOut *-- SituacaoLocalOut
    SituacaoLocalOut *-- "*" EstacaoProximaOut
```

Os esquemas de entrada (`...In`, `LocalSalvoPatch`) validam tamanhos e intervalos antes
de chegar ao domínio: rótulo de até 40 caracteres, coordenadas válidas, raio maior que
zero e de até 50 km (padrão 10 km) e senha de até 128 caracteres. O mínimo de 8
caracteres da senha no cadastro é regra do domínio (`exigir_senha_valida`, em
`dominio/sessao.py`) e vira 422 como `DadoInvalido`. `SessaoOut.tipo` é sempre
`"Bearer"`.

Cada esquema tem um construtor de classe `de(...)` que converte o objeto de domínio
correspondente; o domínio nunca conhece os esquemas. Os formatos com exemplos estão em
[`../contrato-api.md`](../contrato-api.md), gerado da API em execução.
