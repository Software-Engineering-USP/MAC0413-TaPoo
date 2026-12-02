# Relatório de conceitos de POO e padrões de projeto

Este documento descreve decisões que já aparecem no backend do projeto. Os exemplos são
trechos reduzidos do código atual; os caminhos indicam onde consultar a implementação
completa.

## Conceitos de programação orientada a objetos

### Abstração

Uma abstração define o que um objeto oferece sem exigir que quem o usa conheça seus
detalhes. `RegraAlerta` descreve as operações que toda regra de alerta precisa fornecer:

```python
class RegraAlerta(ABC):
    @property
    @abstractmethod
    def grandeza(self) -> Grandeza: ...

    @abstractmethod
    def avaliar(self, entrada: SerieTemporal | ContextoAvaliacao) -> Severidade: ...

    @abstractmethod
    def descrever(
        self, severidade: Severidade, entrada: SerieTemporal | ContextoAvaliacao
    ) -> str: ...

    @abstractmethod
    def limites(self) -> LimitesClassificacao: ...
```

O avaliador trabalha com esse contrato; não precisa conhecer os cálculos específicos de
cota, de chuva observada ou de chuva prevista. `ContextoAvaliacao` reúne as séries da
estação por grandeza e as previsões de chuva, para que uma regra que não usa série
observada receba o que precisa pelo mesmo método. A definição está em `backend/app/dominio/alerta.py`.

### Interfaces e portas

As portas em `backend/app/aplicacao/portas.py` são contratos abstratos. Por exemplo,
`EstacaoRepositorio` descreve como salvar, buscar e listar estações, sem escolher banco
de dados. `EstacaoRepositorioMemoria` e `EstacaoRepositorioSql` implementam esse contrato
em `backend/app/infra/memoria/repositorios.py` e
`backend/app/infra/persistencia/repositorios_sql.py`. A inversão de dependência que
resulta dessa separação é explicada na seção de SOLID abaixo.

### Encapsulamento e invariantes

`SerieTemporal` centraliza as regras para adicionar medições: a estação e a grandeza da
medição precisam corresponder à série, e os elementos permanecem ordenados por data.

```python
def adicionar(self, medicao: Medicao) -> None:
    if medicao.codigo_estacao != self.codigo_estacao:
        raise DadoInvalido("medição pertence a outra estação")
    if medicao.grandeza() != self.grandeza:
        raise DadoInvalido(f"série de {self.grandeza} não aceita {medicao.grandeza()}")
    insort(self.medicoes, medicao, key=lambda m: m.data_hora_utc)
```

O método protege os invariantes no caminho normal de atualização. A lista `medicoes`,
porém, é pública; portanto, a classe não impede que um chamador a altere diretamente.
Esse é um limite real do encapsulamento atual e uma possível melhoria futura. Código em
`backend/app/dominio/medicao.py`.

### Herança e polimorfismo

`Medicao` define dados e comportamento comuns. `MedicaoChuva`, `MedicaoNivel` e
`MedicaoVazao` especializam a grandeza e, quando necessário, as validações:

```python
class MedicaoChuva(Medicao):
    def __post_init__(self) -> None:
        super().__post_init__()
        if self.valor < 0:
            raise DadoInvalido("chuva não pode ser negativa")

    def grandeza(self) -> Grandeza:
        return Grandeza.CHUVA
```

O polimorfismo aparece quando o restante do sistema chama `grandeza()` através de uma
referência do tipo `Medicao`: cada subtipo responde de acordo com sua grandeza. As
validações de chuva e vazão negativas lançam `DadoInvalido`. A implementação está em
`backend/app/dominio/medicao.py`.

As regras de alerta seguem a mesma ideia (ver Strategy): `RegraChuvaPeloClima` herda de
`RegraChuvaAcumulada` toda a avaliação e só sobrescreve `limites()`, para a descrição
dizer que os limites são genéricos e de qual normal do INMET vieram.

### Composição

`Container`, em `backend/app/api/dependencias.py`, reúne os serviços usados pela API.
`montar_container` seleciona a fonte, chama `criar_repositorios()` e injeta as portas nos
serviços. O serviço de consulta, por exemplo, recebe repositórios em vez de criá-los por
conta própria. Isso mantém a montagem em um lugar conhecido e facilita trocar
implementações nos testes.

### Imutabilidade

`Coordenada`, `Periodo` e `Municipio` são objetos de valor imutáveis (`frozen=True`).
Depois de validados, seus valores não podem ser alterados acidentalmente. Isso ajuda a
manter estáveis operações como distância geográfica e validação de intervalos.
`Municipio` também define igualdade e hash pela UF e pelo nome normalizado (sem acentos,
caixa ou espaços repetidos), então pode ser usado como chave de dicionário e comparado
sem repetir a normalização em cada consulta. Consulte `backend/app/dominio/geografia.py`,
`backend/app/dominio/periodo.py` e `backend/app/dominio/municipio.py`.

### Exceções nomeadas e tradução na API

O domínio define exceções que nomeiam as falhas sem acoplá-las a HTTP. `DadoInvalido`
representa uma invariante violada e também herda de `ValueError`, preservando
compatibilidade com código que captura esse tipo. `FonteIndisponivel` representa falhas
de qualquer fonte externa; `ErroFonteAna` especializa esse contrato para o adaptador da
ANA:

```text
ErroDominio
├── DadoInvalido (também é ValueError)
└── FonteIndisponivel
    └── ErroFonteAna
```

A aplicação tem outra hierarquia, para recursos que não foram encontrados:

