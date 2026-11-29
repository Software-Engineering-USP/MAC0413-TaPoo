# Decisões de modelagem

Registro curto das decisões de modelagem do backend: o contexto, a decisão tomada e as consequências. Cada uma aponta para o código em que aparece.

## 1. `Estacao` concreta com `TipoEstacao`, e não subclasses

**Contexto.** A ANA tem estações pluviométricas (medem chuva) e fluviométricas (medem nível e vazão). Estações telemétricas medem chuva também, qualquer que seja o tipo. Uma alternativa seria a hierarquia `Estacao` → `EstacaoPluviometrica` / `EstacaoFluviometrica`.

**Decisão.** `Estacao` é uma classe concreta (`backend/app/dominio/estacao.py`) com o campo `tipo: TipoEstacao` (`dominio/enums.py`). O que cada estação mede sai de uma tabela, `_GRANDEZAS_POR_TIPO`, combinada com a flag `telemetrica`, dentro de `Estacao.mede()`.

**Por quê.**
- **O tipo é um dado, não um comportamento.** As duas variantes têm os mesmos atributos e as mesmas operações. A única diferença é o conjunto de grandezas, e uma tabela resolve isso. Uma subclasse não teria nenhum método próprio para sobrescrever.
- **A regra depende de duas dimensões.** O resultado de `mede()` depende de tipo × telemetria. Com herança, isso pediria quatro classes ou um `if` dentro de cada subclasse. A tabela mais uma linha cobre todos os casos.
- **O tipo vem de fora.** A ANA envia o tipo como texto (`Tipo_Estacao`), e o ORM o guarda numa coluna (`modelos_orm.py`). Com subclasses, `FonteAna._mapear_estacao`, `EstacaoRepositorioSql._para_estacao` e os fakes precisariam de uma fábrica para escolher a classe, e o ORM precisaria de herança de tabela única com discriminador.
- **O comportamento variável já está em outro lugar.** O polimorfismo do domínio fica nas regras de alerta (`RegraAlerta` → `RegraCotaReferencia`, `RegraChuvaAcumulada`, padrão Strategy) e nas medições (`Medicao` → `MedicaoChuva` / `MedicaoNivel` / `MedicaoVazao`). Nesses casos cada subclasse muda de fato uma regra: como avaliar, qual unidade usar, quais valores são válidos.

**Consequências.**
- (+) Mapear a ANA e o SQL fica direto, sem fábrica nem discriminador. Um tipo novo, se surgir, é uma linha no enum e na tabela.
- (−) O sistema de tipos não impede, por exemplo, pedir a cota de uma estação pluviométrica. Essa checagem acontece em tempo de execução (`mede()` e `RegraAlerta._validar_serie`).
- Se um dia os tipos ganharem comportamentos realmente diferentes, por exemplo uma curva-chave só nas fluviométricas, vale reavaliar. Mesmo assim, a primeira opção seria **composição** (`Estacao` com um componente `CurvaChave | None`) e não herança.

## 2. `Municipio` como value object

**Contexto.** `Estacao` guardava `uf` e `municipio` como dois textos soltos. A regra "o mesmo município se reconhece com ou sem acento, em qualquer caixa, dentro da mesma UF" ficava espalhada por `FiltroEstacoes`, `ConsultarDados.situacao_municipio` e `SituacaoMunicipio`.

**Decisão.** `Municipio(nome, uf)` (`backend/app/dominio/municipio.py`) é um value object imutável:
- valida o nome (não pode ser vazio) e a UF (2 letras, em maiúsculas);
- define igualdade e hash pela `chave` `(uf, nome normalizado)`, então `Municipio("São Paulo", "SP") == Municipio("sao  paulo", "sp")`;
- oferece `corresponde(nome, uf)` para comparar com o texto que o usuário digita;
- guarda a grafia original em `nome`, que é a usada na exibição.

`Estacao` passa a ter um campo `municipio: Municipio`. `Estacao.uf` vira uma property que lê `municipio.uf`. `SituacaoMunicipio` recebe o `Municipio` e recusa estações de outro município.

**Por que value object e não entidade.** Ainda não temos uma identidade estável para o município: o código IBGE não vem na resposta que usamos da ANA, e não existe uma tabela de referência sincronizada. Dois municípios com a mesma UF e o mesmo nome normalizado são, para o sistema, o mesmo município. Essa é justamente a definição de um value object.

