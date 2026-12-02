# HyBRo — monitoramento de risco de inundação com dados hidrológicos públicos

O HyBRo é uma aplicação web que mostra, num mapa, se os rios e a chuva perto de um lugar
estão num nível que pede atenção. Ele lê nível do rio, vazão e chuva das estações da
Agência Nacional de Águas e Saneamento Básico (ANA) e a chuva das estações do Cemaden
listadas no inventário da ANA, compara essas leituras com limites
de alerta, explica *por que* uma estação está em determinada situação e indica os
serviços oficiais de emergência. Foi desenvolvido para a disciplina MAC0413 (Tópicos
Avançados de Programação Orientada a Objetos) do IME-USP. O projeto se chamava TaPoo, nome ligado
à disciplina; o repositório, as URLs de produção e os bancos continuam com esse nome
para não quebrar o ambiente.

> O HyBRo **não** substitui os alertas da Defesa Civil (telefone 199) nem os do
> Cemaden. É um projeto educacional que torna os dados públicos mais fáceis de ler.

## O problema

Enchentes, enxurradas e deslizamentos são os desastres que mais tiram vidas e moradias
no Brasil, e o impacto é maior sobre quem vive em assentamentos irregulares e de baixa
renda:

- **8,3 milhões de pessoas** viviam em áreas de risco de enchentes e deslizamentos em
  2010, em 872 municípios; cerca de 1,7 milhão delas (20,3 %) em *aglomerados
  subnormais*. Em Salvador, 45 % da população vivia nessas áreas. — IBGE e Cemaden,
  *População em Áreas de Risco no Brasil* (2018), com base no Censo de 2010.
  [IBGE](https://www.ibge.gov.br/geociencias/informacoes-ambientais/estudos-ambientais/21538-populacao-em-areas-de-risco-no-brasil.html),
  [Agência IBGE](https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/21565-em-2010-brasil-tinha-8-3-milhoes-de-pessoas-morando-em-areas-com-risco-de-desastres-naturais.html)
- **3.620 alertas de desastre** foram emitidos pelo Cemaden em 2024, recorde desde o
  início da operação do centro, em 2011; cerca de 47 % trataram de riscos hidrológicos
  (enchentes, enxurradas, inundações). Mais de 1.600 ocorrências de desastre foram
  registradas naquele ano. —
  [Agência Gov / MCTI, jan. 2025](https://agenciagov.ebc.com.br/noticias/202501/cemaden-registra-recorde-de-alertas-e-mais-de-1-6-mil-ocorrencias-de-desastre-no-brasil-em-2024)
- **R$ 785,4 bilhões** em prejuízos aos municípios brasileiros foram causados por
  desastres entre 2013 e 2025, segundo levantamento da Confederação Nacional de
  Municípios (CNM) divulgado em maio de 2026; nesse período, 95,1 % dos municípios foram
  atingidos ao menos uma vez e houve 22,8 mil decretos de emergência ou calamidade por
  chuvas. —
  [estudo da CNM](https://cnm.org.br/biblioteca/exibe/16553), conforme
  [Brasil 61](https://brasil61.com/n/desastres-climaticos-causaram-r-785-4-bilhoes-em-prejuizos-no-brasil-desde-2013-bras2616443)
- Os dados para acompanhar esses eventos são públicos: a ANA opera diretamente cerca de
  **4.800 estações pluviométricas e fluviométricas** (de aproximadamente 23.000 da rede
  hidrometeorológica nacional) —
  [metadados ANA / SNIRH](https://metadados.snirh.gov.br/geonetwork/srv/api/records/f85dbf06-a869-414c-afc5-bb01869e9156).
  Mas eles ficam espalhados em portais técnicos, em unidades brutas e sem contexto.

O objetivo do HyBRo é transformar essas leituras públicas em algo que um morador entenda
em poucos segundos: uma cor no mapa, uma explicação em linguagem simples e os telefones
para quem ligar.

## Funcionalidades

- Mapa das estações do inventário da ANA (Leaflet + OpenStreetMap) colorido por severidade (`NORMAL`,
  `ATENCAO`, `ALERTA`, `EMERGENCIA`), com legenda, filtro por UF e busca por cidade,
  estação ou rio (sem diferenciar acentos nem maiúsculas). Estações próximas são
  agrupadas com a cor da mais grave; estações cujas leituras ainda não estão integradas
  (por exemplo, do Cemaden sem credenciais) aparecem com um marcador neutro e o selo
  "Sem leituras", em vez de "Normal" ou "sem leitura recente".
- Página da estação com gráficos de nível do rio e de chuva no período escolhido (até 31
  dias), os limites de alerta desenhados no gráfico e o alerta atual com os fatores que o
  geraram.
- Chuva do mês corrente comparada com a normal climatológica 1991–2020 da estação do
  INMET mais próxima.
- Painel de alertas ativos da UF, do mais grave para o menos grave, e áreas sob alerta de
  5 km no mapa, desenhadas para o país inteiro e atualizadas a cada 5 minutos,
  independentemente da UF escolhida. A caixa "Mostrar estações" na legenda esconde os
  marcadores para deixar só as áreas e os locais salvos; a escolha fica salva no
  navegador, e uma busca volta a mostrar as estações.
- Locais salvos com a pior situação das estações no raio escolhido para cada local
  (1, 2, 5, 10, 20 ou 50 km; 5 km por padrão na interface). Sem conta, ficam no
  navegador; com login, ficam na conta (`/me/locais`) e o app oferece importar os do
  navegador. Um local novo pode ser escolhido clicando no mapa.
- Localização do navegador ("Minha localização") com as estações num raio de 5 a 50 km,
  e avisos pelo navegador ou por email.
- Alertas de chuva forte para toda estação telemétrica com pluviômetro, com limites
  genéricos de 24 h calculados pela normal climatológica do lugar (heurística do HyBRo,
  não critério oficial; ver [Limitações](#limitações)).
- Página de emergência: 190, 192, 193 e 199 como links `tel:` (além do 112, que no Brasil
  é só uma alternativa para celular, encaminhada ao atendimento de emergência local,
  normalmente o 190), orientações de saúde do Ministério da Saúde e um aviso fixo de que
  o site não substitui a Defesa Civil.
- Coleta em segundo plano a cada `COLETA_INTERVALO_MINUTOS` minutos, agravamento e
  encerramento de alertas, histórico de alertas e uma fonte de dados simulada para
  demonstrações.

## Documentação

| Documento | Conteúdo |
|---|---|
| [docs/uml/](docs/uml/README.md) | UML: [casos de uso](docs/uml/casos-de-uso.md) e diagramas de classes por camada ([domínio](docs/uml/classes-dominio.md), [aplicação](docs/uml/classes-aplicacao.md), [infraestrutura](docs/uml/classes-infra.md), [API](docs/uml/classes-api.md)) |
| [docs/relatorio-poo.md](docs/relatorio-poo.md) | Conceitos de POO, padrões de projeto, princípios de projeto e processo de desenvolvimento |
| [docs/relatorio-testes.md](docs/relatorio-testes.md) | Testes, cobertura, refatorações, bugs encontrados e corrigidos, roteiro de testes manuais |
| [docs/decisoes.md](docs/decisoes.md) | Decisões de modelagem: `Estacao` + `TipoEstacao`, `Municipio` como objeto de valor, migrações, contas e sessões, preferências de notificação, Observer dos alertas, email e descadastro |
| [docs/apis.md](docs/apis.md) | Fontes de dados externas (ANA, Cemaden, Open-Meteo, INMET, cotas-piloto do SGB) e por que foram escolhidas |
| [docs/contrato-api.md](docs/contrato-api.md) | Contrato da API com exemplos, gerado a partir da API em execução |
| [docs/demo.md](docs/demo.md) | Roteiro de demonstração com um cenário de emergência garantido (`FONTE=simulada`) |
| [docs/diagramas-de-classe-ana.md](docs/diagramas-de-classe-ana.md), [docs/class-diagrams.md](docs/class-diagrams.md) | Propostas de modelagem escritas antes da implementação (registro histórico) |

## Checklist de entrega

Os nove itens exigidos pelo enunciado da disciplina, cada um com onde encontrá-lo:

| # | Item exigido | Onde está |
|---|---|---|
| 1 | Código-fonte completo, organizado e versionado | Este repositório: [`backend/`](backend) (FastAPI, em camadas), [`frontend/`](frontend) (React + Vite), histórico e revisões nos [pull requests](https://github.com/Software-Engineering-USP/MAC0413-TaPoo/pulls?q=is%3Apr), CI em [`.github/workflows/`](.github/workflows) |
| 2 | Aplicação em execução no servidor, com URL acessível | Frontend: <https://mac0413-tapoo.vercel.app/>; API: <https://tapoo-api.onrender.com> ([documentação](https://tapoo-api.onrender.com/docs), [saúde](https://tapoo-api.onrender.com/health)); ver [Endereços de produção](#endereços-de-produção-e-healthcheck) |
| 3 | Documentação completa: visão geral, execução e escopo do problema socioeconômico | Este README: [visão geral](#hybro--monitoramento-de-risco-de-inundação-com-dados-hidrológicos-públicos), [o problema](#o-problema) com fontes citadas, execução com [Docker](#executar-com-docker-compose) e [local](#executar-localmente), [variáveis de ambiente](#variáveis-de-ambiente) e [limitações](#limitações) |
| 4 | Diagrama de classes (UML) com as classes efetivamente implementadas | [`docs/uml/`](docs/uml/README.md): [domínio](docs/uml/classes-dominio.md), [aplicação](docs/uml/classes-aplicacao.md), [infraestrutura](docs/uml/classes-infra.md), [API](docs/uml/classes-api.md) |
| 5 | Diagrama de casos de uso (UML) com os atores e os principais casos de uso | [`docs/uml/casos-de-uso.md`](docs/uml/casos-de-uso.md) (fonte PlantUML: [`casos-de-uso.puml`](docs/uml/casos-de-uso.puml)) |
| 6 | Relatório de boas práticas de programação e de POO | [`docs/relatorio-poo.md`, "Princípios de projeto e boas práticas"](docs/relatorio-poo.md#princípios-de-projeto-e-boas-práticas), com uma tabela que liga cada prática ao código |
| 7 | Catálogo de padrões de projeto, com exemplos de código e trade-offs | [`docs/relatorio-poo.md`, "Catálogo de padrões"](docs/relatorio-poo.md#catálogo-de-padrões-presentes-no-código) (tabela Padrão / Problema / Alternativa / Trade-off, mais os padrões considerados e não adotados) |
| 8 | Relatório dos testes de software | [`docs/relatorio-testes.md`](docs/relatorio-testes.md): estratégia, ferramentas, cobertura com evidência do CI, escopo, bugs corrigidos e roteiro manual |
| 9 | Relatório dos conceitos de POO | [`docs/relatorio-poo.md`, "Conceitos de POO"](docs/relatorio-poo.md#conceitos-de-programação-orientada-a-objetos): abstração, encapsulamento, herança, polimorfismo e onde não foram aplicados de propósito |

Os itens 3 a 9 também estão em PDF, um por item, em [`docs/entrega/`](docs/entrega)
(gerados a partir destes arquivos Markdown, com os diagramas desenhados).

Documentos de apoio: [`docs/decisoes.md`](docs/decisoes.md) (decisões de modelagem),
[`docs/apis.md`](docs/apis.md) (fontes de dados) e [`docs/demo.md`](docs/demo.md)
(roteiro de demonstração).

## Requisitos

- Docker com Compose v2, **ou**
- Python ≥ 3.12 com [`uv`](https://docs.astral.sh/uv/), e Node.js ≥ 22.22 com `npm`.
- Opcional: uma conta no Hidro Webservice da ANA (`ANA_IDENTIFICADOR` / `ANA_SENHA`)
  para dados reais. Sem ela, o backend usa a fonte simulada.

## Executar com Docker Compose

Antes da primeira execução, crie o arquivo de configuração local, se ele não existir, e
suba o frontend e o backend a partir da raiz do repositório:

```bash
[ -f .env ] || cp .env.example .env
docker compose up --build
```

Para usar dados reais da ANA, preencha antes `ANA_IDENTIFICADOR` e `ANA_SENHA` no `.env`.
Com os dois em branco, o backend continua usando a fonte de exemplo fictícia.

O Compose também sobe um PostgreSQL (`db`), e o backend guarda nele estações, medições,
alertas e contas (`REPO=sql`), então os dados sobrevivem a reinícios. O banco fica no
volume `dados-postgres`; `docker compose down -v` o apaga. O backend coleta leituras
novas das estações monitoradas que já conhece e reavalia os alertas a cada
`COLETA_INTERVALO_MINUTOS` minutos (padrão `15`; `0` desliga a coleta em segundo plano).

Abra o frontend em `http://localhost:3000`. A API fica em `http://localhost:8000`, com o
healthcheck em `http://localhost:8000/health`. Pare os serviços com `Ctrl+C`; acrescente
`-d` para rodá-los em segundo plano.

## Variáveis de ambiente

Toda a configuração é feita por variáveis de ambiente; o `.env.example` lista todas. Fora
do Docker, o backend também lê um `.env` na raiz do repositório (variáveis já exportadas
têm precedência). Nunca versione o `.env`.

| Variável | Usada por | Padrão | Descrição |
|---|---|---|---|
| `FONTE` | backend | vazio | Fonte hidrológica: `ana`, `fake`/`simulada`. Vazio escolhe `ana` quando há credenciais e a simulada quando não há. Valores desconhecidos falham na inicialização |
| `CENARIO_SIMULADO` | backend | `app/infra/fontes/dados/cenario-demo.json` | JSON próprio com as estações e os perfis da fonte simulada |
| `REGRAS_ARQUIVO` | backend | vazio | JSON próprio com os limites de alerta (por exemplo, `app/infra/fontes/dados/regras-piloto-sgb-mundau.json` com a ANA) |
| `ANA_IDENTIFICADOR`, `ANA_SENHA` | backend | vazio | Credenciais do Hidro Webservice da ANA; precisam ser definidas juntas |
| `ANA_BASE_URL` | backend | `https://www.ana.gov.br/hidrowebservice/EstacoesTelemetricas` | URL base da API da ANA |
| `ANA_TIMEOUT_SEGUNDOS` | backend | `20` | Tempo limite de cada requisição à ANA, em segundos (> 0) |
| `CEMADEN_EMAIL`, `CEMADEN_SENHA` | backend | vazio | Login da Plataforma de Entrega de Dados do Cemaden; com inventário real, liga a `FonteCemaden` para as leituras das estações do Cemaden. Precisam ser definidas juntas |
| `REPO` | backend | `memoria` (`sql` no Compose e no Render) | Onde ficam estações, medições, alertas e contas |
| `DATABASE_URL` | backend | `sqlite:///tapoo.db` (Compose: o Postgres dele) | Banco usado com `REPO=sql` (esquema gerido por migrações Alembic) |
| `COLETA_INTERVALO_MINUTOS` | backend | `15` | Intervalo da coleta em segundo plano; `0` a desliga |
| `CORS_ORIGENS` | backend | `http://localhost:3000,http://localhost:5173` | Origens autorizadas a chamar a API, separadas por vírgula |
| `SESSAO_DIAS` | backend | `30` | Validade de uma sessão de login, em dias |
| `LOCAIS_POR_USUARIO` | backend | `20` | Máximo de locais salvos por conta |
| `AVISO_INTERVALO_HORAS` | backend | `6` | Intervalo mínimo entre dois avisos sobre o mesmo local |
| `CICLO_TOKEN` | backend | vazio | Segredo (32+ caracteres) que autoriza `POST /interno/ciclo`; sem ele, a rota responde 404 |
| `CANAL_EMAIL`, `SMTP_*`, `APP_URL`, `API_URL_PUBLICA`, `DESCADASTRO_SEGREDO` | backend | vazio | Avisos opcionais por email via SMTP e links de descadastro assinados (ver [Canal de email](#canal-de-email)) |
| `TEST_DATABASE_URL` | testes do backend | não definida | Roda os testes de contrato dos repositórios também contra PostgreSQL |
| `VITE_API_URL` | build do frontend | `http://localhost:8000` | URL base da API vista pelo **navegador**; embutida no build |
| `VITE_USAR_MOCKS` | build do frontend | `false` | `true` faz o frontend usar `src/mocks/*.json` em vez da API |

## Executar localmente

```bash
cd backend
uv sync --extra dev
uv run pytest -q
uv run uvicorn app.main:app --reload
```

Lint e formatação (as mesmas verificações do CI):

```bash
cd backend
uv run ruff check .
uv run ruff format .          # aplica a formatação
uv run ruff format --check .  # só confere (CI)
```

```bash
cd frontend
npm install
npm run dev
```

Por padrão, o frontend chama o servidor FastAPI (`http://localhost:8000`). Para usar as
respostas simuladas locais no desenvolvimento, defina explicitamente
`VITE_USAR_MOCKS=true` em `frontend/.env.local` ao rodar o Vite direto, ou no `.env` da
raiz ao usar o Docker Compose. A interface exibe um aviso de dados de demonstração no
modo simulado. `VITE_API_URL` é embutida no build do frontend; em implantações, aponte-a
para a URL pública da API FastAPI.

Lint, formatação e testes (as mesmas verificações do CI):

```bash
cd frontend
npm run lint
npm run format          # aplica o Prettier
npm run format:check    # só confere (CI)
npm run test:coverage   # Vitest com cobertura
```

Healthcheck da API: `http://localhost:8000/health`. Documentação interativa:
`http://localhost:8000/docs`.

A API só aceita requisições do navegador (CORS) vindas das origens em `CORS_ORIGENS`,
separadas por vírgula. Sem a variável, ela libera o frontend local
(`http://localhost:3000` e `http://localhost:5173`); em produção, defina a URL pública
do frontend, por exemplo `CORS_ORIGENS=https://tapoo.example.org`.

## Implantação

O frontend de produção roda na Vercel e o backend FastAPI roda no Render. O Render
constrói o backend a partir de `backend/Dockerfile` usando o Blueprint `render.yaml` da
raiz. O Blueprint também cria um banco Postgres no Render (`tapoo-db`) e aponta a API
para ele com `REPO=sql` e `DATABASE_URL`; as migrações são aplicadas na inicialização. Os
dois usam o plano gratuito do Render, e um Postgres gratuito expira 30 dias depois de
criado, a menos que o plano seja atualizado.

### Primeira implantação

1. Importe este repositório na Vercel e defina `frontend` como diretório raiz do
   projeto. A Vercel detecta o Vite e constrói o site estático.
2. No Render, crie um Blueprint ligado a este repositório usando o `render.yaml` da raiz.
   Informe `ANA_IDENTIFICADOR` e `ANA_SENHA` quando pedido, para usar dados reais da
   ANA, e defina `CORS_ORIGENS` com a origem de produção da Vercel (por exemplo,
   `https://tapoo.vercel.app`). Mantenha esses valores nas configurações de ambiente do
   Render.
3. Defina a variável de ambiente de produção `VITE_API_URL` da Vercel como
   `https://tapoo-api.onrender.com` e implante o frontend de novo. O Vite embute essa URL
   no frontend durante o build.
4. Confira o healthcheck da API:
   ```bash
   API_URL="https://tapoo-api.onrender.com"
   curl --fail --show-error --max-time 90 "$API_URL/health"
   ```
   A resposta deve ser HTTP 200 com `{"status":"ok"}`. A primeira requisição pode levar
   cerca de um minuto enquanto o serviço gratuito do Render acorda. Depois, use o
   frontend publicado para confirmar que ele busca estações pela API.

### Manter o ciclo de coleta rodando

O plano gratuito do Render suspende a API depois de 15 minutos sem tráfego, e a coleta
em segundo plano (e, com ela, os alertas e os avisos) para junto. O workflow `ciclo`
(`.github/workflows/ciclo.yml`) chama `POST /interno/ciclo` a cada 15 minutos. Cada
chamada acorda o serviço e roda um ciclo em segundo plano. Para ativá-lo:

1. Gere um segredo com `openssl rand -hex 32` e defina-o como `CICLO_TOKEN` no Render
   (pelo menos 32 caracteres). Sem `CICLO_TOKEN`, a rota responde 404.
2. Nas configurações do repositório no GitHub, adicione o segredo `CICLO_TOKEN` com o
   mesmo valor, a variável `API_URL` (por exemplo, `https://tapoo-api.onrender.com`) e a
   variável `CICLO_ATIVO=true`.

Manter o serviço acordado consome quase todas as 750 horas gratuitas de instância que o
Render concede por mês. O GitHub pode atrasar execuções agendadas em alguns minutos.

Para as implantações de Preview da Vercel, acrescente as origens delas a `CORS_ORIGENS`
se elas puderem chamar a API de produção, e defina `VITE_API_URL` também para o ambiente
de Preview. `CORS_ORIGENS` aceita origens exatas separadas por vírgula.

### Endereços de produção e healthcheck

| Serviço | Endereço de produção |
|---|---|
| Frontend (Vercel) | <https://mac0413-tapoo.vercel.app/> |
| API (Render) | <https://tapoo-api.onrender.com> |
| Documentação da API | <https://tapoo-api.onrender.com/docs> |
| Healthcheck da API | <https://tapoo-api.onrender.com/health> → HTTP 200, `{"status":"ok"}` |

## Arquitetura do backend

O backend segue uma arquitetura em camadas, no estilo portas e adaptadores. A visão geral,
com o frontend, as camadas, as portas e os sistemas externos num diagrama só, está em
[docs/uml/arquitetura.md](docs/uml/arquitetura.md); os diagramas de classes de cada camada
estão em [docs/uml/](docs/uml/README.md). Os conceitos de orientação a objetos, a decisão de
modelagem das estações e os padrões de projeto usados estão no
[relatório de POO](docs/relatorio-poo.md). Os testes, exemplos de refatoração e um
roteiro de validação manual estão no [relatório de testes](docs/relatorio-testes.md).
As dependências apontam para dentro: `dominio` não importa nada das outras camadas. As
decisões de modelagem (por que `Estacao` usa `TipoEstacao` em vez de subclasses e por
que `Municipio` é um objeto de valor, entre outras) estão em `docs/decisoes.md`.

| Camada | Pasta | Conteúdo |
|---|---|---|
| Domínio | `app/dominio` | Entidades, objetos de valor, regras de alerta (Strategy) |
| Aplicação | `app/aplicacao` | Portas (classes abstratas) e casos de uso |
| Infraestrutura | `app/infra` | Implementações das portas: repositórios em memória e SQL (`infra/persistencia`), fontes de dados, email e segurança |
| API | `app/api` | Rotas FastAPI, esquemas de resposta e montagem das dependências (`dependencias.py`) |

### Persistência

`REPO` escolhe onde ficam estações, medições, alertas e contas:

| `REPO` | Armazenamento | Observações |
|---|---|---|
| `memoria` (padrão fora do Compose) | Memória do processo | Perdido ao reiniciar; usado nos testes |
| `sql` (padrão no Compose) | Banco em `DATABASE_URL` | SQLAlchemy; PostgreSQL no Compose, `sqlite:///tapoo.db` quando `DATABASE_URL` está vazia |

`app/infra/persistencia/modelos_orm.py` mapeia as tabelas, e `repositorios_sql.py`
implementa as mesmas portas que os repositórios em memória (`EstacaoRepositorioSql`,
`MedicaoRepositorioSql`, `AlertaRepositorioSql`, `UsuarioRepositorioSql`,
`LocalSalvoRepositorioSql`, entre outros). As medições são gravadas com *upsert* pela
chave natural `(codigo_estacao, grandeza, data_hora_utc, origem)`, e as datas são
guardadas em UTC. As regras de alerta vêm da fonte de dados (`regras_iniciais()`): a
fonte simulada lê as estações, os perfis de medição e os limites de
`backend/app/infra/fontes/dados/cenario-demo.json`, e a fonte da ANA não traz nenhuma.
`REGRAS_ARQUIVO`, quando definida, substitui essas regras pelas do arquivo. Com fonte
real, `RegrasComPadraoDeChuva` (um Decorator do repositório de regras) acrescenta a regra
genérica de chuva pelo clima local às estações sem regra de chuva própria (ver
[Fontes de dados](#fontes-de-dados)).

O esquema é gerido por migrações Alembic em `app/infra/persistencia/migracoes/versions`.
As migrações pendentes são aplicadas na inicialização; bancos criados antes das
migrações são adotados na revisão `0001` sem perda de dados (ver `docs/decisoes.md`,
decisão 4). Depois de mudar `modelos_orm.py`, crie uma revisão a partir de `backend/` e
versione-a junto com a mudança do modelo:

```bash
uv run alembic revision --autogenerate -m "descrição curta"
uv run alembic upgrade head   # opcional: aplica à mão em DATABASE_URL
```

`tests/infra/test_migracoes.py` falha se os modelos e as migrações divergirem.

Os testes de contrato dos repositórios (`tests/infra/test_repositorios_contrato.py` e
`tests/infra/test_repositorios_usuarios_contrato.py`) rodam contra memória e SQLite, e
também contra PostgreSQL quando `TEST_DATABASE_URL` está definida, como no CI:

```bash
docker run -d --rm --name tapoo-pg -e POSTGRES_USER=tapoo -e POSTGRES_PASSWORD=tapoo \
  -e POSTGRES_DB=tapoo_teste -p 5432:5432 postgres:17-alpine
TEST_DATABASE_URL=postgresql://tapoo:tapoo@localhost:5432/tapoo_teste uv run pytest
```

### Fontes de dados

`FONTE` escolhe a fonte hidrológica: `ana` usa a API da ANA e exige
`ANA_IDENTIFICADOR` e `ANA_SENHA`; `fake` e `simulada` usam as 20 estações fictícias
900000xx do cenário JSON. `fake` continua como alias de `simulada`. Com `FONTE` vazia, o
backend escolhe a ANA quando há credenciais e a fonte simulada quando não há. Valores
desconhecidos falham na inicialização, em vez de escolher uma fonte em silêncio. Não
versione o `.env`; o `.env.example` lista as configurações disponíveis.

O inventário vem sempre dessa fonte, mas as leituras passam por `FonteRoteada`, que busca
cada uma na fonte do provedor da estação (`provedor_leituras`, `ANA` ou `CEMADEN`). As
estações operadas pelo Cemaden aparecem no inventário da ANA, mas a ANA não publica as
leituras delas; com `CEMADEN_EMAIL` e `CEMADEN_SENHA`, a `FonteCemaden` busca a chuva
dessas estações na API do Cemaden, respeitando o limite de 12 requisições por minuto.
Sem essas credenciais, elas aparecem como "leituras ainda não integradas". Detalhes em
[`docs/apis.md`](docs/apis.md) e nas decisões 10 a 12 de [`docs/decisoes.md`](docs/decisoes.md).

**Regra genérica de chuva.** Com fonte real, toda estação telemétrica que mede chuva e não
tem regra de chuva acumulada própria ganha uma `RegraChuvaPeloClima`: chuva em 24 h com
limites de atenção, alerta e emergência em 20 %, 35 % e 50 % do maior valor entre a
normal do mês e a média mensal do ano, da estação do INMET mais próxima, com pisos de 30,
50 e 80 mm (decisão 13). Esses limites são uma **heurística do HyBRo, não oficiais**, e a
página da estação os identifica como genéricos. As cotas fluviais continuam valendo só
para as estações de `REGRAS_ARQUIVO`.

`CENARIO_SIMULADO` pode apontar para um JSON próprio com as estações e os perfis
simulados. `REGRAS_ARQUIVO` aponta para um JSON com os limites de alerta; com a ANA,
use regras cujos códigos de estação existam no inventário da ANA. Sem essa variável, a
ANA começa sem nenhuma regra, para que os limites fictícios da demonstração nunca sejam
aplicados a estações reais. Um arquivo de regras tem uma lista `regras` no nível
principal, no formato de `backend/app/infra/fontes/dados/cenario-demo.json`.

Como exemplo de integração com estações reais, o repositório traz
`backend/app/infra/fontes/dados/regras-piloto-sgb-mundau.json`. Ele tem regras de cota
para oito estações da bacia do rio Mundaú, com base no relatório de atividades de 2023
do SGB/CPRM (Tabela 6). Os valores da fonte estão em metros e foram gravados no arquivo
em centímetros, como as regras de alerta exigem. Três estações não têm cota de inundação
publicada nessa tabela, então as regras delas param no nível de alerta. O JSON registra a
URL da fonte, a data de referência, os códigos das estações e os municípios junto com as
regras.

Para carregar esse conjunto opcional com a fonte da ANA, configure o `.env` da raiz e
reinicie o backend:

```dotenv
FONTE=ana
REGRAS_ARQUIVO=app/infra/fontes/dados/regras-piloto-sgb-mundau.json
```

O arquivo serve só para a fonte da ANA: com `FONTE=simulada`, o cenário de demonstração
não tem nenhuma dessas estações e o backend não sobe. A lista `estacoes_referencia`
documenta as estações e não é lida pelo backend.

Esse seed é um piloto de desenvolvimento, não um conjunto geral de limites brasileiros.
O relatório descreve a operação de 2023; confira os códigos das estações e as cotas de
referência atuais com o SGB e as Defesas Civis responsáveis antes de qualquer uso
operacional. Durante o ciclo de coleta, o backend confere os códigos configurados na ANA
e registra um aviso no log quando a ANA não reconhece algum. O relatório indica União
dos Palmares e Murici como os municípios que recebem previsões hidrológicas; as demais
estações do arquivo servem de referência de monitoramento, sem afirmar que o SGB emite
previsões municipais para todas as oito.

`FonteAna` carrega o inventário da ANA e busca as medições adotadas de uma estação
quando a rota da série temporal é chamada. O token da API fica em cache até pouco antes
de expirar. Os alertas de chuva também usam a previsão horária de precipitação do
Open-Meteo; falhas na previsão são registradas no log e não interrompem a coleta das
outras estações.

O inventário da ANA é buscado por UF na primeira listagem de estações, e não na
inicialização, para que uma resposta lenta da ANA não impeça o backend de ficar
saudável. Os inventários de UF obtidos com sucesso ficam em cache enquanto o processo
roda. O serviço não pede automaticamente as séries de todas as estações do Brasil: as
medições são buscadas sob demanda pela rota da série da estação. A resposta documentada
da ANA não traz fuso horário nas datas; o adaptador interpreta esses valores em
`America/Sao_Paulo` antes de convertê-los para UTC.

### Rotas públicas

Os dados do mapa são públicos: estas rotas não exigem conta.

| Método | Caminho | Descrição |
|---|---|---|
| GET | `/health` | Healthcheck: `{"status":"ok"}` |
| GET | `/metadados` | Fonte ativa: `{"origem_dados":"real"}` ou `"simulado"` |
| GET | `/estacoes?uf=&tipo=&apenas_telemetricas=&q=` | Lista estações, cada uma com a `severidade` atual, o `alerta` ativo, o `provedor_leituras` (`ANA`, `CEMADEN` ou nulo) e `leituras_integradas`. `q` busca no nome da estação, no município e no rio, sem diferenciar acentos nem maiúsculas; sem `uf`, busca só entre as estações já carregadas |
| GET | `/estacoes/proximas?lat=&lon=&raio_km=50` | Estações dentro de um raio, da mais próxima para a mais distante |
| GET | `/estacoes/{codigo}` | Uma estação (404 se não existir) |
| GET | `/estacoes/{codigo}/limites` | Limites das regras de alerta da estação (`atencao`, `alerta`, `emergencia`), incluindo a regra genérica de chuva quando ela se aplica; lista vazia quando a estação não tem regra |
| GET | `/estacoes/{codigo}/alertas?limite=50` | Histórico de alertas de uma estação (ativos e encerrados), do mais recente para o mais antigo |
| GET | `/estacoes/{codigo}/medicoes?grandeza=NIVEL&inicio=&fim=` | Série temporal (padrão: últimas 24 h; máximo de 31 dias; ISO 8601 com fuso). 409 quando as leituras do provedor da estação não estão integradas |
| GET | `/estacoes/{codigo}/chuva-mensal` | Chuva acumulada no mês corrente (calendário de Brasília) comparada com a normal climatológica 1991–2020 da estação do INMET mais próxima: `percentual` e `classificacao` (`SEM_DADOS`, `ABAIXO` < 80 %, `NORMAL` 80–120 %, `ACIMA` > 120 %). 400 se a estação não mede chuva |
| GET | `/alertas?uf=` | Alertas ativos, do mais grave para o menos grave (filtro opcional por `uf`) |
| GET | `/municipios/{uf}/{nome}/situacao` | Pior severidade entre as estações do município (nome comparado sem acentos nem maiúsculas; 404 se não houver nenhuma) |

### Contas e sessões

As contas são opcionais e só servem para salvar locais e receber avisos (#200). O login
abre uma sessão e devolve um token opaco, que deve ser enviado como
`Authorization: Bearer <token>`. O banco guarda só o SHA-256 do token e o hash argon2id
da senha, então o logout e a suspensão de uma conta valem na hora (ver
`docs/decisoes.md`, decisão 6). As sessões duram `SESSAO_DIAS` dias (padrão `30`); as
expiradas são apagadas pelo ciclo de coleta.

| Método | Caminho | Descrição |
|---|---|---|
| POST | `/auth/cadastro` | Cria uma conta (`nome`, `email`, `senha` com 8 a 128 caracteres) e abre uma sessão. 409 se o email já estiver em uso |
| POST | `/auth/login` | Abre uma sessão. 401 para email ou senha errados, sem dizer qual; 403 se a conta estiver suspensa |
| POST | `/auth/logout` | Encerra a sessão do token enviado (204) |
| GET | `/auth/me` | Dono da sessão (401 sem uma sessão válida) |

As rotas em `/me` pertencem à conta conectada e exigem o token. Um local salvo de outra
conta responde 404, como um id que não existe.

| Método | Caminho | Descrição |
|---|---|---|
| GET | `/me/locais` | Locais salvos, do mais antigo para o mais novo, cada um com a `situacao`: a pior severidade entre as estações dentro do raio (`severidade` é `null` quando não há nenhuma) |
| POST | `/me/locais` | Salva um local (`rotulo` com até 40 caracteres, `latitude`, `longitude`, `raio_km` até 50, padrão 10, e `nome_local` opcional). 422 acima de `LOCAIS_POR_USUARIO` locais (padrão 20) |
| GET | `/me/locais/{id}` | Um local salvo |
| PATCH | `/me/locais/{id}` | Renomeia, move (`latitude` e `longitude` juntas) ou muda o raio; só os campos enviados mudam |
| DELETE | `/me/locais/{id}` | Remove um local salvo (204) |
| GET | `/me/notificacoes` | Preferência de notificação por canal (começa desligada) |
| PUT | `/me/notificacoes/{canal}` | Liga ou desliga os avisos e define a severidade mínima (acima de `NORMAL`) |

### Avisos de alerta

Quando um ciclo de coleta abre um alerta ou aumenta sua severidade, os donos de locais
salvos dentro do raio da estação são avisados (#209). Cada pessoa recebe um aviso por
canal e por mudança de alerta, com todos os seus locais afetados, desde que a
preferência daquele canal esteja ligada e a severidade atinja o mínimo escolhido. O
mesmo alerta nunca é avisado duas vezes na mesma severidade, e cada local recebe no
máximo um aviso a cada `AVISO_INTERVALO_HORAS` horas (padrão `6`), a menos que a
severidade suba. Os avisos saem por email via SMTP (#210) quando ele está configurado, e
no log do servidor quando não está. Ver `docs/decisoes.md`, decisões 8 e 9.

#### Canal de email

A aplicação sobe normalmente sem configuração de email: os avisos vão só para o log.
Definir `SMTP_HOST` (ou `CANAL_EMAIL=smtp`) liga o email, e então estas variáveis são
obrigatórias:

| Variável | Significado |
|---|---|
| `SMTP_HOST`, `SMTP_PORTA` | Servidor SMTP; a porta padrão é 587 (`starttls`) ou 465 (`ssl`) |
| `SMTP_SEGURANCA` | `starttls` (padrão) ou `ssl`; não há modo sem criptografia |
| `SMTP_USUARIO`, `SMTP_SENHA` | Login, se o servidor exigir |
| `SMTP_REMETENTE` | Endereço do remetente, por exemplo `avisos@seu-dominio` |
| `APP_URL` | URL do frontend, para o link da página da estação |
| `API_URL_PUBLICA` | URL pública da API, para o link de descadastro |
| `DESCADASTRO_SEGREDO` | Segredo (32+ caracteres) que assina os links de descadastro |

`CANAL_EMAIL=log` mantém o email desligado mesmo com `SMTP_HOST` definido. Qualquer
provedor SMTP com TLS funciona (Brevo, Mailgun, SES ou Gmail com senha de app); o
certificado do servidor é verificado. Em desenvolvimento, deixe `SMTP_HOST` vazio e leia
os avisos no log.

Cada email lista os locais afetados com a distância até a estação, a severidade, a
estação, o horário da avaliação, a fonte dos dados, um link para a estação no app e o
aviso de que o HyBRo não substitui a Defesa Civil. Ele também traz um link de
descadastro assinado (`/notificacoes/descadastro?token=...`) e os cabeçalhos
`List-Unsubscribe`, para que os clientes de email mostrem um botão de descadastro com um
clique. Abrir o link mostra um botão de confirmação em vez de descadastrar na hora,
porque alguns antivírus de email abrem todos os links. Sem `DESCADASTRO_SEGREDO`, a
página de descadastro responde 404.

Os formatos das respostas, com parâmetros, campos e exemplos, estão em
`docs/contrato-api.md`. Os mesmos exemplos, completos, estão em
`frontend/src/mocks/*.json`, para o frontend funcionar sem o backend. Os dois são
gerados a partir da API em execução: depois de mudar uma rota ou
`backend/app/api/schemas.py`, rode `uv run python -m scripts.gerar_contrato` em
`backend/` (`tests/test_contrato.py` falha enquanto eles estiverem desatualizados).

### Normais climatológicas (INMET)

`backend/app/infra/normais/dados/inmet-1991-2020-precipitacao.json` guarda as normais
mensais de precipitação de 221 estações do INMET, tiradas das planilhas oficiais em
<https://portal.inmet.gov.br/normais> (`Normal-Climatologica-PREC.xlsx` e
`Normal-Climatologica-ESTAÇÕES.xlsx`). Para regerá-lo:

```bash
cd backend
uv run --with openpyxl python -m scripts.importar_normais_inmet PREC.xlsx ESTACOES.xlsx
```

O mês em andamento é comparado com a normal do mês inteiro, então no começo do mês a
classificação tende a ser `ABAIXO`; a comparação só usa as leituras de chuva que a API
conseguiu coletar no mês.

## Arquitetura do frontend

React 19 + Vite, React Router, Leaflet para o mapa e Tailwind CSS. O build estático é
servido pelo nginx no Docker (`frontend/nginx.conf`) e pela Vercel em produção.

| Pasta / arquivo | Conteúdo |
|---|---|
| `src/router.jsx` | Rotas: `/` (mapa), `/informacoes` (emergência e painel de alertas), `/locais` (locais salvos), `/estacoes/:codigo` (página da estação) |
| `src/App.jsx` | Estrutura da tela: barra lateral, mapa, navegação móvel, sessão e diálogos |
| `src/routes/` | Um componente por rota; `StationDetailRoute.jsx` desenha os gráficos e os limites |
| `src/components/` | Mapa (`MapView`), card de alertas, card de chuva do mês, locais salvos, diálogo da conta (`AccountDialog`) com as notificações (`NotificationSettings`), outros diálogos e o aviso da Defesa Civil |
| `src/api/cliente.js` | Único módulo que chama a API; uma função por rota, com suporte a `AbortSignal`, e o modo simulado (`VITE_USAR_MOCKS`) |
| `src/api/mocks.js`, `src/mocks/*.json` | Respostas simuladas geradas a partir da API real (`backend/scripts/gerar_contrato.py`) |
| `src/mapMarkers.js`, `src/mapSearch.js`, `src/mapData.js` | Marcadores e grupos do mapa (cor pela estação mais grave), busca de locais salvos sem acentos, e locais salvos padrão |
| `src/leituras.js`, `src/situacaoLocal.js`, `src/ufs.js` | Regras de apresentação: estação com ou sem leituras integradas (#244), situação de um local salvo e o raio das áreas sob alerta, lista de UFs |
| `src/hooks/` | `useSessao.js` (sessão da conta), `useLocaisSalvos.js` (locais salvos no navegador ou na conta, com a importação ao entrar), `useSituacaoLocais.js` (situação de cada local salvo no raio dele), `useNotificacoes.js` (notificações do navegador), `useMinhaLocalizacao.js` (localização do navegador) |
| `src/**/*.test.{js,jsx}` | Suíte automatizada de testes unitários e de componentes (Vitest + Testing Library, `npm run test:coverage`) |

## Limitações

- **Cotas de rio só para as estações-piloto.** A ANA não publica níveis de alerta. Com
  `FONTE=ana` e sem `REGRAS_ARQUIVO`, nenhuma estação tem regra de cota; o repositório
  traz um piloto de desenvolvimento (`regras-piloto-sgb-mundau.json`, oito estações da
  bacia do rio Mundaú), não um conjunto nacional de limites oficiais.
- **Limites de chuva genéricos, não oficiais.** As demais estações telemétricas com
  pluviômetro só geram alerta pela regra genérica de chuva em 24 h, calculada a partir
  das normais do INMET (decisão 13). Os percentuais e pisos são escolhas do projeto, e a
  normal usada pode ser de uma estação do INMET distante (centenas de quilômetros na
  Amazônia). Estações sem pluviômetro telemétrico e sem regra cadastrada ficam `NORMAL`.
- Cerca de 10 % das estações do Cemaden listadas pela ANA não têm correspondente na API
  do Cemaden e ficam sem leituras; o limite de requisições do Cemaden vale por processo
  do backend.
- As regras de alerta são carregadas na memória a partir da fonte configurada ou de
  `REGRAS_ARQUIVO`, em vez de ficarem em tabelas SQL.
- As estações da ANA são carregadas por UF sob demanda; uma busca sem UF só olha as
  estações já carregadas. As datas da ANA são interpretadas como `America/Sao_Paulo`.
- Só o risco de rios e chuva é coberto; deslizamentos (risco geológico) ficam fora do
  escopo.
- A comparação da chuva do mês usa só as leituras que a API conseguiu coletar e compara
  um mês em andamento com a normal do mês inteiro, então tende a indicar `ABAIXO` no
  começo do mês.
- O plano gratuito do Render dorme quando ocioso (a primeira requisição pode levar cerca
  de um minuto), e o Postgres gratuito expira 30 dias depois de criado.

## SonarQube

O workflow do GitHub Actions roda uma análise do SonarQube depois das verificações do
backend e do frontend. Configure nas definições do repositório, antes de ativar o
workflow:

- Segredo: `SONAR_TOKEN`

O nome e a chave do projeto estão em `sonar-project.properties`. O job do backend envia
`backend/coverage.xml` (`fail_under = 80` em `backend/pyproject.toml`), e o job do
frontend envia `frontend/coverage/lcov.info` (limites de 80 % em
`frontend/vite.config.js`).

## CI/CD

Pull requests e pushes para a `main` rodam as verificações e os testes do backend e, no
frontend, lint, formatação, testes com cobertura e build, além da análise do SonarCloud.
O Render constrói a imagem do backend a partir do repositório ao implantar; o CI não
publica imagens de contêiner.