```text
ErroAplicacao
├── RecursoNaoEncontrado
│   ├── EstacaoNaoEncontrada, MunicipioNaoEncontrado, NormalNaoEncontrada
│   └── UsuarioNaoEncontrado, LocalSalvoNaoEncontrado
├── NaoAutenticado
│   ├── CredenciaisInvalidas
│   └── SessaoInvalida
├── Conflito
│   └── EmailJaCadastrado
├── ContaSuspensa
├── LimiteDeLocaisAtingido
├── EstacaoSemChuva
└── TokenInvalido
```

Em `backend/app/api/erros.py`, `registrar_handlers` traduz as exceções-base sem conhecer
as classes concretas dos adaptadores. O `main.py` chama essa função ao criar a API.
Isso faz com que qualquer fonte que lance `FonteIndisponivel` receba o mesmo tratamento;
`ErroFonteAna` resulta em 503 e inclui o cabeçalho `Retry-After`.

| Exceção tratada | Resposta HTTP |
|---|---|
| `NaoAutenticado` | 401 e `WWW-Authenticate: Bearer` |
| `ContaSuspensa` | 403 |
| `RecursoNaoEncontrado` | 404 (um local de outra conta também responde 404) |
| `Conflito` | 409 |
| `ErroAplicacao` (demais erros) | 400 |
| `DadoInvalido`, `LimiteDeLocaisAtingido` e `RequestValidationError` | 422 |
| `FonteIndisponivel` | 503 e `Retry-After: 60` |

As classes estão em `backend/app/dominio/erros.py`, `backend/app/aplicacao/erros.py` e
`backend/app/infra/fontes/ana.py`; o registro central fica em
`backend/app/api/erros.py`.

### Onde os conceitos não foram aplicados de propósito

| Conceito | Onde não foi aplicado | Por quê |
|---|---|---|
| Herança | `Estacao` não tem subclasses por tipo; usa `TipoEstacao` (ver a seção seguinte). | O tipo e a telemetria variam de forma independente, e as subclasses quase não teriam comportamento próprio. |
| Herança | `Alerta` não tem subclasses por severidade; `Severidade` é um enum ordenável. | O alerta muda de severidade ao longo do tempo (`escalar`); com subclasses, o objeto teria de ser trocado a cada mudança. |
| Encapsulamento | `SerieTemporal.medicoes` é uma lista pública. | Simplifica a leitura pelos repositórios e esquemas; a escrita normal passa por `adicionar`. É um limite conhecido, citado acima. |
| Associação por referência | `LocalSalvo`, `Sessao`, `PreferenciaDeNotificacao` e `Notificacao` guardam `usuario_id`, não o objeto `Usuario`. | Espelha o banco e evita carregar a conta inteira (e o grafo de objetos) para cada local; quem precisa do usuário o busca no repositório. |
| Polimorfismo | A severidade mínima de aviso é um campo de `PreferenciaDeNotificacao`, não uma estratégia. | Só existe um critério (comparar severidades); uma hierarquia não traria ganho. |
| Classes e herança no frontend | O frontend só define uma classe (`ApiError extends Error`, em `src/api/erros.js`); o resto são funções, componentes e hooks React. | É o estilo idiomático do React; a separação vem de módulos (`src/api/cliente.js` como único ponto de acesso à API) e a reutilização, de hooks. |

## Decisão de modelagem: `Estacao` e `TipoEstacao`

Hoje, `Estacao` é uma única entidade e registra seu tipo com `TipoEstacao`. O método
`mede` consulta o tipo e considera também se a estação é telemétrica:

```python
_GRANDEZAS_POR_TIPO = {
    TipoEstacao.PLUVIOMETRICA: frozenset({Grandeza.CHUVA}),
    TipoEstacao.FLUVIOMETRICA: frozenset({Grandeza.NIVEL, Grandeza.VAZAO}),
}

def mede(self, grandeza: Grandeza) -> bool:
    grandezas = _GRANDEZAS_POR_TIPO[self.tipo]
    if self.telemetrica:
        grandezas = grandezas | {Grandeza.CHUVA}
    return grandeza in grandezas
```

