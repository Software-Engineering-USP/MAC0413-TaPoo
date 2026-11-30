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

## Testes existentes e ferramentas

| Tipo | Exemplos no projeto | Ferramenta/observação |
|---|---|---|
| Domínio | `backend/tests/dominio/` | pytest; invariantes, cálculos, exceções nomeadas e regras sem HTTP ou banco externo |
| Aplicação | `backend/tests/aplicacao/` | pytest; casos de uso com fontes e repositórios controlados |
| API | `backend/tests/api/` | `TestClient` do FastAPI; rotas, erros HTTP (`test_erros.py`), ciclo de coleta (`test_ciclo_coleta.py`) e CORS (`test_cors.py`) |
| Infraestrutura | `backend/tests/infra/` | pytest; adaptador ANA com respostas simuladas, agendador e contrato dos repositórios em memória, SQLite e PostgreSQL (`test_repositorios_contrato.py`) |
| Configuração | `backend/tests/test_configuracao.py` | pytest; variáveis ANA, seleção de repositório, URL do banco e intervalo de coleta |
| Frontend | `frontend/src/**/*.test.{js,jsx}` | Vitest + Testing Library (`jsdom`); componentes, rotas, hooks, cliente HTTP e mocks (`npm run test:coverage`, limiar de 80 % em `vite.config.js`) |

No backend, `pytest-cov` mede linhas e ramos do pacote `app`. O workflow
`.github/workflows/ci-cd.yml` gera o relatório de cobertura em `backend/coverage.xml`
e `backend/pyproject.toml` define `fail_under = 80`. No frontend, Vitest gera
`frontend/coverage/lcov.info` e `frontend/vite.config.js` exige pelo menos 80 % de
linhas, instruções, funções e ramos. Esses são limites mínimos do CI, não uma afirmação
de que todas as execuções tenham exatamente 80 %: a porcentagem real é a que aparece no
resumo de cada execução.

Como referência histórica (29/11/2026, commit `bd019da`, `uv run pytest --cov` em
`backend/`): **349 testes passaram e 16 foram pulados**, com **97,6 %** de cobertura
total no pacote `app`. Desde então, a suíte cresceu com testes de contas, sessões,
locais salvos, migrações Alembic, notificações por e-mail e a suíte automatizada do
frontend (Vitest). Os testes pulados localmente continuam sendo os de contrato dos
repositórios contra PostgreSQL, que rodam quando `TEST_DATABASE_URL` está definida —
no CI ela é definida e eles rodam contra um serviço `postgres:17-alpine`.

O SonarCloud recebe `backend/coverage.xml` por `sonar.python.coverage.reportPaths` e
`frontend/coverage/lcov.info` por `sonar.javascript.lcov.reportPaths`, com os arquivos
de teste do frontend classificados em `sonar.tests` em `sonar-project.properties`. O
Quality Gate do SonarCloud e os limites de cobertura de pytest/Vitest são verificações
relacionadas, mas distintas: um não deve ser descrito como se fosse o outro.

O workflow também executa Ruff (`ruff check` e `ruff format --check`) no backend e
ESLint, Prettier, Vitest com cobertura e build no frontend. `httpx` fornece o transporte
usado pelo `TestClient`; os testes de fontes externas usam respostas simuladas em vez de
chamadas à ANA.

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
| Ciclo de coleta e atualização de alertas | A coleta pode emitir alertas e ciclos seguintes evitam buscar dados sem mudança | `backend/tests/api/test_ciclo_coleta.py` |
| Agendador periódico | Inicia, encerra e lida com falhas sem parar os ciclos seguintes | `backend/tests/infra/test_agendador.py` |
| CORS e configuração | Origens, repositório e intervalo de coleta respeitam as variáveis configuradas | `backend/tests/api/test_cors.py` e `backend/tests/test_configuracao.py` |
| Contrato dos repositórios | O contrato comum é verificado em memória, SQLite e PostgreSQL | `backend/tests/infra/test_repositorios_contrato.py` |
| Histórico de alertas | Ordem cronológica e limite são verificados nos repositórios em memória e SQL | `backend/tests/infra/test_memoria.py` e `test_repositorios_contrato.py` |
| Cidade sem estação correspondente | A API responde 404 na consulta de situação municipal | `backend/tests/api/test_municipios.py` |

Os dados de `FonteSimulada` (alias `FonteFake`) são fictícios e servem para
desenvolvimento e testes; não representam medições observadas no Brasil. Para usar a
ANA, é preciso configurar as credenciais localmente. As respostas podem depender da
disponibilidade e do formato do serviço externo. A API consulta medições quando a série
é solicitada, o intervalo permitido é de até 31 dias. Fora do Docker Compose,
`REPO=memoria` é o padrão e os dados coletados se perdem quando o backend reinicia; com
`REPO=sql`, os repositórios usam SQLite ou PostgreSQL conforme `DATABASE_URL` (com
esquema versionado por migrações Alembic). O Compose seleciona PostgreSQL e guarda os
dados no volume `dados-postgres`. O PostgreSQL gratuito do deploy Render tem prazo de
expiração, descrito no README. As URLs públicas da API (`https://tapoo-api.onrender.com`)
e do frontend (`https://mac0413-tapoo.vercel.app/`) estão registradas no README.

Com a fonte da ANA sem `REGRAS_ARQUIVO`, nenhuma estação tem regra de alerta cadastrada
(as regras de exemplo só acompanham a fonte simulada, ver #175), então as estações
aparecem como `NORMAL` e `/alertas` fica vazio; para testar com estações reais, o
repositório inclui o piloto `regras-piloto-sgb-mundau.json` (8 estações da bacia do rio
Mundaú, configurável por `REGRAS_ARQUIVO`). Os testes de alerta usam a fonte simulada ou
regras montadas nos próprios testes.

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
| #175 | As regras de alerta de exemplo eram carregadas mesmo com a fonte da ANA | As regras vêm de `fonte.regras_iniciais()`; só `FonteFake` traz regras | `tests/api/test_dependencias.py` (`test_regras_de_exemplo_so_acompanham_a_fonte_simulada`, `test_fonte_real_nao_traz_regras_iniciais`) |
| #176 | `GET /estacoes/proximas` respondia `[]` quando chamadas simultâneas faziam a sincronização com a ANA falhar em parte | Cada UF é baixada uma vez mesmo com chamadas simultâneas, e a falha de uma UF não esvazia as demais | `tests/infra/test_fonte_ana.py` (`test_listagens_simultaneas_baixam_cada_uf_uma_vez`, `test_listagem_nacional_falha_se_uma_uf_falhar_e_tenta_so_ela_de_novo`) |
| #177, #167 | A barra lateral e os locais salvos mostravam um cenário fixo de Blumenau e dados fictícios como se fossem reais | Os cards passaram a ler `/alertas` e `/estacoes/proximas` | `frontend/src/components/ActiveAlertsCard.test.jsx`, `SavedPlacesCard.test.jsx`, `useSituacaoLocais.test.jsx` |
| #181 | `/chuva-mensal` classificava como "Abaixo do normal" estações sem nenhuma leitura no mês | Nova classificação `SEM_DADOS` quando não há medições | `tests/dominio/test_normal_climatologica.py`, `tests/aplicacao/test_chuva_mensal.py`, `tests/api/test_chuva_mensal.py` |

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

Para validar a integração com a ANA, use credenciais válidas em `.env` e repita as
consultas com uma estação disponível. Essa etapa é separada do roteiro local com
`FonteFake`; não se deve afirmar que a fonte real foi validada apenas porque a API
local iniciou.
