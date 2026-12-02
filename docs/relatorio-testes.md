# Relatório de testes, refatorações e validação manual

Ver também o [roteiro de demonstração](demo.md), que usa a fonte simulada para
reproduzir um cenário de emergência.

Este documento registra exemplos verificáveis no código atual e um roteiro de
validação manual. A lista de verificações manuais é um procedimento para executar;
ela não significa que uma demonstração em produção tenha sido feita.

## Refatorações com antes e depois

### Handler síncrono para uma resposta síncrona

No commit `83a1aa4` (`refactor(api): make 404 exception handler synchronous`), o
handler de estação inexistente deixou de ser `async`:

```diff
- async def _estacao_nao_encontrada(_: Request, erro: Exception) -> JSONResponse:
+ def _estacao_nao_encontrada(_: Request, erro: Exception) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(erro)})
```

O handler não aguardava nenhuma operação assíncrona. A remoção de `async` torna a
assinatura compatível com o trabalho executado sem sugerir uma espera que não existe;
status e corpo da resposta permanecem os mesmos.

### Remoção de configuração duplicada de resposta

No commit `42322ac` (`refactor(api): drop redundant response_model from routes`), as
rotas deixaram de repetir o modelo já declarado no tipo de retorno:

```diff
- @router.get("", response_model=list[AlertaOut])
+ @router.get("")
  def alertas_ativos(consulta: Consulta) -> list[AlertaOut]:
```

O FastAPI infere o modelo de resposta pela anotação `-> list[AlertaOut]`. A mudança
remove uma segunda declaração do mesmo contrato, mantendo a validação e o esquema
OpenAPI gerados pelo framework. O padrão foi aplicado às rotas de estações e alertas.

Os commits podem ser examinados com `git show 83a1aa4` e `git show 42322ac`. O diff
acima registra uma refatoração histórica; atualmente, os handlers estão centralizados em
`backend/app/api/erros.py`, registrados por `registrar_handlers()`, e não implementados
em `main.py`.

## Estratégia de testes

O projeto usa três níveis de teste, todos rodados no CI a cada pull request, exceto o
último:

| Nível | O que verifica | Onde | Dublês usados |
|---|---|---|---|
| Unitário | Regras do domínio (invariantes, regras de alerta, avaliação, sessão, preferência, limite de avisos) e casos de uso isolados; no frontend, componentes, hooks e o cliente da API | `backend/tests/dominio/`, `backend/tests/aplicacao/`, `frontend/src/**/*.test.{js,jsx}` | Fontes e repositórios falsos (`tests/aplicacao/fakes.py`), relógio fixo, `fetch` e geolocalização simulados no frontend |
| Integração | A API HTTP inteira com o container real (rotas, erros, autenticação, CORS, ciclo de coleta), os repositórios SQL contra SQLite e PostgreSQL, as migrações Alembic, os adaptadores da ANA e do Open-Meteo com respostas gravadas, e o envio de email com um servidor falso | `backend/tests/api/`, `backend/tests/infra/`, `backend/tests/test_contrato.py` | Respostas HTTP gravadas em `tests/fixtures/ana/`, `TestClient` do FastAPI, enviador de email em memória |
| Aceitação | Os fluxos do ponto de vista de quem usa: abrir o mapa, buscar, abrir a estação, ver o alerta, a página de emergência, a conta e os avisos | Roteiro manual abaixo e [`demo.md`](demo.md) | Fonte simulada com resultado garantido |

O teste de contrato (`tests/test_contrato.py`) liga os dois lados: ele falha se
`docs/contrato-api.md` ou os mocks do frontend (`frontend/src/mocks/`) deixarem de
corresponder às respostas reais da API.

## Testes existentes e ferramentas