O código real está em `backend/app/dominio/estacao.py`. O município e a UF formam o
value object `Municipio`, guardado no campo `Estacao.municipio`; `Estacao.uf` é uma
property que lê `municipio.uf`. Essa composição entrou na
[PR #160](https://github.com/Software-Engineering-USP/MAC0413-TaPoo/pull/160), e o
motivo está registrado em `docs/decisoes.md` (seção 2). O contrato da API e as colunas do
banco continuam expondo `uf` e `municipio` como texto.

### Por que manter uma entidade com enum agora

- As estações compartilham os mesmos dados principais: código, nome, coordenadas,
  município (com a UF) e estado operacional.
- O comportamento específico atual é pequeno e cabe na regra `mede`.
- A ANA fornece um tipo categórico no inventário; armazená-lo como enum preserva essa
  informação sem criar subclasses que, por enquanto, quase não teriam comportamento
  próprio.
- A telemetria altera as grandezas medidas de forma independente do tipo. Subclasses
  como `EstacaoFluviometricaTelemetrica` e
  `EstacaoFluviometricaConvencional` começariam a combinar dimensões diferentes e
  poderiam multiplicar as classes necessárias.

### O que se perderia com subclasses

Subclasses poderiam tornar diferenças de comportamento explícitas e evitar uma tabela
de decisão caso cada tipo passasse a ter validações e operações próprias. No estado
atual, porém, elas aumentariam a hierarquia sem remover a variação independente da
telemetria. Herança seria mais útil se os tipos tivessem contratos e comportamentos
realmente distintos, não apenas nomes diferentes.

### Quando rever a decisão

Se novas fontes trouxerem capacidades que não correspondam ao enum atual, ou se cada
tipo passar a ter regras próprias extensas, a entidade pode evoluir para composição,
por exemplo, com capacidades ou sensores associados à estação. Isso permitiria
representar combinações sem criar uma subclasse para cada combinação. Essa evolução
deve ser motivada por requisitos concretos; hoje a combinação de `TipoEstacao`,
`telemetrica` e `mede` é mais simples.

## Catálogo de padrões presentes no código

Resumo no modelo pedido pelo enunciado (seção 2.5.2). Cada padrão tem, abaixo, uma
ficha com onde ele fica no código e um trecho real.

| Padrão | Problema no projeto | Alternativa considerada | Trade-off da escolha |
|---|---|---|---|
| Strategy | Classificar a situação de uma estação por critérios diferentes (cota do rio, chuva acumulada, chuva prevista, chuva pelo clima local) e combinar os resultados. | Um avaliador único com `if`/`elif` por tipo de regra. | Uma regra nova é uma classe nova, sem mexer no avaliador; em troca, há mais classes, e a regra de previsão obrigou o contrato a ganhar `ContextoAvaliacao` e `usa_serie`. |
| Repository | Casos de uso precisam salvar e consultar estações, medições, alertas, contas e locais sem depender de um banco. | Serviços acessando dicionários em memória ou o SQLAlchemy direto. | Memória nos testes e SQL em produção pelo mesmo contrato, verificado por testes de contrato; cada operação nova precisa ser implementada nos dois lados. |
| Adapter | A ANA, o Cemaden, o Open-Meteo, o SMTP e o HMAC têm formatos e erros próprios. | Converter o JSON da ANA nas rotas ou nos casos de uso. | O formato externo fica num só arquivo e o resto vê objetos de domínio; o adaptador precisa acompanhar mudanças da API externa, que não tipa `items`. |
| Injeção de dependências + Composition Root | Escolher fonte, repositórios, canais e hasher pela configuração e entregá-los aos serviços e rotas. | Cada serviço criar suas dependências, ou um Singleton global. | Testes montam um container com fakes e um relógio fixo; o módulo de composição conhece todas as classes concretas e cresce com o sistema. |
| Factory (funções de fábrica) | Montar regras de alerta a partir de JSON, e escolher fonte e repositórios pela configuração. | Uma hierarquia de fábricas abstratas, ou construir regras no ponto de uso. | Funções simples resolvem os dois perfis atuais (simulado e ANA); se surgissem muitos perfis, uma fábrica explícita seria mais clara. |
| Observer | Avisar donos de locais salvos quando um alerta abre ou se agrava, sem que o monitoramento conheça usuários e canais. | Chamar o serviço de avisos direto do monitoramento, ou uma fila/barramento de eventos. | Um observador novo entra sem mudar o monitoramento, e a falha de um não derruba a coleta; a entrega é síncrona, então um canal lento atrasa o ciclo. |
| Composite | O inventário vem da ANA, mas as leituras de parte das estações (as do Cemaden) vêm de outra API; coleta, chuva do mês e rotas não deveriam saber disso. | Um `if provedor == ...` na coleta, na chuva do mês e na API. | `FonteRoteada` implementa a mesma porta e delega cada busca à fonte do provedor da estação, então nada a montante mudou; em troca, cada busca de leituras lê a estação no repositório mais uma vez. |
| Decorator | Dar uma regra de chuva às estações sem regra própria, sem mudar o monitoramento, a consulta e a API, e sem que ela se sobreponha a uma regra cadastrada. | Gravar uma regra genérica por estação no arquivo de regras, ou um `if` no monitoramento. | `RegrasComPadraoDeChuva` embrulha o `RegraRepositorio` e acrescenta a `RegraChuvaPeloClima` só quando falta regra de chuva; os consumidores não percebem a diferença, mas a regra genérica não aparece no arquivo de regras e precisa de cache por mês para não procurar a normal a cada avaliação. |

### Strategy — regras de alerta

| Ficha | Descrição |
|---|---|
| Problema | Avaliar situações hidrológicas por critérios que variam: cota, chuva acumulada observada e chuva prevista. |
| Contrato | `RegraAlerta`, com `grandeza`, `avaliar`, `descrever` e `limites`. |
| Implementações | `RegraCotaReferencia` (nível do rio contra as cotas de referência), `RegraChuvaAcumulada` (chuva medida pela estação numa janela), `RegraChuvaPeloClima` (subclasse de `RegraChuvaAcumulada` com janela de 24 h e limites tirados da normal climatológica do INMET mais próxima; só sobrescreve `limites()` para dizer de onde eles vieram) e `RegraChuvaPrevisao` (chuva prevista para a coordenada da estação numa janela; não usa série observada, por isso sobrescreve `usa_serie` e `possui_dados`). |
| Alternativas | Um único avaliador com condicionais para cada tipo de regra. |
| Trade-off | Novas regras podem ser adicionadas sem concentrar todas as condições em um método; há mais classes e a ordem de composição das regras ainda precisa ser configurada. |
| Onde fica | `backend/app/dominio/alerta.py` e `backend/app/dominio/regra_chuva_clima.py`. |

O avaliador só conhece o contrato. Trecho de `AvaliadorAlertas.avaliar_regras`:

```python
for regra in self.regras:
    if not regra.possui_dados(contexto):
        # A previsão é complementar: sem ela, as regras observadas ainda decidem.
        if regra.usa_serie:
            sem_dados += 1
        continue
    severidade = regra.avaliar(contexto)
    if severidade > Severidade.NORMAL:
        fatores.append(
            FatorAvaliacao(
                regra.descrever(severidade, contexto),
                severidade,
                regra.codigo_estacao,
                regra.medicao_gatilho(contexto),
            )
        )
return AvaliacaoDeSituacao(tuple(fatores), regras_sem_dados=sem_dados)
```

A subida rápida ainda não é uma regra de alerta implementada. `SerieTemporal.variacao`,
em `backend/app/dominio/medicao.py`, fornece uma operação que poderia ser usada por uma
futura estratégia desse tipo.

### Repository — acesso a dados

| Ficha | Descrição |
|---|---|
| Problema | Separar os casos de uso dos detalhes de armazenar e consultar estações, medições e alertas. |
| Contratos | `EstacaoRepositorio`, `MedicaoRepositorio`, `AlertaRepositorio`, `RegraRepositorio`, e, para as contas, `UsuarioRepositorio`, `CredencialRepositorio`, `SessaoRepositorio`, `LocalSalvoRepositorio`, `PreferenciaRepositorio` e `NotificacaoRepositorio`. |
| Implementações atuais | Repositórios em memória (`backend/app/infra/memoria/repositorios.py`) e SQL (`backend/app/infra/persistencia/repositorios_sql.py`). |
| Alternativas | Acessar diretamente estruturas em memória nos serviços ou acoplar os serviços a um banco específico. |
| Trade-off | A porta facilita substituição e testes, mas precisa permanecer alinhada às operações que os casos de uso realmente precisam. |
| Onde fica | Contratos em `backend/app/aplicacao/portas.py`; implementações em `backend/app/infra/memoria/repositorios.py` e `backend/app/infra/persistencia/repositorios_sql.py`. |

A versão SQL de todos os repositórios é montada num só lugar (`dependencias.py`):

```python
def repositorios_sql(banco: BancoDeDados, regras: Iterable[RegraAlerta] = ()) -> Repositorios:
    """Repositórios SQL sobre `banco`, aplicando antes as migrações pendentes."""
    banco.migrar()
    return Repositorios(
        EstacaoRepositorioSql(banco),
        MedicaoRepositorioSql(banco),
        AlertaRepositorioSql(banco),
        RegraRepositorioMemoria(regras),
        UsuarioRepositorioSql(banco),
        LocalSalvoRepositorioSql(banco),
        ...
    )
```

`criar_repositorios()` escolhe a implementação por `REPO=memoria|sql`. Os serviços usam
a mesma porta nos dois casos. Com `REPO=sql`, estações, medições e alertas usam SQL; as
regras de alerta usam `RegraRepositorioMemoria`. Elas vêm da fonte em uso
(`regras_iniciais()`): a `FonteSimulada` traz as do cenário JSON, e a `FonteAna` não
traz nenhuma. `REGRAS_ARQUIVO`, quando definido, substitui as regras da fonte, por
exemplo pelas cotas das estações-piloto reais. Com fonte real, esse repositório ainda é
embrulhado por `RegrasComPadraoDeChuva` (ver Decorator, abaixo). O contrato comum é exercitado contra memória, SQLite e, quando
`TEST_DATABASE_URL` está definida, PostgreSQL em
`backend/tests/infra/test_repositorios_contrato.py`.

### Adapter — fontes hidrológicas

| Ficha | Descrição |
|---|---|
| Problema | Converter APIs e dados externos para as entidades e medições do domínio. |
| Contrato | `FonteDadosHidrologicos`. |
| Implementações | `FonteAna` adapta o HidroWeb; `FonteCemaden` adapta a API do PED do Cemaden (texto separado por `;`, token de 4 h, limite de 12 requisições por minuto) para buscar a chuva das estações do Cemaden; `FonteSimulada` carrega o cenário fictício de JSON usando o mesmo contrato. `FonteFake` continua como alias compatível. |
| Alternativas | Fazer cada serviço entender os formatos da ANA ou espalhar conversões pelas rotas. |
| Trade-off | O restante do sistema recebe modelos próprios e pode usar outra fonte; o adaptador precisa acompanhar mudanças no formato externo. |
| Onde fica | Porta em `backend/app/aplicacao/portas.py`; adaptadores em `backend/app/infra/fontes/`. |

A conversão do inventário da ANA para o domínio fica em `FonteAna._mapear_estacao`
(trecho reduzido):

```python
tipo_texto = str(item.get("Tipo_Estacao", "")).casefold()
if "fluvi" in tipo_texto:
    tipo = TipoEstacao.FLUVIOMETRICA
elif "pluv" in tipo_texto:
    tipo = TipoEstacao.PLUVIOMETRICA
else:
    raise DadoInvalido("tipo de estação desconhecido")
codigo = int(item["codigoestacao"])
latitude, longitude = float(item["Latitude"]), float(item["Longitude"])
return Estacao(
    codigo=codigo,
    nome=str(item.get("Estacao_Nome") or f"Estação {codigo}").strip(),
    tipo=tipo,
    coordenada=Coordenada(latitude, longitude),
    municipio=Municipio(
        str(item.get("Municipio_Nome") or "Não informado"),
        str(item.get("UF_Estacao") or uf_padrao),
    ),
    ...
)
```

O mesmo padrão aparece nos avisos: `CanalEmail` adapta a porta `CanalDeNotificacao`
ao SMTP (`backend/app/infra/notificacao/email.py`), e `TokensDeDescadastroHmac`
adapta `TokensDeDescadastro` ao HMAC da biblioteca padrão. O serviço de avisos não sabe
que existe SMTP, e o `CanalDeLog` ocupa o lugar do email quando ele não está
configurado (`docs/decisoes.md`, decisão 9).

### Injeção de dependências e Composition Root

| Ficha | Descrição |
|---|---|
| Problema | Decidir em um lugar quais implementações concretas compõem a aplicação e entregar cada dependência ao serviço que precisa dela. |
| Mecanismo | `criar_fonte()` seleciona `FonteAna` ou `FonteSimulada` pela variável `FONTE`; `montar_container` chama `criar_repositorios()` e injeta as portas nos serviços. FastAPI entrega os serviços às rotas por dependências. |
| Alternativas | Instanciar dependências dentro de cada rota ou serviço. |
| Trade-off | A composição explícita facilita testes e substituição; o arquivo de composição conhece as implementações concretas e precisa ser atualizado quando a configuração muda. |
| Onde fica | `backend/app/api/dependencias.py` e `backend/app/main.py`. |

As rotas autenticadas recebem o usuário pronto, sem saber como a sessão é validada:

```python
def usuario_atual(
    token: Annotated[str, Depends(token_atual)],
    autenticacao: Annotated[Autenticacao, Depends(get_autenticacao)],
) -> Usuario:
    """Dono da sessão do token: 401 sem sessão válida, 403 se a conta está suspensa."""
    return autenticacao.usuario_da_sessao(token)
```

### Factory — construção de regras de exemplo

`regras_de_exemplo()` em `backend/app/infra/fontes/simulada.py` lê um arquivo JSON de
regras (o cenário de demonstração ou o de `REGRAS_ARQUIVO`) e o converte em objetos de
domínio. `regras_configuradas()`, em `dependencias.py`, escolhe entre esse arquivo e
as regras da fonte.
`criar_repositorios()` centraliza a escolha entre memória e SQL; `criar_fonte()` faz
a seleção da fonte pela configuração, sem uma classe de fábrica separada:

```python
if var == "ana":
    if credencial is None:
        raise RuntimeError("FONTE=ana exige ANA_IDENTIFICADOR e ANA_SENHA.")
    return FonteAna(*credencial, base_url=base_url_ana(), timeout=timeout_ana())
if var in ("fake", "simulada"):
    return FonteSimulada(relogio(), arquivo=arquivo_cenario_simulado() or ARQUIVO_CENARIO)
```

| Ficha | Descrição |
|---|---|
| Problema | Criar um conjunto coerente de regras de demonstração sem repetir sua construção. |
| Alternativas | Construir cada regra no ponto de uso ou criar uma fábrica extensível para vários perfis de configuração. |
| Trade-off | A função é simples e suficiente para os dados de exemplo; se surgirem múltiplos perfis configuráveis, uma fábrica explícita poderá ser mais adequada. |
| Onde fica | Dados em `backend/app/infra/fontes/dados/cenario-demo.json`; carregamento em `backend/app/infra/fontes/simulada.py`; composição em `backend/app/api/dependencias.py`. |

### Observer — avisos de alerta para locais salvos

Antes das contas, o Observer constava entre os padrões não adotados: `ColetarMedicoes`
chamava `MonitorarEstacoes` por um único caminho síncrono, e uma lista de observadores
só traria registro, despacho e tratamento de falhas. Com os locais salvos (#200), uma
mudança de alerta passou a ter interessados fora do monitoramento: quem tem um local
perto da estação, avisado por email (#210) e, no futuro, por outros canais.

| Ficha | Descrição |
|---|---|
| Problema | Avisar os donos dos locais afetados quando um alerta abre ou agrava, sem que o monitoramento conheça usuários, preferências ou canais. |
| Sujeito | `MonitorarEstacoes`: depois de salvar o alerta, publica uma `MudancaDeAlerta` (aberto, agravado ou encerrado) para cada `ObservadorDeAlertas`. |
| Observador | `AvisarLocaisAfetados`, que acha os locais no raio, filtra pela preferência e pelo `LimiteDeAvisos` e entrega por cada `CanalDeNotificacao`. |
| Alternativas | Chamar o serviço de avisos direto de `MonitorarEstacoes`, ou um barramento de eventos com fila. |
| Trade-off | O monitoramento só conhece a interface do observador, e um observador novo (um painel, um webhook) entra sem mudar o monitoramento. A entrega continua síncrona, dentro do ciclo de coleta: cada observador é isolado com `try/except` para que uma falha não derrube a coleta, e um canal lento atrasa o ciclo. Uma fila só valeria a pena com muitos avisos por ciclo. |
| Onde fica | Evento em `backend/app/dominio/notificacao.py`; portas em `backend/app/aplicacao/portas.py`; sujeito em `backend/app/aplicacao/monitoramento.py`; observador em `backend/app/aplicacao/avisos.py`. |

O sujeito publica sem conhecer os observadores (`MonitorarEstacoes`):

```python
resultado = AvaliadorAlertas(regras).avaliar(series, ativo, agora, previsoes)
if resultado is not None:
    self._alertas.salvar(resultado)
    mudanca = MudancaDeAlerta.entre(anterior, resultado, agora)
    if mudanca is not None:
        self._publicar(mudanca)

def _publicar(self, mudanca: MudancaDeAlerta) -> None:
    for observador in self._observadores:
        try:
            observador.ao_mudar(mudanca)
        except Exception:
            logger.exception("%s falhou ao tratar a mudança do alerta %s", ...)
```

A `MudancaDeAlerta` é um retrato imutável do alerta no momento da mudança. O avaliador
altera o alerta ativo no lugar, então `MonitorarEstacoes` lê a severidade anterior antes
de avaliar. A decisão 8 de `docs/decisoes.md` descreve o limite de frequência dos avisos.

### Composite — leituras pela fonte do provedor

| Ficha | Descrição |
|---|---|
| Problema | O inventário de estações vem da ANA, que também lista as estações do Cemaden, mas não publica as leituras delas. Cada estação precisa ter as leituras buscadas na fonte certa. |
| Contrato | `FonteDadosHidrologicos`, a mesma porta das fontes simples. |
| Implementação | `FonteRoteada` recebe a fonte do inventário, um dicionário `ProvedorLeituras` → fonte e o repositório de estações. Inventário vai para a fonte do inventário; leituras, para a fonte do `provedor_leituras` da estação. Provedor sem fonte lança `LeiturasNaoIntegradas` (HTTP 409). |
| Alternativas | Condicionais por provedor na coleta, na chuva do mês e nas rotas. |
| Trade-off | Coleta, chuva do mês e API não mudaram quando o Cemaden entrou, e a roteada é testada com fontes falsas; cada busca lê a estação no repositório mais uma vez. |
| Onde fica | `backend/app/aplicacao/fonte_roteada.py`; o dicionário é montado em `fontes_de_leituras()` (`api/dependencias.py`). Decisões 10 a 12 de `docs/decisoes.md`. |

Trecho de `FonteRoteada`:

```python
def buscar_medicoes(self, codigo, periodo, alteradas_desde=None):
    return self.fonte_das_leituras(codigo).buscar_medicoes(codigo, periodo, alteradas_desde)

def fonte_das_leituras(self, codigo):
    estacao = self._estacoes.por_codigo(codigo)
    if estacao is None:
        raise EstacaoNaoEncontrada(codigo)
    provedor = estacao.provedor_leituras
    if provedor is None:
        return self._inventario
    ...
```

É um Composite no sentido de que um objeto da porta é composto por outros objetos da
mesma porta e o cliente não distingue um do outro. Ela também tem algo de Proxy, porque
só encaminha as chamadas; o nome do padrão importa menos que o efeito: incluir um
provedor novo é escrever uma fonte e acrescentar uma entrada em `fontes_de_leituras()`.

### Decorator — regra genérica de chuva

| Ficha | Descrição |
|---|---|
| Problema | Só as estações com regra cadastrada geravam alerta, e só as oito estações-piloto têm regras (de cota). Os pluviômetros, inclusive todos os do Cemaden, nunca geravam alerta de chuva forte. |
| Contrato | `RegraRepositorio.da_estacao(codigo)`. |
| Implementação | `RegrasComPadraoDeChuva` embrulha o repositório de regras: devolve as regras cadastradas e, se a estação é telemétrica, mede chuva e não tem regra de chuva acumulada ativa, acrescenta uma `RegraChuvaPeloClima` com a normal da estação do INMET mais próxima, guardada por estação e mês. |
| Alternativas | Gravar uma regra genérica por estação no arquivo de regras (milhares de entradas, e todas erradas quando o mês muda), ou um `if` no monitoramento. |
| Trade-off | Monitoramento, consulta e API não mudaram, e uma regra cadastrada continua prevalecendo; a regra genérica só existe em memória, e os limites são uma heurística do projeto, não um critério oficial. |
| Onde fica | `backend/app/aplicacao/regras_padrao.py`; ligado em `montar_container` só quando a fonte é real. Decisão 13 de `docs/decisoes.md`. |

Trecho de `RegrasComPadraoDeChuva.da_estacao`:

```python
def da_estacao(self, codigo: int) -> list[RegraAlerta]:
    regras = self._regras.da_estacao(codigo)
    if any(isinstance(regra, RegraChuvaAcumulada) and regra.ativa for regra in regras):
        return regras
    padrao = self.padrao_da_estacao(codigo)
    return [*regras, padrao] if padrao is not None else regras
```

## Princípios de projeto e boas práticas

Resumo das práticas e de onde cada uma está no código (seção 2.5.1 do enunciado). As
subseções seguintes detalham as principais.

| Prática | Onde está aplicada |
|---|---|
| Separação em camadas, dependências apontando para dentro | `backend/app/dominio` não importa `aplicacao`, `infra` nem `api`; `aplicacao` não importa `infra` nem `api`; FastAPI só aparece em `backend/app/api`. |
| Responsabilidade única e alta coesão | Um caso de uso por classe em `backend/app/aplicacao/` (`ColetarMedicoes`, `Autenticacao`, `GerenciarLocaisSalvos`, `AvisarLocaisAfetados`); o formato da ANA só em `infra/fontes/ana.py`; rotas finas em `api/routers/`. |
| Aberto/fechado | Regras de alerta novas implementam `RegraAlerta` sem mudar `AvaliadorAlertas` (`dominio/alerta.py`); observadores novos implementam `ObservadorDeAlertas` sem mudar `MonitorarEstacoes`. |
| Substituição de Liskov | Subclasses de `Medicao` usadas como `Medicao` em `SerieTemporal` (`dominio/medicao.py`); repositórios em memória e SQL passam pelos mesmos testes de contrato (`tests/infra/test_repositorios_contrato.py`). |
| Segregação de interfaces | Portas pequenas por papel em `aplicacao/portas.py`; o hash da senha tem porta própria (`CredencialRepositorio`), separada de `UsuarioRepositorio`. |
| Inversão de dependência e baixo acoplamento | Casos de uso recebem portas no construtor; `montar_container` (`api/dependencias.py`) escolhe as implementações. |
| Invariantes no próprio objeto | `Periodo`, `Coordenada`, `SerieTemporal.adicionar`, `LocalSalvo.alterar_raio`, `PreferenciaDeNotificacao.configurar` lançam `DadoInvalido`; datas exigem UTC (`dominio/tempo.py::exigir_utc`). |
| Tratamento de erros nas bordas | Exceções nomeadas no domínio e na aplicação, traduzidas para HTTP só em `api/erros.py`; `FonteAna` converte erros de rede em `ErroFonteAna`; no frontend, `src/api/cliente.js` converte respostas em `ApiError` e trata o 401 num só lugar. |
| Validação de entrada na borda | Esquemas Pydantic em `api/schemas.py` (tamanho do rótulo, raio, coordenadas, senha). |
| Nomenclatura consistente | Domínio em português e com os termos do problema (`Estacao`, `RegraCotaReferencia`, `MudancaDeAlerta`); métodos com verbos (`salvar_varias`, `avaliar`, `ao_mudar`). No frontend, componentes React em inglês (`MapView`, `AccountDialog`) e hooks e funções de dados em português (`useSessao`, `listarEstacoes`). |
| Tempo injetável | Casos de uso recebem `relogio: Callable[[], datetime]`; os testes usam um relógio fixo. |
| Configuração e segredos fora do código | Variáveis lidas em `backend/app/configuracao.py`; `.env` não é versionado e `.env.example` lista as opções. |
| Segurança das credenciais | Senha com argon2id (`infra/seguranca/argon2.py`), token de sessão guardado só como SHA-256 (`Sessao.token_hash`), link de descadastro assinado com HMAC (`infra/seguranca/tokens.py`). |

### Responsabilidade única e coesão

As classes de aplicação concentram um caso de uso. `ColetarMedicoes` coordena buscar,
salvar e monitorar medições; `ConsultarDados` reúne operações de consulta. A conversão
do formato da ANA fica no adaptador `FonteAna`, e as rotas HTTP ficam em
`backend/app/api/routers/`. Essa divisão mantém responsabilidades relacionadas juntas
e reduz a necessidade de uma única classe conhecer todo o sistema.

Isso não significa que cada classe deva ter somente um método. O critério é se as
operações mudam pelas mesmas razões: por exemplo, alterações no protocolo da ANA devem
ficar no adaptador, sem exigir mudanças em `ConsultarDados`.

### Aberto para extensão e fechado para modificação

`AvaliadorAlertas` trabalha com objetos `RegraAlerta`. Uma nova regra pode implementar
esse contrato sem transformar o avaliador numa sequência de condicionais por tipo. As
estratégias atuais são `RegraCotaReferencia`, `RegraChuvaAcumulada`,
`RegraChuvaPeloClima` e `RegraChuvaPrevisao`. Esta última mostra o limite do princípio: ela usa previsões em vez
de uma série observada, e para isso o contrato ganhou `ContextoAvaliacao` e o gancho
`usa_serie`. Uma estratégia de subida rápida seria outra extensão possível, mas ainda
não existe no código.

As duas últimas integrações seguiram o princípio pelo lado da composição: o Cemaden
entrou como mais uma fonte atrás da `FonteRoteada` (Composite), e a regra genérica de
chuva como um Decorator do repositório de regras. Em nenhum dos dois casos a coleta, o
monitoramento ou a consulta mudaram.

O princípio não exige evitar toda mudança em código existente. Se a nova regra exigir
uma nova grandeza ou uma nova forma de obter dados, os contratos e os casos de uso
relacionados também podem precisar evoluir.

### Substituição de Liskov

As subclasses de `Medicao` oferecem `grandeza()` e podem ser usadas como medições em
`SerieTemporal`. O código consumidor não precisa distinguir chuva, nível e vazão para
armazenar ou ordenar as medições. As validações particulares — como chuva e vazão não
negativas — tornam explícitas as condições específicas de cada subtipo.

Esse exemplo mostra a intenção de substituição, não uma prova formal de que toda
subclasse futura será compatível. Novos subtipos devem preservar as operações e
invariantes esperadas pelos consumidores de `Medicao`.

### Segregação de interfaces

Os contratos da aplicação são separados por papel: fontes hidrológicas, repositórios de
estações, de medições, de alertas e de regras. Os serviços recebem apenas as portas que
usam. Isso evita que uma implementação de repositório tenha de conhecer a API externa
da ANA.

As portas ainda têm mais de uma operação quando elas pertencem ao mesmo papel — por
exemplo, buscar e listar são responsabilidades relacionadas de `EstacaoRepositorio`.
O objetivo não é criar uma interface para cada método, mas evitar contratos grandes que
obriguem implementações a oferecer capacidades sem relação entre si. Nas contas, o hash
da senha ficou numa porta própria (`CredencialRepositorio`) em vez de um método de
`UsuarioRepositorio`: listar ou exibir um usuário nunca carrega o hash
(`docs/decisoes.md`, decisão 5).

### Inversão de dependência

`ColetarMedicoes` recebe `FonteDadosHidrologicos`, `EstacaoRepositorio` e
`MedicaoRepositorio` no construtor. Ele depende de abstrações da aplicação, enquanto a
composição em `backend/app/api/dependencias.py` escolhe as implementações concretas.
Assim, os testes podem injetar fontes e repositórios falsos sem alterar o caso de uso.
As portas e o contrato `EstacaoRepositorio` estão apresentados na seção “Interfaces e
portas”.

### Nomes, exceções e acoplamento

Os nomes do domínio são em português e descrevem conceitos do problema — por exemplo,
`EstacaoRepositorio`, `Periodo` e `RegraCotaReferencia`. Métodos que executam ações usam
verbos como `salvar_varias`, `buscar_medicoes` e `avaliar`.

As entidades validam suas próprias invariantes. `Periodo`, `SerieTemporal` e
`MedicaoChuva` lançam `DadoInvalido` quando os valores violam as regras do domínio. Essa
exceção também herda de `ValueError` por compatibilidade, mas dá um nome específico à
falha. A aplicação e a fonte ANA têm exceções próprias, descritas na seção “Exceções
nomeadas e tradução na API”. As rotas não duplicam essas validações: a API traduz os
erros conhecidos em respostas HTTP.

## Padrões considerados e não adotados

Uma solução deve ser escolhida para resolver uma necessidade presente. Os padrões
abaixo não são proibidos; apenas não são necessários para o fluxo atual.

### Singleton

Um Singleton faria uma única instância global de um objeto. O projeto compõe as
dependências em `montar_container` e entrega essa instância às rotas e serviços. Esse
arranjo deixa o ciclo de vida explícito e permite criar containers isolados nos testes,
sem estado global compartilhado. Um Singleton só seria justificável se houvesse uma
necessidade concreta de garantir unicidade fora desse ponto de composição.

### Herança para cada tipo de estação

Criar uma subclasse para cada combinação de tipo e telemetria aumentaria a hierarquia
sem comportamento distinto suficiente para justificá-la. A decisão atual e seus
critérios para revisão estão detalhados na seção “Decisão de modelagem: `Estacao` e
`TipoEstacao`”.

## Processo de desenvolvimento e revisão

### Issues, branches e pull requests

O trabalho é planejado em issues do GitHub. Cada entrega grande (ex.: #13, endpoints
REST) é dividida em sub-issues pequenas (#74–#80), e a principal só é fechada quando
todas as sub-issues estão fechadas. Cada mudança é feita numa branch própria, com o tipo
no nome (`feat/`, `fix/`, `docs/`, `chore/`, `ci/`). O PR aponta a issue com
`Closes #N`, e o GitHub fecha a issue quando o PR entra na `main`.

A `main` é protegida por um *ruleset* do repositório:

- não aceita push direto: toda mudança entra por pull request;
- exige **1 aprovação** antes do merge;
- bloqueia *force push* e a exclusão da branch.

Os commits seguem *Conventional Commits* (`feat(api): …`, `fix: …`, `test: …`,
`docs: …`, `refactor(api): …`). Quase todos os commits sem merge da `main` (120 dos 125
mais recentes) usam esse formato. Isso deixa o histórico legível e ajuda a achar
refatorações, como as citadas no relatório de testes (`83a1aa4`, `42322ac`).

### Code review

Em 27/11/2026, os 26 PRs mergeados na `main` tinham review. Todos foram aprovados, e
10 deles tiveram comentários ou pedido de mudanças antes da aprovação. A revisão
compara a mudança com a issue e procura casos de borda e efeitos em outras partes do
código. Dois exemplos:

- **#151 (busca `?q=`):** a revisão notou que um termo só com espaços (`q=%20%20%20`)
  virava uma lista vazia de palavras. Como `all(...)` de uma lista vazia é `True`, a
  busca devolvia todas as estações. O autor corrigiu no commit
  `fix(api): busca só com espaços não retorna todas as estações` e incluiu um teste.
- **#154 (persistência SQL):** a revisão achou um teste de contrato quebrado depois
  que o #145 entrou na `main`. Ao corrigir, o autor viu outro efeito do mesmo merge: o
  repositório SQL não gravava os `fatores` dos alertas. Isso também foi corrigido no PR.

Os comentários apontam o arquivo e o cenário que reproduz o problema. As mudanças
pedidas são conferidas de novo na versão atualizada do PR, antes da aprovação.

### Verificações automatizadas

O workflow `.github/workflows/ci-cd.yml` roda em todo pull request e push para a `main`:

| Job | Verificações |
|---|---|
| `backend` | `uv sync --locked --extra dev`, `ruff check .`, `ruff format --check .` e `pytest --cov=app`, com um Postgres de verdade para os testes de contrato dos repositórios |
| `frontend` | `npm ci`, `npm run lint` (ESLint, `--max-warnings 0`), `npm run format:check` (Prettier), `npm run test:coverage` (Vitest, mínimo de 80 %) e `npm run build` |
| `sonarqube` | roda depois dos dois jobs; envia o código, o `coverage.xml` do backend e o `lcov.info` do frontend ao SonarCloud |

- **Ruff** (`line-length = 100`) cuida de erros estáticos e da formatação do Python.
- **ESLint** cuida do JavaScript/React; qualquer aviso falha o job.
- **Prettier** (`frontend/.prettierrc.json`) confere a formatação do frontend.
- **pytest-cov** falha o job se a cobertura do backend ficar abaixo de 80%
  (`fail_under` em `backend/pyproject.toml`).
- **SonarCloud** comenta no PR os problemas que encontra. Um exemplo é o aviso
  "Refactor this exception test to have only one invocation possibly throwing an
  exception": ele pede uma só chamada que possa lançar a exceção dentro de cada
  `pytest.raises`. Essa regra já aparecia no #140
  (`test: keep a single raising call inside pytest.raises in situacao tests`) e foi
  corrigida de novo no #171 (`test: um único ponto de exceção por pytest.raises`).

Essas verificações não substituem a revisão humana. Elas tiram do review o que uma
ferramenta resolve (formatação, erros óbvios, cobertura), e a pessoa que revisa fica
com o comportamento e os requisitos da issue.

## Síntese

O projeto usa contratos abstratos, composição e polimorfismo para separar domínio,
serviços e infraestrutura. A herança aparece onde os objetos realmente variam — as
medições e as regras de alerta — enquanto estações usam enum e composição porque seus dados e operações são
majoritariamente comuns. As integrações mais recentes (leituras do Cemaden e regra
genérica de chuva) entraram por composição sobre as portas existentes, sem mudar os
casos de uso. Os padrões apresentados são identificados pelo papel que
desempenham no código, com limites e alternativas registrados para evitar chamar toda
abstração de um padrão de projeto.
