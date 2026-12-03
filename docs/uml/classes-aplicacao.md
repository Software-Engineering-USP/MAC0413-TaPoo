# Diagrama de classes - aplicação (`backend/app/aplicacao`)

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
      +provedores_de_leituras() frozenset~ProvedorLeituras~
      +regras_iniciais() list~RegraAlerta~
      +janela_maxima_da_coleta(codigo) timedelta?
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

`provedores_de_leituras` e `janela_maxima_da_coleta` têm implementação padrão: todos os
provedores (fontes que inventam as próprias leituras, como a simulada) e nenhuma janela
máxima. A `FonteAna` declara só `ANA`; a `FonteCemaden` declara `CEMADEN` e uma janela de
5 h, que cabe na consulta da UF inteira (decisão 12).

### Composições sobre as portas

Duas classes da aplicação implementam uma porta embrulhando outras implementações da
mesma porta. Assim, a coleta, o monitoramento e a consulta não mudaram quando o Cemaden e
a regra genérica de chuva entraram.

```mermaid
classDiagram
    direction LR
    class FonteRoteada {
      <<Composite>>
      +provedores_de_leituras() frozenset~ProvedorLeituras~
      +listar_estacoes(filtro) list~Estacao~
      +buscar_estacao(codigo) Estacao?
      +janela_maxima_da_coleta(codigo) timedelta?
      +buscar_medicoes(codigo, periodo, alteradas_desde) list~Medicao~
      +fonte_das_leituras(codigo) FonteDadosHidrologicos
    }
    class RegrasComPadraoDeChuva {
      <<Decorator>>
      +da_estacao(codigo) list~RegraAlerta~
      +padrao_da_estacao(codigo) RegraChuvaPeloClima?
    }
    class FonteDadosHidrologicos
    <<Abstract>> FonteDadosHidrologicos
    class RegraRepositorio
    <<Abstract>> RegraRepositorio
    class EstacaoRepositorio
    <<Abstract>> EstacaoRepositorio
    class NormaisClimatologicas
    <<Abstract>> NormaisClimatologicas
    class RegraChuvaPeloClima
    <<Dominio>> RegraChuvaPeloClima

    FonteDadosHidrologicos <|.. FonteRoteada
    FonteRoteada --> "1" FonteDadosHidrologicos : inventario
    FonteRoteada --> "*" FonteDadosHidrologicos : leituras por ProvedorLeituras
    FonteRoteada --> EstacaoRepositorio : lê provedor_leituras
    RegraRepositorio <|.. RegrasComPadraoDeChuva
    RegrasComPadraoDeChuva --> RegraRepositorio : regras cadastradas
    RegrasComPadraoDeChuva --> EstacaoRepositorio
    RegrasComPadraoDeChuva --> NormaisClimatologicas
    RegrasComPadraoDeChuva ..> RegraChuvaPeloClima : cria e guarda por mês
```

- **`FonteRoteada`** (`aplicacao/fonte_roteada.py`, decisão 11): o inventário vai para a
  fonte escolhida por `FONTE`; as leituras, para a fonte do `provedor_leituras` da
  estação. Estação sem provedor segue para a fonte do inventário; provedor sem fonte
  registrada lança `LeiturasNaoIntegradas` (409) sem consultar ninguém. Só
  `ColetarMedicoes` a recebe (e, por ela, as rotas de medições e a chuva do mês); a
  sincronização usa a fonte do inventário direto.
- **`RegrasComPadraoDeChuva`** (`aplicacao/regras_padrao.py`, decisão 13): devolve as
  regras cadastradas e, se a estação é telemétrica, mede chuva e não tem regra de chuva
  acumulada ativa, acrescenta uma `RegraChuvaPeloClima` com a normal da estação do INMET
  mais próxima. A regra gerada fica guardada por estação e mês. O container só a usa com
  fonte real; com a fonte simulada, `MonitorarEstacoes` e `ConsultarDados` recebem o
  repositório de regras sem decorar.

### Portas de contas e avisos

