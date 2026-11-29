# Diagrama de classes — infraestrutura (`backend/app/infra`)

A infraestrutura implementa as portas da camada de aplicação (Adapter e Repository).
Trocar uma implementação não exige mudar domínio nem casos de uso.

## Fontes de dados (Adapter)

```mermaid
classDiagram
    direction TB
    class FonteDadosHidrologicos
    <<Abstract>> FonteDadosHidrologicos
    class FonteDePrevisao
    <<Abstract>> FonteDePrevisao
    class NormaisClimatologicas
    <<Abstract>> NormaisClimatologicas

    class FonteAna {
      -str identificador
      -str senha
      -str base_url
      -float timeout
      +listar_estacoes(filtro) list~Estacao~
      +buscar_estacao(codigo) Estacao?
      +buscar_medicoes(codigo, periodo, alteradas_desde) list~Medicao~
    }
    class FonteFake {
      +origem_dados() OrigemDados
      +regras_iniciais() list~RegraAlerta~
      +listar_estacoes(filtro) list~Estacao~
      +buscar_estacao(codigo) Estacao?
      +buscar_medicoes(codigo, periodo, alteradas_desde) list~Medicao~
    }
    class FonteOpenMeteo {
      +buscar_previsao(coordenada) list~PrevisaoChuva~
    }
    class NormaisInmet {
      +todas() list~NormalClimatologica~
    }
    class ErroFonteAna
    FonteIndisponivel <|-- ErroFonteAna

    FonteDadosHidrologicos <|-- FonteAna
    FonteDadosHidrologicos <|-- FonteFake
    FonteDePrevisao <|-- FonteOpenMeteo
    NormaisClimatologicas <|-- NormaisInmet
    FonteAna ..> ErroFonteAna : lança
    FonteAna ..> HidroWebservice : HTTPS + token OAuth
    FonteOpenMeteo ..> OpenMeteoAPI : HTTPS
    NormaisInmet ..> ArquivoJSON : lê

    class HidroWebservice
    <<SistemaExterno>> HidroWebservice
    class OpenMeteoAPI
    <<SistemaExterno>> OpenMeteoAPI
    class ArquivoJSON {
      <<arquivo>>
      inmet-1991-2020-precipitacao.json
    }
```

- `FonteAna` guarda o token em memória até pouco antes de expirar, renova-o quando a ANA recusa a sessão (401/403), divide períodos longos conforme o limite da ANA e mantém em cache o inventário
  de cada UF já carregada. `carregar_na_inicializacao` é `False`: o inventário só é
  pedido quando alguém consulta estações.
- `FonteFake` gera séries horárias determinísticas para cinco estações fictícias
  (`9000000x`) e é a única fonte que traz regras de alerta (`regras_de_exemplo()`).
  `origem_dados` é `SIMULADO`, o que o frontend usa para exibir o aviso de demonstração.

## Repositórios (Repository)

```mermaid
classDiagram
    direction TB
    class EstacaoRepositorio
    <<Abstract>> EstacaoRepositorio
    class MedicaoRepositorio
    <<Abstract>> MedicaoRepositorio
    class AlertaRepositorio
    <<Abstract>> AlertaRepositorio
    class RegraRepositorio
    <<Abstract>> RegraRepositorio

    class EstacaoRepositorioMemoria
    class MedicaoRepositorioMemoria
    class AlertaRepositorioMemoria
    class RegraRepositorioMemoria {
      +adicionar(regra)
      +da_estacao(codigo) list~RegraAlerta~
    }
    EstacaoRepositorio <|-- EstacaoRepositorioMemoria
    MedicaoRepositorio <|-- MedicaoRepositorioMemoria
    AlertaRepositorio <|-- AlertaRepositorioMemoria
    RegraRepositorio <|-- RegraRepositorioMemoria

    class BancoDeDados {
      +Engine engine
      +criar_tabelas()
      +apagar_tabelas()
    }
    class EstacaoRepositorioSql
    class MedicaoRepositorioSql
    class AlertaRepositorioSql
    EstacaoRepositorio <|-- EstacaoRepositorioSql
    MedicaoRepositorio <|-- MedicaoRepositorioSql
    AlertaRepositorio <|-- AlertaRepositorioSql
    EstacaoRepositorioSql --> BancoDeDados
    MedicaoRepositorioSql --> BancoDeDados
    AlertaRepositorioSql --> BancoDeDados
```

Não existe `RegraRepositorioSql`: mesmo com `REPO=sql`, as regras ficam em memória
(`RegraRepositorioMemoria`) e vêm de `fonte.regras_iniciais()`. O seed de regras a partir
de arquivo é a issue #67.

## Modelos ORM (SQLAlchemy)

```mermaid
classDiagram
    direction LR
    class Base
    <<DeclarativeBase>> Base
    class EstacaoModelo {
      codigo PK
      nome
      tipo
      latitude
      longitude
      uf
      municipio
      rio
      operando
      telemetrica
      atualizado_em
    }
    class MedicaoModelo {
      codigo_estacao PK, FK
      grandeza PK
      data_hora_utc PK
      origem PK
      valor
      consistencia
      status_fonte
      atualizado_na_fonte_em
    }
    class AlertaModelo {
      id PK
      codigo_estacao FK
      severidade
      mensagem
      emitido_em
      status
      encerrado_em
      gatilho_grandeza
      gatilho_data_hora_utc
      gatilho_origem
    }
    class FatorAlertaModelo {
      alerta_id PK, FK
      posicao PK
      descricao
      severidade
      codigo_estacao
      gatilho_grandeza
      gatilho_data_hora_utc
      gatilho_origem
    }
    Base <|-- EstacaoModelo
    Base <|-- MedicaoModelo
    Base <|-- AlertaModelo
    Base <|-- FatorAlertaModelo
    EstacaoModelo "1" -- "*" MedicaoModelo
    EstacaoModelo "1" -- "*" AlertaModelo
    AlertaModelo "1" *-- "*" FatorAlertaModelo
```

`DataHoraUtc` (um `TypeDecorator`) grava e lê datas sempre em UTC, inclusive no SQLite,
que não guarda fuso. Medições são gravadas com *upsert* pela chave natural
`(codigo_estacao, grandeza, data_hora_utc, origem)`. As tabelas são criadas na
inicialização; não há migrações.

## Agendador

```mermaid
classDiagram
    class AgendadorColeta {
      -Callable acao
      -timedelta intervalo
      -timedelta? atraso_inicial
      +rodando() bool
      +iniciar()
      +parar()
    }
```

`AgendadorColeta` roda a ação (`executar_ciclo(container)`, isto é,
`ColetarMedicoes.executar_todas`) em uma tarefa `asyncio` a cada `intervalo`, executando o trabalho bloqueante em uma thread (`asyncio.to_thread`) para não travar as requisições da API. Uma falha
em um ciclo é registrada no log e não impede os ciclos seguintes.
