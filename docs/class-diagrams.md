# Rastreador de Desastres Naturais — opções de diagrama de classes UML

> **Documento histórico.** Estas foram as opções de modelagem discutidas antes da
> implementação. O modelo adotado é outro; os diagramas do código atual estão em
> [`uml/`](uml/README.md).

O repositório ainda é apenas a estrutura inicial da aplicação, então estes diagramas descrevem um modelo de domínio proposto, e não uma implementação existente. Eles assumem que **ANA** é a *Agência Nacional de Águas e Saneamento Básico*. Adaptadores específicos de cada API mantêm o domínio independente da ANA, do OpenStreetMap e de qualquer provedor de dados meteorológicos.

## 1. Domínio principal — sem contas de usuário

Use esta opção quando a primeira versão apenas importa e exibe dados públicos de riscos.

```mermaid
classDiagram
    class EventoDeRisco {
      +UUID id
      +TipoDeRisco tipo
      +String titulo
      +String descricao
      +DateTime iniciadoEm
      +DateTime atualizadoEm
      +Severidade severidade
      +StatusEvento status
    }
    class EventoDeInundacao {
      +Decimal nivelAguaMetros
      +Decimal vazaoRioM3s
      +String nomeRio
    }
    class EventoDeChuva {
      +Decimal precipitacaoMm
      +JanelaDeTempo periodo
    }
    class Localizacao {
      +UUID id
      +Decimal latitude
      +Decimal longitude
      +String nomeLocal
      +String municipio
      +String siglaUF
    }
    class Observacao {
      +UUID id
      +DateTime observadoEm
      +Decimal valor
      +String unidade
      +String metrica
    }
    class FonteDeDados {
      +UUID id
      +String nome
      +String provedor
      +String idRegistroNaFonte
      +String urlFonte
      +DateTime obtidoEm
    }
    class Alerta {
      +UUID id
      +String mensagem
      +Severidade severidade
      +DateTime emitidoEm
      +DateTime expiraEm
      +StatusAlerta status
    }
    class TipoDeRisco {
      <<enumeração>>
      INUNDACAO
      CHUVA_FORTE
      DESLIZAMENTO
      SECA
      OUTRO
    }
    class Severidade {
      <<enumeração>>
      BAIXA
      MODERADA
      ALTA
      EXTREMA
    }
    class StatusEvento {
      <<enumeração>>
      ATIVO
      RESOLVIDO
      DESCONHECIDO
    }
    class StatusAlerta {
      <<enumeração>>
      ATIVO
      EXPIRADO
      CANCELADO
    }

    EventoDeRisco <|-- EventoDeInundacao
    EventoDeRisco <|-- EventoDeChuva
    EventoDeRisco "1" --> "1" Localizacao : ocorre em
    EventoDeRisco "1" o-- "0..*" Observacao : medições
    EventoDeRisco "1" --> "1..*" FonteDeDados : baseado em
    EventoDeRisco "1" --> "0..*" Alerta : pode gerar
```

## 2. Contas de usuário e locais salvos