```mermaid
classDiagram
    direction LR
    class UsuarioRepositorio {
      <<Abstract>>
      +salvar(usuario)*
      +por_id(usuario_id) Usuario?*
      +por_email(email) Usuario?*
      +remover(usuario_id) bool*
    }
    class CredencialRepositorio {
      <<Abstract>>
      +cadastrar(usuario, senha_hash)*
      +salvar(usuario_id, senha_hash)*
      +hash_da_senha(usuario_id) str?*
    }
    class SessaoRepositorio {
      <<Abstract>>
      +salvar(sessao)*
      +por_token_hash(token_hash) Sessao?*
      +remover(sessao_id) bool*
      +remover_do_usuario(usuario_id) int*
      +remover_expiradas(agora) int*
    }
    class HasherDeSenha {
      <<Abstract>>
      +gerar(senha) str*
      +verificar(senha_hash, senha) bool*
      +precisa_atualizar(senha_hash) bool*
    }
    class LocalSalvoRepositorio {
      <<Abstract>>
      +salvar(local)*
      +por_id(local_id) LocalSalvo?*
      +do_usuario(usuario_id) list~LocalSalvo~*
      +remover(local_id) bool*
      +que_contem(coordenada) list~LocalSalvo~*
    }
    class PreferenciaRepositorio {
      <<Abstract>>
      +salvar(preferencia)*
      +do_usuario(usuario_id) list~PreferenciaDeNotificacao~*
      +do_canal(usuario_id, canal) PreferenciaDeNotificacao?*
    }
    class NotificacaoRepositorio {
      <<Abstract>>
      +salvar(notificacao)*
      +ultima_do_local(local_id, canal) Notificacao?*
      +do_usuario(usuario_id) list~Notificacao~*
    }
    class ObservadorDeAlertas {
      <<Abstract>>
      +ao_mudar(mudanca)*
    }
    class CanalDeNotificacao {
      <<Abstract>>
      +canal() CanalNotificacao*
      +enviar(aviso)*
    }
    class TokensDeDescadastro {
      <<Abstract>>
      +gerar(usuario_id, canal) str*
      +ler(token) tuple*
    }
```

