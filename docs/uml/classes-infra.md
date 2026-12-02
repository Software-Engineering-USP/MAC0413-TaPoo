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
      +provedores_de_leituras() frozenset~ProvedorLeituras~
      +listar_estacoes(filtro) list~Estacao~
      +buscar_estacao(codigo) Estacao?
      +buscar_medicoes(codigo, periodo, alteradas_desde) list~Medicao~
    }
    class FonteCemaden {
      -str email
      -str senha
      -EstacaoRepositorio estacoes
      -LimiteDeRequisicoes limite
      +provedores_de_leituras() frozenset~ProvedorLeituras~
      +janela_maxima_da_coleta(codigo) timedelta
      +listar_estacoes(filtro) list~Estacao~
      +buscar_estacao(codigo) Estacao?
      +buscar_medicoes(codigo, periodo, alteradas_desde) list~Medicao~
      +codigo_cemaden(estacao) str?
    }
    class LimiteDeRequisicoes {
      -int maximo
      -float intervalo
      +aguardar()
    }
    class FonteSimulada {
      -datetime? agora
      -Path arquivo
      +origem_dados() OrigemDados
      +regras_iniciais() list~RegraAlerta~
      +codigos() tuple~int~
      +listar_estacoes(filtro) list~Estacao~
      +buscar_estacao(codigo) Estacao?
      +buscar_medicoes(codigo, periodo, alteradas_desde) list~Medicao~
    }
    class FonteOpenMeteo {
      +buscar_previsao(coordenada) list~PrevisaoChuva~
    }
    class NormaisInmet {
      -Path arquivo
      +todas() list~NormalClimatologica~
    }
    class ErroFonteAna
    class ErroFonteCemaden
    FonteIndisponivel <|-- ErroFonteAna
    FonteIndisponivel <|-- ErroFonteCemaden
    class EstacaoRepositorio
    <<Abstract>> EstacaoRepositorio

    FonteDadosHidrologicos <|-- FonteAna
    FonteDadosHidrologicos <|-- FonteCemaden
    FonteDadosHidrologicos <|-- FonteSimulada
    FonteDePrevisao <|-- FonteOpenMeteo
    NormaisClimatologicas <|-- NormaisInmet
    FonteAna ..> ErroFonteAna : lança
    FonteAna ..> HidroWebservice : HTTPS + token OAuth
    FonteCemaden ..> ErroFonteCemaden : lança
    FonteCemaden ..> CemadenPED : HTTPS + token de 4 h
    FonteCemaden --> EstacaoRepositorio : lê codigo_adicional e UF
    FonteCemaden *-- LimiteDeRequisicoes : 12 por minuto
    FonteOpenMeteo ..> OpenMeteoAPI : HTTPS
    FonteSimulada ..> CenarioJSON : lê
    NormaisInmet ..> NormaisJSON : lê

    class HidroWebservice
    <<SistemaExterno>> HidroWebservice
    class CemadenPED
    <<SistemaExterno>> CemadenPED
    class OpenMeteoAPI
    <<SistemaExterno>> OpenMeteoAPI
    class CenarioJSON {
      <<arquivo>>
      cenario-demo.json
    }
    class NormaisJSON {
      <<arquivo>>
      inmet-1991-2020-precipitacao.json
    }