**Consequências.**
- (+) A regra de comparação fica num lugar só, e o domínio garante que uma `Estacao` sempre tem UF e município válidos.
- (+) O contrato da API e as colunas do banco não mudaram: `EstacaoOut` e `SituacaoMunicipioOut` continuam expondo `uf` e `municipio` como texto, e `EstacaoModelo` continua com as colunas `uf` e `municipio`.
- (−) Na ANA, um registro sem `UF_Estacao` recebe a UF consultada (`FonteAna._carregar_estacoes_uf`). Na busca por código, um registro sem UF passa a ser inválido.
- Quando houver código IBGE, `Municipio` pode ganhar o campo `codigo_ibge` e virar entidade sem mudar quem o usa.

## 3. `Localizacao` como entidade separada de `LocalSalvo`

**Contexto.** O diagrama 2 de `docs/class-diagrams.md` liga `LocalSalvo` a uma `Localizacao` com identidade própria (`LocalSalvo "*" --> "1" Localizacao`). A alternativa mais simples seria guardar latitude e longitude como colunas do próprio local, num value object como `Coordenada`.

**Decisão.** Seguimos o diagrama. `Localizacao` (`backend/app/dominio/local_salvo.py`) tem `id`, uma `Coordenada` e um `nome_local` opcional, e fica na tabela `localizacoes`. `LocalSalvo` guarda o dono (`usuario_id`), o rótulo, o raio e a localização. Os repositórios tratam os dois como um agregado: `LocalSalvoRepositorio.salvar` grava o local e a localização na mesma transação, e remover ou mover um local apaga a localização que ficou sem uso.

**Por quê.**
- **O ponto pode ganhar dados próprios.** O nome do lugar (vindo de geocodificação, como o `ProvedorOpenStreetMap` do diagrama 3) e, mais tarde, o município do ponto pertencem à localização, não ao rótulo que a pessoa escolheu.
- **O modelo documentado continua valendo.** O relatório e os diagramas descrevem a mesma estrutura que está no código.

**Consequências.**
- (+) `LocalSalvo` continua simples, e a validação do ponto fica em `Coordenada`, a mesma das estações.
- (−) Uma tabela e um JOIN a mais, e a limpeza das localizações órfãs fica nos repositórios: a chave `locais_salvos.localizacao_id` não usa cascata.
- Hoje cada local cria a sua localização. Compartilhar uma localização entre locais (por exemplo, a de um município) não exige mudar o esquema.

## 4. Migrações com Alembic

**Contexto.** As tabelas eram criadas por `Base.metadata.create_all` ao subir a aplicação. Isso cria tabelas novas mas não altera as que já existem, e o banco de produção no Render já tem dados. As contas de usuário (#200) exigem migrações para que o esquema possa evoluir.

**Decisão.** As migrações ficam em `backend/app/infra/persistencia/migracoes/versions`. `BancoDeDados.migrar()` aplica as pendentes ao subir com `REPO=sql`, no lugar do `create_all`:
- A revisão `0001` é o esquema que o `create_all` criava (estações, medições, alertas, fatores).
- Um banco que tem as tabelas mas não tem `alembic_version` foi criado antes das migrações. Ele ganha as tabelas base que faltarem e é marcado na `0001` sem recriar nada.
- A revisão `0002` cria `usuarios`, `localizacoes` e `locais_salvos`.

Uma revisão nova sai de `uv run alembic revision --autogenerate -m "..."`, rodado a partir de `backend/`. O teste `tests/infra/test_migracoes.py` falha se os modelos e as migrações divergirem.

**Consequências.**
- (+) Mudanças de esquema chegam ao Postgres de produção sem passos manuais.
- (+) O teste compara o esquema migrado com os modelos no SQLite e, no CI, no Postgres.
- (−) Toda mudança em `modelos_orm.py` precisa de uma revisão nova. Mudar só o modelo faz o teste falhar.
- As migrações não importam código da aplicação: os enums aparecem como listas de valores. Assim, uma revisão antiga continua válida quando o código muda.

## 5. Email normalizado e senha fora de `Usuario`

**Contexto.** O email identifica a conta no login. A senha e a sessão são da autenticação (#202), que ainda não existe.

**Decisão.** `Usuario` normaliza o email ao ser criado (sem espaços nas pontas, `casefold`), e os repositórios buscam pelo email normalizado. A unicidade vale entre contas: `salvar` lança `EmailJaCadastrado`, e no SQL a restrição `uq_usuarios_email` resolve dois cadastros simultâneos. A validação de formato é simples de propósito, porque quem confirma o endereço é o envio de email. A entidade não guarda senha nem hash.

**Consequências.**
- (+) `Ana@Exemplo.com` e `ana@exemplo.com` são a mesma conta em qualquer repositório.
- (+) A autenticação pode guardar as credenciais na sua própria tabela, sem mudar `Usuario` nem quem o usa.
- (−) Endereços que diferem só em maiúsculas na parte local, permitidos pela RFC 5321 mas raros na prática, viram o mesmo endereço.

