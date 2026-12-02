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

**Contexto.** O email identifica a conta no login; senha e sessão pertencem à autenticação (#202), não à entidade `Usuario`.

**Decisão.** `Usuario` normaliza o email ao ser criado (sem espaços nas pontas, `casefold`), e os repositórios buscam pelo email normalizado. A unicidade vale entre contas: `salvar` lança `EmailJaCadastrado`, e no SQL a restrição `uq_usuarios_email` resolve dois cadastros simultâneos. A validação de formato é simples de propósito; o endereço não é confirmado no cadastro (decisão 9). A entidade não guarda senha nem hash.

**Privacidade mínima.** A conta guarda nome, email, estado e data de criação. O email é o contato usado para o login e, quando a pessoa ativa os avisos, para enviar notificações. A senha nunca é guardada em texto puro: fica um hash Argon2id separado. A sessão guarda o hash SHA-256 do token, seu dono e os horários de criação e expiração. Um local salvo guarda o rótulo, as coordenadas, o raio e, quando informado, o nome do lugar; essas coordenadas são necessárias para calcular a situação na região escolhida. Preferências e registros de notificações guardam o canal, a severidade e os identificadores do local e do alerta. O cadastro não pede CPF, telefone, endereço residencial ou data de nascimento.

**Consequências.**
- (+) `Ana@Exemplo.com` e `ana@exemplo.com` são a mesma conta em qualquer repositório.
- (+) A autenticação pode guardar as credenciais na sua própria tabela, sem mudar `Usuario` nem quem o usa.
- Com tabelas separadas, o cadastro precisa gravar as duas juntas: `CredencialRepositorio.cadastrar` grava o usuário e o hash da senha na mesma transação, e `Autenticacao.cadastrar` calcula o hash antes de gravar. Uma falha não deixa uma conta sem senha, que travaria o email para um novo cadastro.
- (−) Endereços que diferem só em maiúsculas na parte local, permitidos pela RFC 5321 mas raros na prática, viram o mesmo endereço.

## 6. Sessão com token opaco guardado no banco, no cabeçalho `Authorization`

**Contexto.** As contas (#202) precisam de um jeito de a API reconhecer quem faz cada requisição. O front está em `tapoo.vercel.app` e a API em `tapoo-api.onrender.com`, que são sites diferentes. As alternativas consideradas foram um JWT assinado e um token aleatório guardado no banco. Também havia a escolha entre levar o token num cookie ou num cabeçalho.

**Decisão.**
- **Token opaco no banco.** No login, `Autenticacao` (`backend/app/aplicacao/autenticacao.py`) gera 32 bytes aleatórios (`secrets.token_urlsafe`) e grava uma `Sessao` (`dominio/sessao.py`) com o SHA-256 do token, o dono e a validade (`SESSAO_DIAS`, padrão 30). O token em texto só aparece na resposta do login.
- **Cabeçalho, não cookie.** O cliente manda `Authorization: Bearer <token>`. O CORS libera esse cabeçalho e não usa `allow_credentials`.
- **Senha com argon2id** (`infra/seguranca/argon2.py`, atrás da porta `HasherDeSenha`), guardada na tabela `credenciais`, fora de `Usuario` (decisão 5). Um hash com parâmetros antigos é refeito no próximo login.
- **Login que não revela contas.** Email inexistente e senha errada dão o mesmo 401 com a mesma mensagem. Sem conta, a senha é conferida mesmo assim contra um hash falso, para os dois casos levarem o mesmo tempo. Só depois da senha certa a API diz que a conta está suspensa (403).

**Por que não JWT.** A vantagem do JWT é validar a requisição sem consultar o banco. Mas a API precisa consultar o banco de qualquer forma para saber se a conta foi suspensa, e então essa vantagem some. O JWT ainda não pode ser revogado antes de expirar: o logout só apagaria o token no navegador, e um token vazado continuaria valendo. Com a sessão no banco, `POST /auth/logout` e a suspensão cortam o acesso na hora, e o sistema não depende de um segredo de assinatura que precisaria ser guardado e trocado.

**Por que não cookie.** Para o navegador, um cookie posto por `onrender.com` numa página de `vercel.app` é de terceiros. O Safari bloqueia esses cookies e o Chrome restringe. Exigiriam `SameSite=None` e proteção contra CSRF.

**Por que SHA-256 no token e argon2 na senha.** A senha é escolhida por uma pessoa e pode ser adivinhada por dicionário, então precisa de um hash lento e salgado. O token tem 256 bits aleatórios: não existe dicionário para ele, e um hash rápido basta para que um vazamento do banco não sirva para entrar.

**Convivência entre `localStorage` e conta.** Sem entrar, os locais ficam no navegador (`aquaWatchSavedPlaces`) e a consulta ao mapa continua pública. Com uma sessão ativa, o front mostra os locais da conta, guardados na API, em vez dos locais daquele navegador. No primeiro acesso à conta, oferece importar os locais do navegador que ainda não existem na conta; a pessoa pode importar ou dispensar a oferta. A cópia do navegador não é apagada pela importação. Ao sair, os locais da conta continuam no servidor e o front volta a mostrar os locais do navegador. O token da sessão também fica no `localStorage` (`aquaWatchSession`) para restaurar a sessão após recarregar a página; sair remove esse token e pede à API para revogar a sessão.

**Consequências.**
- (+) Logout, suspensão e "sair de todos os dispositivos" (`SessaoRepositorio.remover_do_usuario`) funcionam de verdade.
- (+) Sem segredo de assinatura e sem biblioteca de JWT. A sessão segue o mesmo padrão de entidade, porta e repositórios do resto do backend.
- (−) Uma consulta ao banco por requisição autenticada, que é irrelevante na escala do projeto. As sessões vencidas são apagadas pelo ciclo de coleta (`executar_ciclo`).
- (−) O token fica no `localStorage` do front, onde um script injetado (XSS) conseguiria lê-lo. Por isso o front não deve inserir HTML sem escapar, como já faz o `escapeHtml` do `MapView`.
- Ainda não há limite de tentativas de login. Se for preciso, ele entra como um serviço à parte, sem mudar `Autenticacao`.

## 7. Preferência de notificação por conta e canal, e não por local

**Contexto.** O diagrama 2 liga `PreferenciaDeNotificacao` (ativa, severidade mínima, canal) ao `Usuario`. A issue #208 pedia para decidir se cada `LocalSalvo` também pode ligar ou desligar os próprios avisos.

**Decisão.** A preferência vale para a conta inteira, com no máximo uma por canal (`uq_preferencias_usuario_canal`). `GerenciarPreferencias.listar` devolve sempre uma preferência por canal: os canais nunca configurados aparecem desligados, e nada é gravado até a pessoa configurar. Contas novas começam com os avisos desligados (opt-in), e a severidade mínima precisa ser acima de NORMAL. `PreferenciaDeNotificacao.avisa(severidade)` é a regra que o gerador de avisos (#209) vai usar.

**Por quê.**
- **Segue o diagrama**, que liga a preferência ao usuário e não ao local.
- **Uma configuração por local** exigiria uma coluna em `locais_salvos` e uma tela por local, antes de existir um único aviso. Se a necessidade aparecer, ela entra como uma lista de locais silenciados, sem mudar a preferência por canal.
- **Ninguém recebe email sem pedir.** Por isso os avisos começam desligados.

**Consequências.**
- (+) A API é simples: `GET /me/notificacoes` e `PUT /me/notificacoes/{canal}`.
- (+) Um canal novo é um valor a mais em `CanalNotificacao`.
- (−) Não dá para silenciar só um dos locais. A pessoa pode remover o local ou subir a severidade mínima.

## 8. Avisos por Observer, com registro e limite de frequência

**Contexto.** A issue #209 pede que um alerta novo ou mais grave vire aviso para os donos dos locais salvos no raio da estação, sem acoplar `MonitorarEstacoes` aos canais, sem repetir o mesmo aviso e sem derrubar a coleta quando o envio falha. O plano gratuito do Render suspende o serviço ocioso e, com ele, o agendador.

**Decisão.**
- `MonitorarEstacoes` publica uma `MudancaDeAlerta` para os `ObservadorDeAlertas` (`backend/app/aplicacao/monitoramento.py`). Só ABERTO e AGRAVADO geram aviso. O ENCERRADO também é publicado, mas `AvisarLocaisAfetados` o ignora.
- `AvisarLocaisAfetados` (`backend/app/aplicacao/avisos.py`) busca os locais com `LocalSalvoRepositorio.que_contem`. No SQL, o banco filtra por uma caixa de latitude e longitude do tamanho do raio máximo (50 km), e `LocalSalvo.contem` confere a distância exata. Contas suspensas não recebem aviso.
- Cada pessoa recebe **um aviso por canal e por mudança**, com todos os locais dela afetados, e cada local avisado ganha uma `Notificacao` (tabela `notificacoes`, migração 0005).
- `LimiteDeAvisos` (`backend/app/dominio/notificacao.py`) olha o último aviso do local naquele canal. O mesmo alerta nunca é avisado de novo com a mesma severidade. Um alerta mais grave que o último aviso sai na hora. Fora isso, há no máximo um aviso por local a cada `AVISO_INTERVALO_HORAS` (padrão 6).
- Uma falha do canal vai para o log e não é registrada, então não conta como aviso entregue. A falha de um observador também vai para o log, e a coleta segue.
- Sem SMTP configurado, o canal é o `CanalDeLog` (`backend/app/infra/notificacao/log.py`), que escreve o aviso no log do servidor sem o email nem o nome da pessoa. O email chegou com o #210 (decisão 9).
- **Operação.** `POST /interno/ciclo`, protegido pelo segredo `CICLO_TOKEN`, agenda um ciclo e responde 202 na hora. O workflow `.github/workflows/ciclo.yml` chama essa rota a cada 15 minutos. A chamada acorda o serviço, e o agendador volta a rodar junto. Uma trava no `Container` impede que a rota e o agendador rodem dois ciclos ao mesmo tempo.

**Por quê.**
- **Observer** porque já há um segundo canal previsto (#210 e outros) e porque o monitoramento não deve conhecer usuários (ver `docs/relatorio-poo.md`, ficha do Observer).
- **Um aviso por pessoa** em vez de um por local: duas casas no mesmo raio não devem gerar dois emails iguais.
- **O registro decide o limite**, e não um estado no alerta: o limite é por local, e um local pode ser afetado por várias estações.
- **O cron no GitHub Actions** fica versionado com o código e não depende de outro serviço. O job só roda com a variável `CICLO_ATIVO=true` no repositório.

**Consequências.**
- (+) Um canal novo é uma implementação de `CanalDeNotificacao` passada em `montar_container`. Um interessado novo nos alertas é um `ObservadorDeAlertas`.
- (−) A entrega é síncrona, dentro do ciclo. Um canal lento atrasa a coleta. Se isso aparecer, o canal pode enfileirar o envio sem mudar o serviço.
- (−) Se o envio der certo e a gravação do registro falhar, o aviso pode sair de novo. Preferimos um aviso repetido a um aviso perdido.
- (−) Manter o serviço acordado gasta quase todas as 750 horas mensais do plano gratuito do Render, e os agendamentos do GitHub Actions podem atrasar alguns minutos em horários de pico.

## 9. Email por SMTP, descadastro por link assinado e sem confirmação de email (por enquanto)

**Contexto.** A issue #210 pede o primeiro canal real de avisos, um link de descadastro que funcione sem login e que se avalie a necessidade de confirmar o email antes de mandar avisos.

**Decisão.**
- `CanalEmail` (`backend/app/infra/notificacao/email.py`) adapta `CanalDeNotificacao`: `montar_email` monta o texto e o HTML, e um `EnviadorDeEmail` entrega. O `EnviadorSmtp` usa a biblioteca padrão (`smtplib`), sem dependência nova, e serve para qualquer provedor. A conexão é sempre protegida por TLS (`starttls` ou `ssl`, com o certificado verificado): não há modo em texto puro, porque a mensagem leva o email da pessoa e o link de descadastro, e o login do SMTP iria aberto.
- O canal é escolhido pela configuração, como a fonte de dados: com `SMTP_HOST` (ou `CANAL_EMAIL=smtp`), email; sem ele, `CanalDeLog`. Email ligado com configuração incompleta impede a API de subir, com a lista do que falta.
- O link de descadastro leva um token `dados.assinatura`: os dados são o id do usuário e o canal, e a assinatura é um HMAC-SHA256 com `DESCADASTRO_SEGREDO` (`backend/app/infra/seguranca/tokens.py`, porta `TokensDeDescadastro`). O token não expira e não fica no banco.
- `GET /notificacoes/descadastro` só confere o token e mostra um botão; o `POST` desliga a preferência (`Descadastrar`). O `POST` também atende o botão "cancelar inscrição" dos clientes de email (`List-Unsubscribe-Post`, RFC 8058).
- **Não confirmamos o email por enquanto.**

**Por quê.**
- **SMTP** porque todo provedor transacional oferece, e trocar de provedor vira troca de variáveis de ambiente. Uma API HTTP de um provedor específico seria mais um adaptador, sem ganho agora.
- **Token assinado, e não guardado:** não há tabela nem limpeza de tokens, e o link de um email antigo continua valendo. Trocar o segredo invalida todos os links, que é o que se quer se ele vazar.
- **Confirmar antes de descadastrar:** antivírus e proxies de email abrem os links das mensagens; um `GET` que descadastrasse desligaria os avisos de alguém sem ela pedir.
- **Sem confirmação de email**, depois de avaliar o risco de mandar avisos a um endereço de outra pessoa: os avisos começam desligados e só a dona da conta liga (decisão 7); cada local recebe no máximo um aviso por alerta e por intervalo (decisão 8); todo email tem o descadastro com um clique. Quem recebe por engano para os avisos com um clique, sem conta. Confirmar o email exigiria um token de confirmação, um envio no cadastro, um estado novo em `Usuario` e uma migração, e não é pedido pelos critérios de aceite.

**Consequências.**
- (+) Sem SMTP, a aplicação sobe e avisa só no log, como antes.
- (+) Um provedor por API HTTP seria outro `EnviadorDeEmail`, sem mexer no canal nem no template.
- (−) Alguém pode cadastrar o email de outra pessoa e ligar os avisos. A pessoa recebe no máximo os avisos de alerta dos locais cadastrados, sempre com o descadastro. Se isso virar problema, a confirmação de email entra antes de ligar os avisos.
- (−) O envio é síncrono, dentro do ciclo (decisão 8): um servidor SMTP lento atrasa a coleta.

## 10. Provedor das leituras como dado da estação

**Contexto.** Quase todas as estações abertas no mapa mostravam "Sem leitura recente". A rota `HidroinfoanaSerieTelemetricaAdotada` da ANA não devolve registro nenhum para boa parte das estações que o inventário marca como telemétricas: em SP, 633 das 1325 telemétricas em operação têm `Operadora_Sigla = CEMADEN`, e a série desses pluviômetros não é publicada por essa API (#240). Até então, `telemetrica` (preenchida a partir de `Data_Periodo_Telemetrica_Inicio`) era o único sinal de que a estação tinha leituras.

**Decisão.** `Estacao` ganha `provedor_leituras: ProvedorLeituras | None` (`ANA`, `CEMADEN`) e `codigo_adicional` (#241). O provedor é decidido na sincronização do inventário, em `FonteAna._mapear_estacao`: operadora Cemaden vira `CEMADEN`, outra operadora vira `ANA`. Estação não telemétrica fica sempre sem provedor, qualquer que seja o valor recebido. O `Codigo_Adicional` do inventário é guardado porque é o candidato a código da estação no Cemaden (#245). A API expõe `provedor_leituras` em `EstacaoOut`. A migração 0006 marca como `ANA` as telemétricas já gravadas, e a próxima sincronização corrige as do Cemaden.

**Por quê.**
- **O inventário continua vindo só da ANA**, que já lista as estações do Cemaden com coordenadas, município e tipo. Juntar dois inventários exigiria resolver duplicatas sem ganho.
- **Decidir pela operadora, e não por "a ANA devolveu vazio"**: uma resposta vazia também acontece com estação temporariamente fora do ar. Esse caso precisa continuar aparecendo como "sem leitura recente", porque indica um problema na estação.
- **Não esconder as estações do Cemaden do mapa.** Elas voltam a ter leituras quando a fonte do Cemaden for integrada. Por isso `apenas_telemetricas` continua filtrando por `telemetrica`, e não pelo provedor.

**Consequências.**
- (+) A coleta, os alertas (#243) e o front (#244) passam a ter como distinguir "não sabemos buscar as leituras desta estação" de "a estação não transmitiu".
- (+) Uma fonte nova entra como mais um valor de `ProvedorLeituras` e mais uma fonte registrada na fonte roteada (#242), sem mudar o inventário.
- (−) Se uma operadora além do Cemaden também ficar sem série na ANA, ela continua marcada como `ANA` até alguém incluí-la na regra.

## 11. Leituras buscadas por uma fonte roteada (Composite)

**Contexto.** Com o provedor das leituras na estação (decisão 10), falta buscar cada leitura na fonte certa sem espalhar `if provedor == ...` pela coleta, pela chuva do mês e pela API. Hoje só a ANA está integrada, e o Cemaden vem depois (#245).

**Decisão.** `FonteRoteada` (`backend/app/aplicacao/fonte_roteada.py`, #242) implementa a mesma porta `FonteDadosHidrologicos` e recebe a fonte do inventário, um dicionário provedor → fonte e o repositório de estações.
- `buscar_medicoes` lê a estação no repositório e delega à fonte do provedor dela.
- Estação sem provedor (não telemétrica) segue para a fonte do inventário, como antes do roteamento.
- Provedor sem fonte registrada lança `LeiturasNaoIntegradas`, sem consultar ninguém. A API traduz em 409.
- Cada fonte declara em `provedores_de_leituras` quais provedores sabe buscar. A ANA declara só `ANA`; fake e simulada, todos. `fontes_de_leituras` (em `api/dependencias.py`) monta o dicionário, e é ali que o Cemaden vai entrar.
- A sincronização continua recebendo a fonte do inventário direto. Só `ColetarMedicoes` recebe a roteada, e as rotas de leituras e a chuva do mês passam por ela.
- `ConsultarDados` recebe os provedores integrados e preenche `SituacaoEstacao.leituras_integradas`, exposto em `EstacaoOut`. O front decide por esse campo se pede leituras (#244).
- `ColetarMedicoes.executar` pula, sem log e sem avaliar regras, a estação com `LeiturasNaoIntegradas`. Assim o ciclo não quebra antes de a #243 tirar essas estações de `monitoradas()`.

**Por quê.**
- **Composite na porta que já existe:** a coleta e a chuva do mês não mudam, e a roteada pode ser testada com fontes falsas.
- **409, e não lista vazia:** uma série vazia seria lida como "sem leitura recente", que é justamente a confusão que o épico #240 quer desfazer.
- **Fake e simulada atendem todos os provedores:** elas inventam as próprias leituras, então o cenário de demonstração continua igual.

**Consequências.**
- (+) Integrar o Cemaden é escrever a `FonteCemaden` e acrescentar uma entrada em `fontes_de_leituras`.
- (−) Cada busca de leituras lê a estação no repositório mais uma vez.

## 12. Leituras do Cemaden pela API do PED, dentro do limite de requisições

**Contexto.** As estações do Cemaden ficavam sem leituras (decisões 10 e 11). O PED do Cemaden tem as leituras, mas com regras próprias:
- login com token de 4 h;
- até 31 dias por consulta;
- respostas em texto, não JSON;
- limite de 12 requisições por minuto.

Além disso, o código da estação no Cemaden não é o da ANA.

**Decisão.** `FonteCemaden` (`backend/app/infra/fontes/cemaden.py`, #245) implementa a porta `FonteDadosHidrologicos` só para as leituras e entra em `fontes_de_leituras` quando há `CEMADEN_EMAIL` e `CEMADEN_SENHA` e o inventário é real.
- O código do Cemaden sai do `Codigo_Adicional` da ANA e do cadastro do Cemaden, desempatando pelo tipo e depois pelo nome (detalhes em `apis.md`). Estação sem correspondente devolve lista vazia.
- `LimiteDeRequisicoes` (janela deslizante) faz quem passaria do limite esperar.
- Períodos recentes saem de uma consulta da UF inteira, guardada por 5 minutos. Os mais antigos vão em janelas de 31 dias.
- A porta ganha `janela_maxima_da_coleta(codigo)`, que por padrão é `None`. A `FonteRoteada` repassa a pergunta à fonte das leituras da estação, e a `FonteCemaden` responde 5 h. `ColetarMedicoes` nunca pede mais que isso para trás, então toda coleta de uma estação do Cemaden, inclusive a primeira, cabe na consulta da UF.
- A chuva vem como `MedicaoChuva` em UTC, `BRUTO`, com a qualificação do Cemaden em `status_fonte`.

**Por quê.**
- **Consulta por UF na coleta:** o ciclo visita as estações monitoradas uma a uma. Com uma consulta por estação, 12 estações do Cemaden já gastariam o minuto inteiro. Por UF, o ciclo custa uma requisição por estado. A janela máxima da coleta garante isso também na primeira coleta e depois de uma falha longa da estação. Ela fica na fonte, e não na coleta, porque o limite é do Cemaden: a ANA continua com os 2 dias de antes.
- **Esperar, e não falhar:** a API responde ao excesso com erro, e uma leitura atrasada alguns segundos é melhor que uma leitura perdida.
- **Mapear na fonte, e não na sincronização:** o cadastro do Cemaden só interessa a quem busca as leituras. O inventário e o banco continuam iguais, sem migração.
- **Sem guardar a origem em cada `Medicao`:** a estação já diz de onde vêm as leituras dela (`provedor_leituras`), e uma estação não muda de provedor entre uma leitura e outra.

**Consequências.**
- (+) As estações do Cemaden passam a ter chuva recente, alertas e chuva do mês, sem mudança no front.
- (−) O limite vale por processo. Mais de um processo do backend passaria do limite.
- (−) O tempo de resposta do Cemaden varia muito (de 2 s a 80 s pela mesma consulta), então a chuva do mês de uma estação do Cemaden pode demorar.
- (−) Cerca de 10% das estações do Cemaden listadas pela ANA não têm correspondente e continuam sem leituras.

## 13. Regra genérica de chuva pelo clima local

**Contexto.** Só as estações com regra cadastrada geram alerta, e só as 8 estações-piloto do SGB têm regras (de cota). As pluviométricas, entre elas todas as do Cemaden, nunca geravam alerta de chuva forte, por mais que chovesse. Um limite fixo para o país inteiro não serve: 50 mm em 24 h é muito no Semiárido e comum em Belém.

**Decisão.** `RegraChuvaPeloClima` (`backend/app/dominio/regra_chuva_clima.py`) é uma `RegraChuvaAcumulada` de 24 h cujos limites saem da normal 1991–2020 da estação do INMET mais próxima:
- **base:** o maior valor entre a normal do mês e a média mensal do ano (normal anual / 12);
- **limites:** atenção, alerta e emergência em 20%, 35% e 50% da base, com pisos de 30, 50 e 80 mm.

`RegrasComPadraoDeChuva` (`backend/app/aplicacao/regras_padrao.py`) é um Decorator sobre `RegraRepositorio`. Ele devolve as regras cadastradas e acrescenta a genérica:
- só para estação telemétrica que mede chuva, incluindo as fluviométricas telemétricas da ANA, que têm pluviômetro;
- não quando a estação já tem uma regra de chuva acumulada ativa, que prevalece;
- com a regra de cada estação guardada até o mês virar, porque procurar a normal mais próxima percorre as 221 estações do INMET.

Ela entra no monitoramento e na consulta só quando a fonte é real; o cenário de demonstração já traz as regras dele. A descrição dos limites diz que são genéricos e de qual normal vieram.

Exemplos com normais reais, em mm de chuva em 24 h (atenção / alerta / emergência):

| Lugar | Mês | Limites |
|---|---|---|
| Belém | março | 101 / 177 / 253 |
| São Paulo | dezembro | 46 / 81 / 116 |
| Curitiba | janeiro | 45 / 79 / 113 |
| Petrolina | qualquer mês | 30 / 50 / 80 (os pisos) |

**Por quê.**
- **Pelo clima, e não fixo:** o mesmo volume de chuva tem riscos diferentes em climas diferentes, e as normais do INMET já estavam no projeto (decisão da chuva do mês, #166). Não custa requisição nenhuma, ao contrário de um limiar pelo histórico de cada estação, que exigiria baixar anos de série dentro do limite de 12 requisições por minuto do Cemaden.
- **Média mensal do ano como base mínima:** num mês seco, uma fração da normal do mês daria limites de poucos milímetros num lugar que chove bem no resto do ano.
- **Pisos:** seguram os limites em lugares e meses secos (Semiárido, inverno do Sul), onde a fração da base ficaria abaixo do que costuma causar problema.
- **Decorator no repositório:** o monitoramento, a consulta e a API não mudam. Para eles, a estação tem mais uma regra, e uma regra cadastrada continua prevalecendo.
- **Sem leitura recente, sem alerta:** o avaliador já trata série vazia como "sem dados" sem abrir alerta, então estações paradas não mudam de situação por causa da regra genérica.

**Consequências.**
- (+) Toda estação telemétrica com pluviômetro passa a gerar alerta de chuva forte, inclusive as do Cemaden, cujas leituras chegam pela `FonteCemaden` (decisão 12).
- (+) Os limites aparecem na página da estação com a origem ("Limites genéricos de chuva em 24 h, pelo clima local…").
- (−) Os percentuais e os pisos são uma heurística do TaPoo, não um critério oficial. Estão em constantes (`PERCENTUAIS_CHUVA_PELO_CLIMA`, `PISOS_CHUVA_PELO_CLIMA_MM`) para serem ajustados.
- (−) Alertas novos disparam avisos por email a quem tem local salvo perto da estação. Com a regra genérica, isso passa a acontecer em chuvas fortes de qualquer lugar com pluviômetro telemétrico.
- (−) A normal vem da estação do INMET mais próxima, que na Amazônia pode estar a centenas de quilômetros.