```

- `FonteAna` guarda o token em memória até pouco antes de expirar, renova-o quando a ANA
  recusa a sessão (401/403), divide períodos longos conforme o limite da ANA e mantém em
  cache o inventário de cada UF já carregada. `carregar_na_inicializacao` é `False`: o
  inventário só é pedido quando alguém consulta estações. Ao mapear o inventário, marca
  `provedor_leituras = CEMADEN` nas estações operadas pelo Cemaden e guarda o
  `Codigo_Adicional`; declara que só busca leituras do provedor `ANA`.
- `FonteCemaden` (`fontes/cemaden.py`, decisão 12) só busca leituras: `listar_estacoes`
  devolve lista vazia e `buscar_estacao`, `None`, porque o inventário continua vindo da
  ANA. Ela acha o código do Cemaden a partir do `Codigo_Adicional` e do cadastro do PED
  (baixado uma vez por dia), passa toda requisição por `LimiteDeRequisicoes` (janela
  deslizante de 12 requisições em 61 s), lê os períodos recentes de uma consulta da UF
  inteira guardada por 5 minutos e declara `janela_maxima_da_coleta` de 5 h para a coleta
  caber nessa consulta. Só entra em `fontes_de_leituras()` (`api/dependencias.py`) com
  `CEMADEN_EMAIL`/`CEMADEN_SENHA` e inventário real. A `FonteRoteada`, da camada de
  aplicação, escolhe entre ela e a `FonteAna` pelo provedor da estação.
- `FonteSimulada` lê de `dados/cenario-demo.json` (ou de `CENARIO_SIMULADO`) 20 estações
  fictícias (`900000xx`), os perfis das séries horárias determinísticas e as regras de
  alerta. É a única fonte que traz regras (`regras_iniciais()`); com a ANA, as regras vêm
  de `REGRAS_ARQUIVO`. `origem_dados` é `SIMULADO`, o que o frontend usa para exibir o
  aviso de demonstração. O nome antigo, `FonteFake` (`fontes/fake.py`), é um alias.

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
    class UsuarioRepositorio
    <<Abstract>> UsuarioRepositorio
    class CredencialRepositorio
    <<Abstract>> CredencialRepositorio
    class SessaoRepositorio
    <<Abstract>> SessaoRepositorio
    class LocalSalvoRepositorio
    <<Abstract>> LocalSalvoRepositorio
    class PreferenciaRepositorio
    <<Abstract>> PreferenciaRepositorio
    class NotificacaoRepositorio
    <<Abstract>> NotificacaoRepositorio

    class RegraRepositorioMemoria {
      +adicionar(regra)
      +da_estacao(codigo) list~RegraAlerta~
    }
    RegraRepositorio <|-- RegraRepositorioMemoria

    EstacaoRepositorio <|-- EstacaoRepositorioMemoria
    EstacaoRepositorio <|-- EstacaoRepositorioSql
    MedicaoRepositorio <|-- MedicaoRepositorioMemoria
    MedicaoRepositorio <|-- MedicaoRepositorioSql
    AlertaRepositorio <|-- AlertaRepositorioMemoria
    AlertaRepositorio <|-- AlertaRepositorioSql
    UsuarioRepositorio <|-- UsuarioRepositorioMemoria
    UsuarioRepositorio <|-- UsuarioRepositorioSql
    CredencialRepositorio <|-- CredencialRepositorioMemoria
    CredencialRepositorio <|-- CredencialRepositorioSql
    SessaoRepositorio <|-- SessaoRepositorioMemoria
    SessaoRepositorio <|-- SessaoRepositorioSql
    LocalSalvoRepositorio <|-- LocalSalvoRepositorioMemoria
    LocalSalvoRepositorio <|-- LocalSalvoRepositorioSql
    PreferenciaRepositorio <|-- PreferenciaRepositorioMemoria
    PreferenciaRepositorio <|-- PreferenciaRepositorioSql
    NotificacaoRepositorio <|-- NotificacaoRepositorioMemoria
    NotificacaoRepositorio <|-- NotificacaoRepositorioSql

    class BancoDeDados {
      +Engine engine
      +migrar()
      +apagar_tabelas()
    }
    EstacaoRepositorioSql --> BancoDeDados
    MedicaoRepositorioSql --> BancoDeDados
    AlertaRepositorioSql --> BancoDeDados
    UsuarioRepositorioSql --> BancoDeDados
    CredencialRepositorioSql --> BancoDeDados
    SessaoRepositorioSql --> BancoDeDados
    LocalSalvoRepositorioSql --> BancoDeDados
    PreferenciaRepositorioSql --> BancoDeDados
    NotificacaoRepositorioSql --> BancoDeDados

    UsuarioRepositorioMemoria <.. LocalSalvoRepositorioMemoria : remove em cascata
    UsuarioRepositorioMemoria <.. SessaoRepositorioMemoria : remove em cascata
```

Cada porta tem uma implementação em memória (`infra/memoria/repositorios.py`, usada nos
testes e com `REPO=memoria`) e uma em SQL (`infra/persistencia/repositorios_sql.py`).
Os dois lados passam pelos mesmos testes de contrato
(`test_repositorios_contrato.py` e `test_repositorios_usuarios_contrato.py`). Em memória,
os repositórios de credenciais, sessões, locais, preferências e notificações recebem o
`UsuarioRepositorioMemoria` e apagam os dados do usuário removido, como o `ON DELETE
CASCADE` do banco.

Não existe `RegraRepositorioSql`: mesmo com `REPO=sql`, as regras ficam em memória
(`RegraRepositorioMemoria`) e vêm de `REGRAS_ARQUIVO` ou de `fonte.regras_iniciais()`.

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
      provedor_leituras
      codigo_adicional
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
      codigo_estacao FK
      gatilho_grandeza
      gatilho_data_hora_utc
      gatilho_origem
    }
    class UsuarioModelo {
      id PK
      nome
      email único
      criado_em
      status
    }
    class CredencialModelo {
      usuario_id PK, FK
      senha_hash
    }
    class SessaoModelo {
      id PK
      usuario_id FK
      token_hash único
      criada_em
      expira_em
    }
    class LocalizacaoModelo {
      id PK
      latitude
      longitude
      nome_local
    }
    class LocalSalvoModelo {
      id PK
      usuario_id FK
      localizacao_id FK
      rotulo
      raio_km
      criado_em
    }
    class PreferenciaModelo {
      id PK
      usuario_id FK
      canal
      ativa
      severidade_minima
    }
    class NotificacaoModelo {
      id PK
      usuario_id FK
      local_id FK
      alerta_id FK
      canal
      severidade
      enviada_em
    }
    Base <|-- EstacaoModelo
    Base <|-- MedicaoModelo
    Base <|-- AlertaModelo
    Base <|-- FatorAlertaModelo
    Base <|-- UsuarioModelo
    Base <|-- CredencialModelo
    Base <|-- SessaoModelo
    Base <|-- LocalizacaoModelo
    Base <|-- LocalSalvoModelo
    Base <|-- PreferenciaModelo
    Base <|-- NotificacaoModelo
    EstacaoModelo "1" -- "*" MedicaoModelo
    EstacaoModelo "1" -- "*" AlertaModelo
    AlertaModelo "1" *-- "*" FatorAlertaModelo
    UsuarioModelo "1" *-- "0..1" CredencialModelo
    UsuarioModelo "1" *-- "*" SessaoModelo
    UsuarioModelo "1" *-- "*" LocalSalvoModelo
    LocalSalvoModelo "*" --> "1" LocalizacaoModelo
    UsuarioModelo "1" *-- "*" PreferenciaModelo
    UsuarioModelo "1" *-- "*" NotificacaoModelo
    LocalSalvoModelo "1" -- "*" NotificacaoModelo
    AlertaModelo "1" -- "*" NotificacaoModelo