| Tipo | Exemplos no projeto | Ferramenta/observação |
|---|---|---|
| Domínio | `backend/tests/dominio/` | pytest; invariantes, cálculos, regras de alerta (inclusive a regra de chuva pelo clima local, `test_regra_chuva_clima.py`), usuário, sessão, local salvo, preferência e notificação, sem HTTP nem banco |
| Aplicação | `backend/tests/aplicacao/` | pytest; casos de uso (coleta, sincronização, autenticação, locais salvos, avisos, descadastro, chuva mensal), a fonte roteada por provedor (`test_fonte_roteada.py`) e o Decorator da regra genérica de chuva (`test_regras_padrao.py`) com fontes e repositórios controlados (`fakes.py`) |
| API | `backend/tests/api/` | `TestClient` do FastAPI; rotas públicas, `/auth`, `/me`, descadastro, `/interno/ciclo`, erros HTTP (`test_erros.py`), ciclo de coleta e CORS |
| Infraestrutura | `backend/tests/infra/` | pytest; adaptadores ANA, Cemaden (`test_fonte_cemaden.py`, com respostas do PED em `tests/fixtures/cemaden/` e o limite de requisições com relógio falso) e Open-Meteo com respostas gravadas, fonte simulada, regras-piloto, canais de email e log, hash argon2, agendador, migrações Alembic (`test_migracoes.py`) e contrato dos repositórios em memória, SQLite e PostgreSQL |
| Configuração e contrato | `backend/tests/test_configuracao.py`, `backend/tests/test_contrato.py` | pytest; variáveis de ambiente e verificação de que `docs/contrato-api.md` e os mocks do frontend estão atualizados |
| Frontend | `frontend/src/**/*.test.{js,jsx}` | Vitest + Testing Library (jsdom), #109; componentes (mapa, diálogos, cards, barra lateral), rotas, hooks (sessão, localização, situação dos locais, notificações do navegador) e o cliente da API com os mocks |

No backend, `pytest-cov` mede linhas e ramos do pacote `app`, e `backend/pyproject.toml`
define `fail_under = 80`. No frontend, `npm run test:coverage` usa a cobertura V8 do
Vitest com limite de 80 % em linhas, funções, ramos e instruções
(`frontend/vite.config.js`). São limites mínimos do CI, não a porcentagem de cada
execução: a real é a que aparece no resumo de cada execução.