As pessoas podem criar uma conta para salvar locais e, numa etapa seguinte, receber alertas sobre eles. Os usuários apenas **consultam** os dados: não enviam relatos nem alteram informações. Todos os dados de risco vêm das fontes oficiais importadas. O mapa continua público para quem não tem conta (#200).

`Usuario`, `LocalSalvo` e `Localizacao` estão implementados em `backend/app/dominio/usuario.py` e `backend/app/dominio/local_salvo.py`, com os repositórios `UsuarioRepositorio` e `LocalSalvoRepositorio` (#201). A `Sessao` de login (`backend/app/dominio/sessao.py`) e o hash da senha ficam fora de `Usuario`, com a autenticação (#202; `docs/decisoes.md`, decisão 6). `PreferenciaDeNotificacao` (`backend/app/dominio/preferencia.py`, #208) guarda como a pessoa quer ser avisada. Os avisos (#209) estão em `backend/app/dominio/notificacao.py` e `backend/app/aplicacao/avisos.py`: `MonitorarEstacoes` publica uma `MudancaDeAlerta`, `AvisarLocaisAfetados` a entrega pelos canais e registra uma `Notificacao` por local avisado (`docs/decisoes.md`, decisão 8). O email (#210) será o primeiro canal de verdade. A API dessas classes está em `/me/locais` e `/me/notificacoes` (#203, #208).

```mermaid
classDiagram
    class Usuario {
      +UUID id
      +String nome
      +String email
      +DateTime criadoEm
      +StatusUsuario status
      +ativo() Boolean
      +suspender()
      +reativar()
    }
    class LocalSalvo {
      +UUID id
      +UUID usuarioId
      +String rotulo
      +Decimal raioKm
      +DateTime criadoEm
      +renomear(rotulo)
      +alterarRaio(raioKm)
      +mover(localizacao)
      +contem(coordenada) Boolean
    }
    class PreferenciaDeNotificacao {
      +UUID id
      +Boolean ativa
      +Severidade severidadeMinima
      +CanalNotificacao canal
      +configurar(ativa, severidadeMinima)
      +avisa(severidade) Boolean
    }
    class CanalNotificacao {
      <<enumeração>>
      EMAIL
    }
    class MudancaDeAlerta {
      +TipoMudancaAlerta tipo
      +UUID alertaId
      +int codigoEstacao
      +Severidade severidade
      +Severidade severidadeAnterior
      +DateTime ocorridaEm
      +mereceAviso() Boolean
    }
    class Notificacao {
      +UUID id
      +UUID usuarioId
      +UUID localId
      +UUID alertaId
      +CanalNotificacao canal
      +Severidade severidade
      +DateTime enviadaEm
    }
    class LimiteDeAvisos {
      +Duration intervalo
      +permite(ultima, mudanca, agora) Boolean
    }
    class SituacaoLocal {
      +LocalSalvo local
      +SituacaoEstacao[] estacoes
      +severidade() Severidade
    }
    class Localizacao {
      +UUID id
      +Coordenada coordenada
      +String nomeLocal
    }
    class StatusUsuario {
      <<enumeração>>
      ATIVO
      SUSPENSO
    }
    class Sessao {
      +UUID id
      +UUID usuarioId
      +String tokenHash
      +DateTime criadaEm
      +DateTime expiraEm
      +expirada(agora) Boolean
    }

    Usuario "1" *-- "0..*" LocalSalvo : salva
    Usuario "1" *-- "0..*" Sessao : entra com
    LocalSalvo "*" --> "1" Localizacao : aponta para
    Usuario "1" *-- "0..*" PreferenciaDeNotificacao : configura (uma por canal)
    PreferenciaDeNotificacao --> CanalNotificacao
    SituacaoLocal --> LocalSalvo
    Usuario "1" *-- "0..*" Notificacao : recebe
    Notificacao --> LocalSalvo : sobre
    Notificacao --> CanalNotificacao
    LimiteDeAvisos ..> Notificacao : consulta a última
    LimiteDeAvisos ..> MudancaDeAlerta
    Usuario --> StatusUsuario
```

Regras que o domínio garante:

- O email é guardado normalizado (sem espaços nas pontas, em minúsculas) e é único entre as contas.
- O rótulo de um local tem de 1 a 40 caracteres. O raio vai de mais de 0 até 50 km, e o padrão é 10 km, o mesmo que o frontend usa hoje.
- Cada conta tem no máximo `LOCAIS_POR_USUARIO` locais (padrão 20). Um local de outra conta é tratado como inexistente.
- A situação de um local é a pior entre as estações dentro do raio. Sem estações no raio, ela fica vazia, o que é diferente de "normal".
- Cada conta tem no máximo uma `PreferenciaDeNotificacao` por canal, e ela vale para todos os locais. Contas novas começam com os avisos desligados, e a severidade mínima precisa ser acima de NORMAL.
- Um alerta que abre ou agrava avisa os donos dos locais no raio da estação, uma vez por pessoa e canal, se a preferência estiver ativa e a severidade atingir a mínima. O mesmo alerta não é avisado de novo com a mesma severidade, e cada local recebe no máximo um aviso a cada `AVISO_INTERVALO_HORAS`, salvo se a severidade subir.
- Remover um usuário remove os locais, as sessões, a credencial e as preferências dele. Remover ou mover um local remove a `Localizacao` que nenhum outro local usa.

## 3. Aplicação e integração com APIs externas

Use esta visão de projeto para o backend. O agendador solicita as importações; os adaptadores de cada provedor traduzem os dados externos para o modelo principal. O OpenStreetMap é modelado como provedor de geocodificação e dados de mapa, não como fonte de medições de risco.

```mermaid
classDiagram
    class AgendadorDeImportacao {
      +agendarImportacao(fonte: ProvedorDeDados)
      +executarImportacoesPendentes()
    }
    class ProvedorDeDados {
      <<interface>>
      +buscarEventos(limites, desde) List~RegistroExternoDeRisco~
    }
    class ProvedorAguasAna {
      +buscarEventos(limites, desde)
    }
    class ProvedorMeteorologico {
      +buscarEventos(limites, desde)
    }
    class ProvedorOpenStreetMap {
      +geocodificar(nomeLocal) Localizacao
      +buscarLocal(latitude, longitude) Local
    }
    class RegistroExternoDeRisco {
      +String idExterno
      +String tipo
      +DateTime dataHora
      +Map atributosBrutos
    }
    class MapeadorDeRisco {
      +paraDominio(registro: RegistroExternoDeRisco) EventoDeRisco
    }
    class RepositorioDeRiscos {
      <<interface>>
      +salvar(evento: EventoDeRisco)
      +buscarNaArea(limites) List~EventoDeRisco~
    }
    class RepositorioDeRiscosSql {
      +salvar(evento: EventoDeRisco)
      +buscarNaArea(limites)
    }
    class ServicoDeAlertas {
      +avaliar(evento: EventoDeRisco)
      +criarAlerta(evento: EventoDeRisco) Alerta
    }
    class EventoDeRisco
    class Alerta

    ProvedorDeDados <|.. ProvedorAguasAna
    ProvedorDeDados <|.. ProvedorMeteorologico
    AgendadorDeImportacao --> ProvedorDeDados : invoca
    AgendadorDeImportacao --> MapeadorDeRisco : converte registros
    ProvedorDeDados ..> RegistroExternoDeRisco : retorna
    MapeadorDeRisco ..> RegistroExternoDeRisco : traduz
    MapeadorDeRisco ..> EventoDeRisco : cria
    AgendadorDeImportacao --> RepositorioDeRiscos : persiste
    RepositorioDeRiscos <|.. RepositorioDeRiscosSql
    RepositorioDeRiscosSql --> EventoDeRisco : armazena
    AgendadorDeImportacao --> ServicoDeAlertas : avalia atualizações
    ServicoDeAlertas --> Alerta : cria
    ProvedorOpenStreetMap ..> Localizacao : resolve locais
```

## Ponto de partida sugerido

Para uma primeira entrega de diagrama de classes, combine o diagrama 1 com as fronteiras de integração do diagrama 3 e o diagrama 2 de contas de usuário. Mantenha `EventoDeRisco` genérico e crie subclasses apenas para riscos com dados realmente diferentes; leituras de chuva, por exemplo, podem ser observações em vez de eventos independentes, dependendo da API.

### Notas de modelagem

- Guarde o provedor e o identificador do registro no provedor para os dados importados, de modo que os registros possam ser rastreados e não sejam duplicados.
- Guarde as datas e horas em um fuso horário consistente (normalmente UTC) e mantenha também a data/hora informada pela fonte.
- Trate a severidade como uma classificação normalizada da aplicação; mantenha os valores originais do provedor no registro importado ou na observação quando necessário.
- Para os dados da ANA, confirme quais conjuntos de dados e campos estão disponíveis antes de fixar `nivelAguaMetros`, `vazaoRioM3s` ou a frequência de atualização como requisitos.