```

`DataHoraUtc` (um `TypeDecorator`) grava e lê datas sempre em UTC, inclusive no SQLite,
que não guarda fuso. Medições são gravadas com *upsert* pela chave natural
`(codigo_estacao, grandeza, data_hora_utc, origem)`. As chaves estrangeiras usam
`ON DELETE CASCADE`: remover um usuário apaga credencial, sessões, locais, preferências e
notificações. Há unicidade de `email`, de `token_hash` e de `(usuario_id, canal)` nas
preferências.

O esquema é criado e atualizado por migrações Alembic
(`infra/persistencia/migracoes/versions/`), aplicadas por `BancoDeDados.migrar()` na
inicialização (`docs/decisoes.md`, decisão 4). A mais recente, `0006_provedor_de_leituras`,
acrescenta `provedor_leituras` e `codigo_adicional` às estações e marca como `ANA` as
telemétricas já gravadas. `tests/infra/test_migracoes.py` falha se
os modelos e as migrações divergirem.

## Notificações e segurança

```mermaid
classDiagram
    direction TB
    class CanalDeNotificacao
    <<Abstract>> CanalDeNotificacao
    class HasherDeSenha
    <<Abstract>> HasherDeSenha
    class TokensDeDescadastro
    <<Abstract>> TokensDeDescadastro

    class CanalEmail {
      -EnviadorDeEmail enviador
      -TokensDeDescadastro tokens
      -str url_app
      -str url_api
      -str fonte_dos_dados
      +canal() CanalNotificacao
      +enviar(aviso)
    }
    class CanalDeLog {
      +canal() CanalNotificacao
      +enviar(aviso)
    }
    class EnviadorDeEmail {
      <<Abstract>>
      +enviar(mensagem)*
    }
    class EnviadorSmtp {
      -str host
      -int porta
      -str seguranca
      -str remetente
      +enviar(mensagem)
    }
    class MensagemEmail {
      <<ValueObject>>
      destinatario
      assunto
      texto
      html
      cabecalhos
    }
    class HasherArgon2 {
      +gerar(senha) str
      +verificar(senha_hash, senha) bool
      +precisa_atualizar(senha_hash) bool
    }
    class TokensDeDescadastroHmac {
      -str segredo
      +gerar(usuario_id, canal) str
      +ler(token) tuple
    }
    CanalDeNotificacao <|-- CanalEmail
    CanalDeNotificacao <|-- CanalDeLog
    EnviadorDeEmail <|-- EnviadorSmtp
    CanalEmail --> EnviadorDeEmail
    CanalEmail --> TokensDeDescadastro : link de descadastro
    CanalEmail ..> MensagemEmail : monta
    HasherDeSenha <|-- HasherArgon2
    TokensDeDescadastro <|-- TokensDeDescadastroHmac
    EnviadorSmtp ..> ServidorSMTP : TLS

    class ServidorSMTP
    <<SistemaExterno>> ServidorSMTP
```

`CanalEmail` monta o email do `Aviso` (locais afetados e distância até a estação,
severidade, horário da avaliação, fonte dos dados, link da estação, aviso de que não
substitui a Defesa Civil e o link assinado de descadastro com os cabeçalhos
`List-Unsubscribe`) e o entrega por um `EnviadorDeEmail`; nos testes, um enviador falso
guarda as mensagens. Sem `SMTP_HOST`, o canal é o `CanalDeLog`, que escreve o aviso no
log sem o email nem o nome da pessoa (`docs/decisoes.md`, decisões 8 e 9).
`HasherArgon2` gera hashes argon2id e `TokensDeDescadastroHmac` assina os links de
descadastro com HMAC-SHA256 e `DESCADASTRO_SEGREDO`.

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

`AgendadorColeta` roda a ação (`executar_ciclo(container)`: coleta das estações
monitoradas, reavaliação dos alertas, conferência das estações das regras e limpeza das
sessões expiradas) em uma tarefa `asyncio` a cada `intervalo`, executando o trabalho
bloqueante em uma thread (`asyncio.to_thread`) para não travar as requisições da API.
Uma falha em um ciclo é registrada no log e não impede os ciclos seguintes. No Render, o
workflow `ciclo` chama `POST /interno/ciclo` a cada 15 minutos, que roda o mesmo ciclo.