Execução de referência no CI (`.github/workflows/ci-cd.yml`, `main` em `698d1ce`,
02/12/2026, já com a fonte do Cemaden, #251, a regra genérica de chuva, #252, a
distinção de estações sem leituras integradas no frontend, #249, e a opção de esconder
as estações no mapa, #255):

| Parte | Testes | Cobertura |
|---|---|---|
| Backend | **887 passaram, 1 pulado** | **97,86 %** do pacote `app` (4.506 instruções, 63 não executadas; 810 ramos, 49 parciais) |
| Frontend | **213 testes** em 26 arquivos | **97,7 %** das linhas, 95,9 % das instruções, 96,1 % das funções e 89,9 % dos ramos |

Evidência: execução [46895525999](https://github.com/Software-Engineering-USP/MAC0413-TaPoo/actions/runs/46895525999)
do workflow CI/CD (sucesso, 02/12/2026). Trechos do log:

```text
backend   | TOTAL                       4506     63    810     49    98%
backend   | Required test coverage of 80.0% reached. Total coverage: 97.86%
backend   | ======================= 887 passed, 1 skipped in 25.74s ========================
frontend  |  Test Files  26 passed (26)
frontend  |       Tests  213 passed (213)
frontend  | All files          |   95.85 |     89.9 |   96.08 |   97.69 |
```

Para reproduzir localmente: `uv run pytest --cov=app` em `backend/` e
`npm run test:coverage` em `frontend/` (relatório HTML em `frontend/coverage/`).

O teste pulado no CI só faz sentido em memória (`só o SQL grava em etapas que podem
falhar separadamente`). Localmente, sem `TEST_DATABASE_URL`, também são pulados os 64
testes do contrato dos repositórios contra PostgreSQL; no CI a variável é definida e eles
rodam contra um serviço `postgres:17-alpine`.

O SonarCloud recebe `backend/coverage.xml` (`sonar.python.coverage.reportPaths`) e
`frontend/coverage/lcov.info` (`sonar.javascript.lcov.reportPaths`), com os arquivos de
teste do backend e do frontend classificados como testes em `sonar.tests`. O Quality Gate do
SonarCloud e os limites de cobertura do pytest e do Vitest são verificações
relacionadas, mas distintas: um não deve ser descrito como se fosse o outro.

O workflow também executa Ruff (`ruff check` e `ruff format --check`) no backend e
ESLint, Prettier e build no frontend. `httpx` fornece o transporte usado pelo
`TestClient`; os testes de fontes externas e do email usam respostas e servidores
simulados em vez de chamadas à ANA, ao Open-Meteo ou a um SMTP real.

## Casos relevantes e limitações atuais

| Cenário | Resultado esperado | Onde há cobertura automatizada |
|---|---|---|
| API inicializa e responde ao health check | `GET /health` retorna `{"status":"ok"}` | `backend/tests/test_main.py` |
| Estações podem ser listadas e filtradas | `GET /estacoes` aceita filtros documentados e devolve situação | `backend/tests/api/test_estacoes.py` |
| Estação inexistente | `GET /estacoes/{codigo}` responde 404 | `backend/tests/api/test_estacoes.py` |
| Série válida | `GET /estacoes/{codigo}/medicoes?grandeza=NIVEL` devolve a série | `backend/tests/api/test_estacoes.py` |
| Período inválido ou maior que 31 dias | A API responde 422 | `backend/tests/api/test_estacoes.py` |
| Invariante do domínio violada | `DadoInvalido` é traduzida para 422 | `backend/tests/dominio/` e `backend/tests/api/test_erros.py` |
| Recurso não encontrado ou erro da aplicação | A API responde 404 ou 400 conforme a classe da exceção | `backend/tests/api/test_erros.py`, `test_estacoes.py` e `test_municipios.py` |
| Falha de transporte ou resposta inválida da ANA | `ErroFonteAna` herda de `FonteIndisponivel`; a API responde 503 com `Retry-After` | `backend/tests/infra/test_fonte_ana.py`, `backend/tests/api/test_erros.py` e `test_estacoes.py` |
| Leitura antiga ou estação que parou de transmitir | A regra fica sem dados em vez de usar a leitura velha, e o alerta ativo não é encerrado | `backend/tests/dominio/test_alerta.py` |
| Ciclo de coleta e atualização de alertas | A coleta pode emitir alertas e ciclos seguintes evitam buscar dados sem mudança | `backend/tests/api/test_ciclo_coleta.py` |
| Agendador periódico e cron externo | Inicia, encerra e lida com falhas; `POST /interno/ciclo` exige `CICLO_TOKEN` | `backend/tests/infra/test_agendador.py`, `backend/tests/api/test_interno.py` |
| Cadastro, login e sessão | Email duplicado responde 409, senha errada 401 sem dizer qual campo, conta suspensa 403; logout e sessão expirada invalidam o token | `backend/tests/api/test_auth.py`, `backend/tests/aplicacao/test_autenticacao.py`, `backend/tests/dominio/test_sessao.py` |
| Locais salvos de cada conta | `/me/locais` exige token; o local de outra conta responde 404; limite de locais por conta | `backend/tests/api/test_me.py`, `backend/tests/aplicacao/test_locais_salvos.py` |
| Avisos de alerta | Um alerta que abre ou se agrava avisa os donos dos locais no raio, uma vez por mudança, respeitando a preferência e o intervalo mínimo | `backend/tests/aplicacao/test_avisos.py`, `backend/tests/infra/test_canal_email.py` |
| Descadastro pelo link do email | Link assinado mostra a confirmação e só descadastra no segundo passo; link adulterado é recusado | `backend/tests/api/test_descadastro.py`, `backend/tests/aplicacao/test_descadastro.py` |
| CORS e configuração | Origens, repositório e intervalo de coleta respeitam as variáveis configuradas | `backend/tests/api/test_cors.py` e `backend/tests/test_configuracao.py` |
| Contrato dos repositórios | O contrato comum é verificado em memória, SQLite e PostgreSQL | `backend/tests/infra/test_repositorios_contrato.py`, `test_repositorios_usuarios_contrato.py` |
| Migrações | Os modelos ORM e as migrações Alembic não divergem | `backend/tests/infra/test_migracoes.py` |
| Cidade sem estação correspondente | A API responde 404 na consulta de situação municipal | `backend/tests/api/test_municipios.py` |
| Login e sessão no frontend | Sessão restaurada ao abrir, 401 encerra a sessão, falha de rede permite tentar de novo | `frontend/src/hooks/useSessao.test.jsx`, `frontend/src/components/AccountDialog.test.jsx` |
| "Perto de mim" e raio | A posição liga a busca por proximidade; uma busca mais nova não é substituída pela posição que chega depois | `frontend/src/components/MapView.test.jsx`, `frontend/src/hooks/useMinhaLocalizacao.test.jsx` |

Os dados de `FonteSimulada` são fictícios e servem para desenvolvimento, testes e
demonstração; não representam medições observadas no Brasil. Para usar a ANA, é preciso
configurar as credenciais localmente, e as respostas dependem da disponibilidade e do
formato do serviço externo. A API consulta medições quando a série é solicitada, com
intervalo de até 31 dias. Fora do Docker Compose, `REPO=memoria` é o padrão e os dados
coletados se perdem quando o backend reinicia; com `REPO=sql`, os repositórios usam
SQLite ou PostgreSQL conforme `DATABASE_URL`. O PostgreSQL gratuito do deploy Render
tem prazo de expiração, descrito no README. As URLs públicas da API
(`https://tapoo-api.onrender.com`) e do frontend (`https://mac0413-tapoo.vercel.app/`)
estão registradas no README.

Com a ANA, há dois tipos de regra para estações reais, e eles não devem ser confundidos:

- **Cotas fluviais**, só para as estações de `REGRAS_ARQUIVO`. O repositório traz as cotas
  de oito estações-piloto do rio Mundaú (SGB/CPRM 2023, `regras-piloto-sgb-mundau.json`,
  #231). Vêm de uma referência publicada, mas precisam ser conferidas com o SGB e as
  Defesas Civis antes de qualquer uso operacional.
- **Limites genéricos de chuva em 24 h** (`RegraChuvaPeloClima`, #252, decisão 13), que
  `RegrasComPadraoDeChuva` dá a toda estação telemétrica que mede chuva e não tem regra
  de chuva própria. Os limites saem da normal 1991–2020 da estação do INMET mais
  próxima (20 %, 35 % e 50 % da base, com pisos de 30, 50 e 80 mm). **Não são oficiais**:
  são uma heurística do projeto, e a página da estação os identifica como genéricos.

Estações sem nenhuma das duas (por exemplo, fluviométricas não telemétricas, ou
estações cujas leituras ainda não chegam) continuam `NORMAL`. Os testes de alerta usam a
fonte simulada ou regras montadas nos próprios testes; os limites da regra genérica são
conferidos com normais reais (Belém, Curitiba, Petrolina) em `test_regra_chuva_clima.py`.

## O que ficou fora do escopo

- **Chamadas reais às APIs externas nos testes.** Os testes não chamam a ANA, o
  Open-Meteo nem um servidor SMTP: usam respostas gravadas (duas delas capturadas da
  ANA real) e dublês. Mudanças no formato da ANA só seriam percebidas em produção.
- **Testes ponta a ponta automatizados no navegador.** Não há Playwright/Cypress; os
  fluxos completos são verificados pelo roteiro manual. O teste ponta a ponta na URL
  pública (#17, #115–#117) ainda não foi registrado.
- **Desempenho e carga.** Não há testes de carga; o plano gratuito do Render limita o
  serviço e dorme quando ocioso.
- **Acessibilidade e compatibilidade de navegadores.** Verificadas só manualmente
  (rótulos `aria-*` e foco são cobertos em alguns testes de componente).
- **Segurança.** Há testes para senha errada, sessão expirada, conta suspensa, isolamento
  entre contas (404 para local de outra conta) e link de descadastro adulterado, mas não
  houve teste de intrusão.

## Bugs encontrados e corrigidos

Os bugs abaixo foram encontrados em revisão de código, no uso local com a ANA real ou
ao percorrer a interface, registrados como issues e corrigidos com teste de regressão
sempre que o comportamento podia ser automatizado.

| Issue | Bug | Correção | Teste de regressão |
|---|---|---|---|
| #138 | Depois de `GET /estacoes/{codigo}`, o cache da UF ficava só com aquela estação e `GET /estacoes?uf=SP` passava a devolver uma estação | A busca por código atualiza o cache sem marcar a UF como carregada | `tests/infra/test_fonte_ana.py::test_busca_por_codigo_nao_marca_uf_como_inventario_completo` |
| #168 | Com a ANA fora do ar, `GET /estacoes` esperava o timeout e respondia 503 mesmo com o inventário salvo no banco | `SincronizarEstacoes` responde com o inventário local e espera um tempo antes de consultar a fonte de novo | `tests/aplicacao/test_sincronizacao.py` (`test_fonte_fora_com_inventario_local_segue_sem_erro`, `test_depois_da_falha_espera_antes_de_consultar_a_fonte_de_novo`) |
| #173 | Depois de rebuild do frontend, o navegador reaproveitava o `index.html` antigo | `frontend/nginx.conf` revalida `index.html` e marca os assets com hash como imutáveis | Manual (recarregar após `docker compose up --build`) |
| #174 | Estações e alertas fictícios (`9000000x`) continuavam no Postgres ao trocar `FONTE` para `ana` | Com fonte real, as estações simuladas são removidas na inicialização (alertas e medições caem em cascata) | `tests/api/test_dependencias.py::test_trocar_fonte_simulada_por_ana_remove_dados_ficticios_do_sql` |
| #175 | As regras de alerta de exemplo eram carregadas mesmo com a fonte da ANA | As regras vêm de `fonte.regras_iniciais()`; só a fonte simulada traz regras | `tests/api/test_dependencias.py` (`test_regras_de_exemplo_so_acompanham_a_fonte_simulada`, `test_fonte_real_nao_traz_regras_iniciais`) |
| #176 | `GET /estacoes/proximas` respondia `[]` quando chamadas simultâneas faziam a sincronização com a ANA falhar em parte | Cada UF é baixada uma vez mesmo com chamadas simultâneas, e a falha de uma UF não esvazia as demais | `tests/infra/test_fonte_ana.py` (`test_listagens_simultaneas_baixam_cada_uf_uma_vez`, `test_listagem_nacional_falha_se_uma_uf_falhar_e_tenta_so_ela_de_novo`) |
| #177, #167 | A barra lateral e os locais salvos mostravam um cenário fixo de Blumenau e dados fictícios como se fossem reais | Os cards passaram a ler `/alertas` e `/estacoes/proximas` | `frontend/src/components/ActiveAlertsCard.test.jsx`, `SavedPlacesCard.test.jsx`, `frontend/src/hooks/useSituacaoLocais.test.jsx` |
| #181 | `/chuva-mensal` classificava como "Abaixo do normal" estações sem nenhuma leitura no mês | Nova classificação `SEM_DADOS` quando não há medições | `tests/dominio/test_normal_climatologica.py`, `tests/aplicacao/test_chuva_mensal.py`, `tests/api/test_chuva_mensal.py` |
| #188 | As regras de alerta usavam a última leitura mesmo quando ela tinha dias, tratando uma estação que parou de transmitir como se estivesse no estado atual | A regra avalia só a janela que termina no instante da avaliação; sem leitura nas últimas 6 h, fica sem dados | `tests/dominio/test_alerta.py` (`test_cota_com_leitura_antiga_fica_sem_dados`, `test_chuva_que_parou_de_ser_transmitida_ha_dias_nao_gera_alerta`) |
| #189 | Falta de dados encerrava o alerta ativo como se a situação tivesse normalizado | O alerta só é encerrado quando todas as regras de série observada têm dados recentes e estão normais | `tests/dominio/test_alerta.py` (`test_estacao_que_para_de_transmitir_mantem_o_alerta_ativo`, `test_alerta_so_encerra_quando_todas_as_regras_observadas_tem_dados`) |
| PR #227 | Com "Perto de mim" esperando a posição, pedir as estações próximas de um local salvo era desfeito pela posição que chegava depois | Toda busca por proximidade cancela a localização pendente | `frontend/src/components/MapView.test.jsx` (`não deixa a posição pendente substituir a busca de um local salvo`) |
| #244 | Estações do Cemaden sem leituras integradas apareciam como "Normal" e "sem leitura recente", e um grupo só delas no mapa parecia normal | O frontend lê `leituras_integradas` (`src/leituras.js`): selo "Sem leituras" com o provedor, sem pedir medições nem chuva do mês, marcador neutro no mapa e fora da cor dos grupos (#249) | `frontend/src/routes/StationDetailRoute.test.jsx` (`explica a estação sem leituras integradas e não pede medições`), `SelectedStationStatus.test.jsx`, `MapView.test.jsx` (`marca estações sem leituras integradas com um marcador neutro`, `agrupa os marcadores com a cor da estação mais grave do grupo`), `leituras.test.js` |

O teste ponta a ponta na URL pública (#17, #115–#117) ainda não foi registrado; quando
for feito, os bugs encontrados devem entrar nesta tabela.

## Roteiro de verificação manual

O roteiro abaixo pode ser executado localmente com `docker compose up --build`. Ele
não exige credenciais ANA: sem credenciais o backend usa a fonte fictícia.

1. Abra `http://localhost:3000` e confirme que o frontend carrega.
2. Abra `http://localhost:8000/health` e confirme a resposta `{"status":"ok"}`.
3. Abra `http://localhost:8000/docs` e confira as rotas publicadas.
4. Consulte `http://localhost:8000/estacoes` e verifique se a lista de exemplo é
   apresentada.
5. Escolha um código retornado pela lista e consulte
   `http://localhost:8000/estacoes/{codigo}`; confira os dados da estação e sua
   severidade.
6. Consulte
   `http://localhost:8000/estacoes/{codigo}/medicoes?grandeza=NIVEL` e confirme a
   série. Substitua o código pelo valor retornado pela API.
7. Consulte um código inexistente e confirme o 404. Informe um período invertido ou
   superior a 31 dias na rota de medições e confirme o 422.
8. Na interface, confira o comportamento em viewport desktop e móvel. Registre
   separadamente qualquer erro visual ou de interação. Os locais salvos padrão
   (arredores da USP) são pontos de exemplo, mas a situação mostrada para eles vem da
   API (`/estacoes/proximas`), assim como os alertas da barra lateral (#167, #177).
9. Use "Perto de mim" e permita a localização: o ponto azul aparece no mapa, as
   estações próximas são listadas e o raio (5, 10, 25 ou 50 km) refaz a busca.
10. Crie uma conta em "Entrar", recarregue a página e confirme que a sessão continua;
    em "Notificações", ative os avisos por email e salve a severidade mínima; saia da
    conta e confirme que o botão volta a mostrar "Entrar". Sem `SMTP_HOST`, os avisos
    aparecem só no log do backend.

Para validar a integração com a ANA, use credenciais válidas em `.env` e repita as
consultas com uma estação disponível. Essa etapa é separada do roteiro local com a
fonte simulada; não se deve afirmar que a fonte real foi validada apenas porque a API
local iniciou.