`CredencialRepositorio` guarda o hash da senha separado de `UsuarioRepositorio`, para
que listar ou exibir um usuário nunca carregue o hash (`docs/decisoes.md`, decisão 5).
`ObservadorDeAlertas` é o observador do padrão Observer: `MonitorarEstacoes` publica
cada `MudancaDeAlerta` sem saber quem a recebe (decisão 8).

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
      +leituras_integradas(estacao) bool
    }
    class MonitorarEstacoes {
      +executar(codigo) Alerta?
    }
    class ObservadorDeAlertas
    <<Abstract>> ObservadorDeAlertas
    class ConsultarDados {
      +listar_estacoes(filtro) list~SituacaoEstacao~
      +estacao(codigo) Estacao
      +situacao_estacao(codigo) SituacaoEstacao
      +situacao_municipio(uf, municipio) SituacaoMunicipio
      +estacoes_proximas(centro, raio_km) list
      +serie(codigo, grandeza, periodo) SerieTemporal
      +alertas_ativos(uf) list~Alerta~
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
    ColetarMedicoes --> FonteDadosHidrologicos : FonteRoteada
    ColetarMedicoes --> EstacaoRepositorio
    ColetarMedicoes --> MedicaoRepositorio
    ColetarMedicoes --> MonitorarEstacoes : reavalia após coletar
    MonitorarEstacoes --> MedicaoRepositorio
    MonitorarEstacoes --> RegraRepositorio
    MonitorarEstacoes --> AlertaRepositorio
    MonitorarEstacoes --> "0..1" FonteDePrevisao
    MonitorarEstacoes ..> AvaliadorAlertas : cria por estação
    MonitorarEstacoes --> "*" ObservadorDeAlertas : publica MudancaDeAlerta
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

### Casos de uso de contas e avisos

```mermaid
classDiagram
    direction TB
    class Autenticacao {
      +cadastrar(nome, email, senha) SessaoAberta
      +entrar(email, senha) SessaoAberta
      +usuario_da_sessao(token) Usuario
      +sair(token)
      +limpar_sessoes_expiradas() int
    }
    class SessaoAberta {
      <<ValueObject>>
      +Usuario usuario
      +str token
      +datetime expira_em
    }
    class GerenciarLocaisSalvos {
      +int limite_por_usuario
      +listar(usuario) list~LocalSalvo~
      +obter(usuario, local_id) LocalSalvo
      +criar(usuario, rotulo, latitude, longitude, raio_km, nome_local) LocalSalvo
      +atualizar(usuario, local_id, ...) LocalSalvo
      +remover(usuario, local_id)
      +situacao(local) SituacaoLocal
      +situacoes(locais) list~SituacaoLocal~
    }
    class GerenciarPreferencias {
      +listar(usuario) list~PreferenciaDeNotificacao~
      +configurar(usuario, canal, ativa, severidade_minima) PreferenciaDeNotificacao
    }
    class Descadastrar {
      +conferir(token) CanalNotificacao
      +executar(token) CanalNotificacao
    }
    class AvisarLocaisAfetados {
      +ao_mudar(mudanca)
      +avisar(mudanca) int
    }
    class ObservadorDeAlertas {
      <<Abstract>>
      +ao_mudar(mudanca)*
    }
    ObservadorDeAlertas <|-- AvisarLocaisAfetados
    Autenticacao --> UsuarioRepositorio
    Autenticacao --> CredencialRepositorio
    Autenticacao --> SessaoRepositorio
    Autenticacao --> HasherDeSenha
    Autenticacao ..> SessaoAberta : cria
    GerenciarLocaisSalvos --> LocalSalvoRepositorio
    GerenciarLocaisSalvos --> ConsultarDados : situação no raio
    GerenciarPreferencias --> PreferenciaRepositorio
    Descadastrar --> PreferenciaRepositorio
    Descadastrar --> TokensDeDescadastro
    AvisarLocaisAfetados --> EstacaoRepositorio
    AvisarLocaisAfetados --> LocalSalvoRepositorio
    AvisarLocaisAfetados --> UsuarioRepositorio
    AvisarLocaisAfetados --> PreferenciaRepositorio
    AvisarLocaisAfetados --> NotificacaoRepositorio
    AvisarLocaisAfetados --> "*" CanalDeNotificacao
    AvisarLocaisAfetados ..> LimiteDeAvisos

    class UsuarioRepositorio
    <<Abstract>> UsuarioRepositorio
    class CredencialRepositorio
    <<Abstract>> CredencialRepositorio
    class SessaoRepositorio
    <<Abstract>> SessaoRepositorio
    class HasherDeSenha
    <<Abstract>> HasherDeSenha
    class LocalSalvoRepositorio
    <<Abstract>> LocalSalvoRepositorio
    class PreferenciaRepositorio
    <<Abstract>> PreferenciaRepositorio
    class NotificacaoRepositorio
    <<Abstract>> NotificacaoRepositorio
    class CanalDeNotificacao
    <<Abstract>> CanalDeNotificacao
    class TokensDeDescadastro
    <<Abstract>> TokensDeDescadastro
    class EstacaoRepositorio
    <<Abstract>> EstacaoRepositorio
    class LimiteDeAvisos
    <<Dominio>> LimiteDeAvisos
```

`AvisarLocaisAfetados` recebe cada mudança de alerta, acha os locais salvos que contêm a
estação (`que_contem`), agrupa por dono e envia um `Aviso` por pessoa e canal quando a
preferência permite e o `LimiteDeAvisos` deixa; cada local avisado vira uma
`Notificacao`. `Descadastrar` tem dois passos (`conferir` e `executar`) para que um
antivírus de email que abre o link não descadastre ninguém.

Todos os casos de uso que lidam com tempo recebem um `relogio: Callable[[], datetime]`
no construtor (padrão `agora_utc`); os testes passam um relógio fixo para tornar o
tempo determinístico.

## Erros de aplicação

```mermaid
classDiagram
    direction LR
    Exception <|-- ErroAplicacao
    ErroAplicacao <|-- RecursoNaoEncontrado
    RecursoNaoEncontrado <|-- EstacaoNaoEncontrada
    RecursoNaoEncontrado <|-- MunicipioNaoEncontrado
    RecursoNaoEncontrado <|-- NormalNaoEncontrada
    RecursoNaoEncontrado <|-- UsuarioNaoEncontrado
    RecursoNaoEncontrado <|-- LocalSalvoNaoEncontrado
    ErroAplicacao <|-- EstacaoSemChuva
    ErroAplicacao <|-- LimiteDeLocaisAtingido
    ErroAplicacao <|-- Conflito
    Conflito <|-- EmailJaCadastrado
    Conflito <|-- LeiturasNaoIntegradas
    ErroAplicacao <|-- NaoAutenticado
    NaoAutenticado <|-- CredenciaisInvalidas
    NaoAutenticado <|-- SessaoInvalida
    ErroAplicacao <|-- ContaSuspensa
    ErroAplicacao <|-- TokenInvalido
```

Na API (`app/api/erros.py`), `NaoAutenticado` vira 401, `ContaSuspensa` 403,
`RecursoNaoEncontrado` 404, `Conflito` 409, `LimiteDeLocaisAtingido` 422 e os demais
`ErroAplicacao` (como `EstacaoSemChuva`) 400. `TokenInvalido` (link de descadastro
adulterado) é tratado na própria rota de descadastro, que mostra uma página de erro.
