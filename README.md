# TaPoo — flood risk monitoring from public hydrological data

TaPoo is a web application that shows, on a map, whether rivers and rainfall near a
place are at a level that calls for attention. It reads river level, discharge and
rainfall from the stations of Brazil's national water agency (ANA), compares them with
alert thresholds, explains *why* a station is in a given situation, and points people
to the official emergency services. It was built for MAC0413 (Advanced Topics in
Object-Oriented Programming) at IME-USP.

> TaPoo does **not** replace the alerts issued by Civil Defense (Defesa Civil, phone
> 199) or by Cemaden. It is an educational project that makes public data easier to
> read.

## The problem

Floods, flash floods and landslides are the disasters that most often take lives and
homes in Brazil, and their impact falls hardest on people living in irregular,
low-income settlements:

- **8.3 million people** lived in areas at risk of floods and landslides in 2010,
  across 872 municipalities; about 1.7 million of them (20.3 %) in *aglomerados
  subnormais* (informal settlements). In Salvador, 45 % of the population lived in such
  areas. — IBGE and Cemaden, *População em Áreas de Risco no Brasil* (2018), based on
  the 2010 Census.
  [IBGE](https://www.ibge.gov.br/geociencias/informacoes-ambientais/estudos-ambientais/21538-populacao-em-areas-de-risco-no-brasil.html),
  [Agência IBGE](https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/21565-em-2010-brasil-tinha-8-3-milhoes-de-pessoas-morando-em-areas-com-risco-de-desastres-naturais.html)
- **3,620 disaster alerts** were issued by Cemaden in 2024, a record since the centre
  started operating in 2011; about 47 % concerned hydrological risks (floods, flash
  floods, inundations). More than 1,600 disaster occurrences were recorded that year.
  — [Agência Gov / MCTI, Jan. 2025](https://agenciagov.ebc.com.br/noticias/202501/cemaden-registra-recorde-de-alertas-e-mais-de-1-6-mil-ocorrencias-de-desastre-no-brasil-em-2024)
- **R$ 401.3 billion** in losses from disasters were recorded between 2013 and 2023,
  according to the National Confederation of Municipalities (CNM), which compiles the
  damage reports municipalities file in the federal **S2iD** system. CNM notes that only
  47 % of the municipalities that declared an emergency managed to record their
  economic losses in S2iD, so the real figure is higher. —
  [CNM studies](https://cnm.org.br/biblioteca/download/15657), as reported by
  [Brasil 61](https://brasil61.com/n/brasil-teve-r-401-3-bilhoes-em-prejuizos-causados-por-desastres-entre-2013-e-2023-aponta-cnm-bras239665)
- The data to follow these events is public: ANA directly operates about **4,800
  rainfall and river-gauge stations** (out of roughly 23,000 in the national
  hydrometeorological network) —
  [ANA / SNIRH metadata](https://metadados.snirh.gov.br/geonetwork/srv/api/records/f85dbf06-a869-414c-afc5-bb01869e9156).
  But it is spread across technical portals, in raw units and without context.

TaPoo's goal is to turn those public readings into something a resident can read in a
few seconds: a colour on a map, a plain-language explanation, and the phone numbers to
call.

## Features

- Map of ANA stations (Leaflet + OpenStreetMap) coloured by severity (`NORMAL`,
  `ATENCAO`, `ALERTA`, `EMERGENCIA`), with legend, UF filter and search by city,
  station or river (accent- and case-insensitive).
- Station page with river level and rainfall charts for a chosen period (up to 31
  days), alert thresholds drawn on the chart, and the current alert with the factors
  that triggered it.
- Rainfall of the current month compared with the INMET 1991–2020 climatological normal
  of the nearest INMET station.
- Active alerts panel, most severe first, and 5 km alert-area overlays on the map.
- Saved places (stored in the browser; syncing them with the optional account is #205)
  with the worst situation of stations within 5 km, browser geolocation ("My location")
  with the stations within 5–50 km, and browser or email alert notifications.
- Emergency page: 112, 190, 192, 193 and 199 as `tel:` links, health guidance from the
  Ministry of Health, and a fixed notice that the site does not replace Civil Defense.
- Background collection every `COLETA_INTERVALO_MINUTOS` minutes, alert escalation and
  closing, alert history, and a simulated data source for demos.

## Documentation

| Document | Contents |
|---|---|
| [docs/uml/](docs/uml/README.md) | UML: [use cases](docs/uml/casos-de-uso.md) and class diagrams per layer ([domain](docs/uml/classes-dominio.md), [application](docs/uml/classes-aplicacao.md), [infrastructure](docs/uml/classes-infra.md), [API](docs/uml/classes-api.md)) |
| [docs/relatorio-poo.md](docs/relatorio-poo.md) | OOP concepts, design patterns, design principles and development process |
| [docs/relatorio-testes.md](docs/relatorio-testes.md) | Tests, coverage, refactorings, bugs found and fixed, manual test checklist |
| [docs/decisoes.md](docs/decisoes.md) | Modelling decisions (`Estacao` + `TipoEstacao`, `Municipio` as a value object) |
| [docs/apis.md](docs/apis.md) | External data sources (ANA, Open-Meteo, INMET) and why they were chosen |
| [docs/contrato-api.md](docs/contrato-api.md) | API contract with examples, generated from the running API |
| [docs/demo.md](docs/demo.md) | Demo script with a guaranteed emergency scenario (`FONTE=simulada`) |
| [docs/diagramas-de-classe-ana.md](docs/diagramas-de-classe-ana.md), [docs/class-diagrams.md](docs/class-diagrams.md) | Design proposals written before the implementation (historical) |

## Delivery checklist

The nine items required by the course assignment, each with where to find it:

| # | Required item | Where |
|---|---|---|
| 1 | Complete source code, organized and versioned | This repository: [`backend/`](backend) (FastAPI, layered), [`frontend/`](frontend) (React + Vite), history and reviews in the [pull requests](https://github.com/Software-Engineering-USP/MAC0413-TaPoo/pulls?q=is%3Apr), CI in [`.github/workflows/`](.github/workflows) |
| 2 | Application running on a server, at a reachable URL | Frontend: <https://mac0413-tapoo.vercel.app/>; API: <https://tapoo-api.onrender.com> ([docs](https://tapoo-api.onrender.com/docs), [health](https://tapoo-api.onrender.com/health)); see [Production URLs](#production-urls-and-healthcheck) |
| 3 | Complete project documentation: overview, how to run, socioeconomic problem | This README: [overview](#tapoo--flood-risk-monitoring-from-public-hydrological-data), [the problem](#the-problem) with cited sources, [Docker](#run-with-docker-compose) and [local](#run-locally) execution, [environment variables](#environment-variables), [limitations](#limitations) |
| 4 | Class diagram (UML) reflecting the implemented classes | [`docs/uml/`](docs/uml/README.md): [domain](docs/uml/classes-dominio.md), [application](docs/uml/classes-aplicacao.md), [infrastructure](docs/uml/classes-infra.md), [API](docs/uml/classes-api.md) |
| 5 | Use case diagram (UML) with actors and main use cases | [`docs/uml/casos-de-uso.md`](docs/uml/casos-de-uso.md) (PlantUML source: [`casos-de-uso.puml`](docs/uml/casos-de-uso.puml)) |
| 6 | Report on programming and OOP best practices | [`docs/relatorio-poo.md`, "Princípios de projeto e boas práticas"](docs/relatorio-poo.md#princípios-de-projeto-e-boas-práticas), with a table linking each practice to the code |
| 7 | Catalogue of design patterns, with code examples and trade-offs | [`docs/relatorio-poo.md`, "Catálogo de padrões"](docs/relatorio-poo.md#catálogo-de-padrões-presentes-no-código) (Padrão / Problema / Alternativa / Trade-off table, plus patterns considered and not adopted) |
| 8 | Report on the software tests | [`docs/relatorio-testes.md`](docs/relatorio-testes.md): strategy, tools, coverage with CI evidence, scope, bugs fixed and the manual checklist |
| 9 | Report on the OOP concepts used | [`docs/relatorio-poo.md`, "Conceitos de POO"](docs/relatorio-poo.md#conceitos-de-programação-orientada-a-objetos): abstraction, encapsulation, inheritance, polymorphism, and where they were deliberately not applied |

Supporting documents: [`docs/decisoes.md`](docs/decisoes.md) (modelling decisions),
[`docs/apis.md`](docs/apis.md) (data sources) and [`docs/demo.md`](docs/demo.md) (demo
script).

## Requirements

- Docker with Compose v2, **or**
- Python ≥ 3.12 with [`uv`](https://docs.astral.sh/uv/), and Node.js ≥ 22.22 with `npm`.
- Optional: an ANA Hidro Webservice account (`ANA_IDENTIFICADOR` / `ANA_SENHA`) for real
  data. Without it the backend uses the simulated source.

## Run with Docker Compose

Before the first run, create the local configuration file if it does not exist,
then start the frontend and backend from the repository root:

```bash
[ -f .env ] || cp .env.example .env
docker compose up --build
```

To enable live ANA data, fill `ANA_IDENTIFICADOR` and `ANA_SENHA` in `.env` first.
With both blank, the backend keeps using its fictional sample source.

Compose also starts a PostgreSQL service (`db`) and the backend stores stations,
measurements and alerts there (`REPO=sql`), so data survives restarts. The database
lives in the `dados-postgres` volume; `docker compose down -v` erases it.
The backend collects new readings for the monitored stations it already knows and
re-evaluates their alerts every `COLETA_INTERVALO_MINUTOS` minutes (default `15`; `0`
turns the background collection off).

Open the frontend at `http://localhost:3000`. The API is available at `http://localhost:8000` and its health check is `http://localhost:8000/health`. Stop the services with `Ctrl+C`; add `-d` to run them in the background.

## Environment variables

All settings are environment variables; `.env.example` lists them. The backend also
reads a `.env` file at the repository root when run outside Docker (already exported
variables take precedence). Never commit `.env`.

| Variable | Used by | Default | Description |
|---|---|---|---|
| `FONTE` | backend | blank | Hydrological source: `ana`, `fake`/`simulada`. Blank picks `ana` when credentials are set, otherwise the simulated source. Unknown values fail at startup |
| `CENARIO_SIMULADO` | backend | `app/infra/fontes/dados/cenario-demo.json` | Custom JSON file for simulated stations and profiles |
| `REGRAS_ARQUIVO` | backend | blank | Custom JSON file with alert thresholds (e.g. `app/infra/fontes/dados/regras-piloto-sgb-mundau.json` for ANA) |
| `ANA_IDENTIFICADOR`, `ANA_SENHA` | backend | blank | ANA Hidro Webservice credentials; must be set together |
| `ANA_BASE_URL` | backend | `https://www.ana.gov.br/hidrowebservice/EstacoesTelemetricas` | ANA API base URL |
| `ANA_TIMEOUT_SEGUNDOS` | backend | `20` | Timeout of each ANA request, in seconds (> 0) |
| `REPO` | backend | `memoria` (`sql` in Compose and Render) | Where stations, measurements, alerts and accounts are stored |
| `DATABASE_URL` | backend | `sqlite:///tapoo.db` (Compose: its Postgres) | Database for `REPO=sql` (schema managed by Alembic migrations) |
| `COLETA_INTERVALO_MINUTOS` | backend | `15` | Background collection interval; `0` turns it off |
| `CORS_ORIGENS` | backend | `http://localhost:3000,http://localhost:5173` | Comma-separated origins allowed to call the API |
| `SESSAO_DIAS` | backend | `30` | Session lifetime in days |
| `LOCAIS_POR_USUARIO` | backend | `20` | Maximum saved places per user account |
| `AVISO_INTERVALO_HORAS` | backend | `6` | Minimum interval between repeat alert notifications for the same place |
| `CICLO_TOKEN` | backend | blank | Secret (32+ chars) authorizing `POST /interno/ciclo`; route returns 404 if unset |
| `CANAL_EMAIL`, `SMTP_*`, `APP_URL`, `API_URL_PUBLICA`, `DESCADASTRO_SEGREDO` | backend | blank | Optional SMTP email notifications and signed unsubscribe links (see [Email channel](#email-channel)) |
| `TEST_DATABASE_URL` | backend tests | unset | Runs the repository contract tests against PostgreSQL too |
| `VITE_API_URL` | frontend build | `http://localhost:8000` | API base URL as seen by the **browser**; embedded at build time |
| `VITE_USAR_MOCKS` | frontend build | `false` | `true` makes the frontend use `src/mocks/*.json` instead of the API |

## Run locally

```bash
cd backend
uv sync --extra dev
uv run pytest -q
uv run uvicorn app.main:app --reload
```

Lint and format (the same checks run in CI):

```bash
cd backend
uv run ruff check .
uv run ruff format .          # apply formatting
uv run ruff format --check .  # check only (CI)
```

```bash
cd frontend
npm install
npm run dev
```

The frontend calls the FastAPI server by default (`http://localhost:8000`). To
use local mock responses for development, explicitly set `VITE_USAR_MOCKS=true`
in `frontend/.env.local` when running Vite directly, or in the root `.env` when
using Docker Compose. The interface displays a demonstration data warning in
mock mode. `VITE_API_URL` is embedded into the frontend build; set it to the
publicly reachable FastAPI base URL for deployments.

Lint and format (the same checks run in CI):

```bash
cd frontend
npm run lint
npm run format        # apply Prettier
npm run format:check  # check only (CI)
```

API health check: `http://localhost:8000/health`. Interactive docs: `http://localhost:8000/docs`.

The API only accepts browser requests (CORS) from the origins in `CORS_ORIGENS`,
comma-separated. When unset, it allows the local frontend
(`http://localhost:3000` and `http://localhost:5173`); in production, set it to the
public frontend URL, e.g. `CORS_ORIGENS=https://tapoo.example.org`.

## Deploy

The production frontend runs on Vercel and the FastAPI backend runs on Render.
Render builds the backend from `backend/Dockerfile` using the root `render.yaml`
Blueprint.
The Blueprint also creates a Render Postgres database (`tapoo-db`) and points the
API at it with `REPO=sql` and `DATABASE_URL`; tables are created on startup. Both
use Render's free plan, and a free Postgres database expires 30 days after creation
unless it is upgraded.

### First deployment

1. Import this repository into Vercel and set the project root directory to
   `frontend`. Vercel detects Vite and builds the static site.
2. In Render, create a Blueprint connected to this repository and use its root
   `render.yaml`. Provide
   `ANA_IDENTIFICADOR` and `ANA_SENHA` when prompted to enable live ANA data, and
   set `CORS_ORIGENS` to the Vercel production origin (for example,
   `https://tapoo.vercel.app`). Keep these values in Render's environment settings.
3. Set Vercel's `VITE_API_URL` Production environment variable to
   `https://tapoo-api.onrender.com`, then redeploy the frontend. Vite embeds this
   URL into the frontend at build time.
4. Verify the API healthcheck:
   ```bash
   API_URL="https://tapoo-api.onrender.com"
   curl --fail --show-error --max-time 90 "$API_URL/health"
   ```
   It must return HTTP 200 and `{"status":"ok"}`. The first request may take
   about one minute while the free Render service wakes from an idle state. Then
   use the deployed frontend to confirm it can search stations through the API.

### Keeping the collection cycle running

Render's free plan suspends the API after 15 minutes without traffic, and the
background collection (and therefore alerts and notifications) stops with it. The
`ciclo` workflow (`.github/workflows/ciclo.yml`) calls `POST /interno/ciclo` every
15 minutes. Each call wakes the service and runs one cycle in the background. To
turn it on:

1. Generate a secret with `openssl rand -hex 32` and set it as `CICLO_TOKEN` in
   Render (at least 32 characters). Without `CICLO_TOKEN`, the route answers 404.
2. In the GitHub repository settings, add the secret `CICLO_TOKEN` with the same
   value, the variable `API_URL` (e.g. `https://tapoo-api.onrender.com`) and the
   variable `CICLO_ATIVO=true`.

Keeping the service awake uses almost all of the 750 free instance hours Render
grants per month. GitHub may delay scheduled runs by a few minutes.

For Vercel Preview deployments, add their origins to `CORS_ORIGENS` if they should
be allowed to call the production API, and set `VITE_API_URL` for the Preview
environment too. `CORS_ORIGENS` accepts comma-separated exact origins.

### Production URLs and healthcheck

| Service | Production address |
|---|---|
| Frontend (Vercel) | <https://mac0413-tapoo.vercel.app/> |
| API (Render) | <https://tapoo-api.onrender.com> |
| API documentation | <https://tapoo-api.onrender.com/docs> |
| API healthcheck | <https://tapoo-api.onrender.com/health> → HTTP 200, `{"status":"ok"}` |

## Backend architecture

The backend follows a layered architecture; the class diagrams of each layer are in
[docs/uml/](docs/uml/README.md).
The object-oriented concepts, station-modeling decision, and design patterns used by
the backend are discussed in [the POO report](docs/relatorio-poo.md).
Testing, refactoring examples, and a manual validation checklist are documented in
[the test report](docs/relatorio-testes.md).
Dependencies point inward: `dominio` imports nothing from the other layers.
Modeling decisions (why `Estacao` uses `TipoEstacao` instead of subclasses, and why
`Municipio` is a value object) are recorded in `docs/decisoes.md`.

| Layer | Folder | Contents |
|---|---|---|
| Domain | `app/dominio` | Entities, value objects, alert rules (Strategy) |
| Application | `app/aplicacao` | Ports (abstract classes) and use cases |
| Infrastructure | `app/infra` | Port implementations: in-memory and SQL repositories (`infra/persistencia`), data sources |
| API | `app/api` | FastAPI routes, response schemas, wiring (`dependencias.py`) |

### Persistence

`REPO` chooses where stations, measurements and alerts are stored:

| `REPO` | Storage | Notes |
|---|---|---|
| `memoria` (default outside compose) | Process memory | Lost on restart; used by the tests |
| `sql` (default in compose) | Database at `DATABASE_URL` | SQLAlchemy; PostgreSQL in compose, `sqlite:///tapoo.db` when `DATABASE_URL` is blank |

`app/infra/persistencia/modelos_orm.py` maps the tables and `repositorios_sql.py`
implements the same ports as the in-memory repositories (`EstacaoRepositorioSql`,
`MedicaoRepositorioSql`, `AlertaRepositorioSql`, `UsuarioRepositorioSql`,
`LocalSalvoRepositorioSql`). Measurements are upserted by their natural key
`(codigo_estacao, grandeza, data_hora_utc, origem)`, and dates are stored in UTC.
Alert rules come from the data source (`regras_iniciais()`): the simulated source reads
the stations, measurement profiles, and thresholds of
`backend/app/infra/fontes/dados/cenario-demo.json`, and the ANA source has none.
`REGRAS_ARQUIVO`, when set, replaces them with the rules of that file.

The schema is managed by Alembic migrations in
`app/infra/persistencia/migracoes/versions`. Pending migrations are applied on startup;
databases created before migrations existed are adopted at revision `0001` without
losing data (see `docs/decisoes.md`, decision 4). After changing `modelos_orm.py`,
create a revision from `backend/` and commit it with the model change:

```bash
uv run alembic revision --autogenerate -m "short description"
uv run alembic upgrade head   # optional: apply it to DATABASE_URL by hand
```

`tests/infra/test_migracoes.py` fails if the models and the migrations diverge.

The repository contract tests (`tests/infra/test_repositorios_contrato.py` and
`tests/infra/test_repositorios_usuarios_contrato.py`) run
against memory and SQLite, and also against PostgreSQL when `TEST_DATABASE_URL` is
set, as in CI:

```bash
docker run -d --rm --name tapoo-pg -e POSTGRES_USER=tapoo -e POSTGRES_PASSWORD=tapoo \
  -e POSTGRES_DB=tapoo_teste -p 5432:5432 postgres:17-alpine
TEST_DATABASE_URL=postgresql://tapoo:tapoo@localhost:5432/tapoo_teste uv run pytest
```

### Data sources

`FONTE` selects the hydrological source: `ana` uses the ANA API and requires both
`ANA_IDENTIFICADOR` and `ANA_SENHA`; `fake` and `simulada` use the 20 fictional
stations 900000xx of the JSON scenario. `fake` remains an alias for `simulada`. If `FONTE` is
blank, the backend selects ANA when credentials are present and the simulated source
otherwise. Unknown values fail at startup instead of silently choosing a source. Do
not commit `.env`; `.env.example` lists the available settings.

`CENARIO_SIMULADO` may point to a custom JSON file for the simulated stations and
profiles. `REGRAS_ARQUIVO` points to a JSON file containing alert thresholds; when
using ANA, set it to rules whose station codes match the ANA inventory. ANA starts
with no rules if this setting is blank, so the fictional demo thresholds are never
applied to real stations. A rules file contains a top-level `regras` list, following
the format in `backend/app/infra/fontes/dados/cenario-demo.json`.

For a real-station integration example, the repository includes
`backend/app/infra/fontes/dados/regras-piloto-sgb-mundau.json`. It contains cota rules
for eight stations in the Mundaú basin, based on the SGB/CPRM 2023 activity report
(Table 6). The source values are in meters and are stored in the file in centimeters,
as required by the alert rules. Three stations have no published inundation threshold
in that table, so their rules stop at the alert level. The JSON records the source URL,
reference date, station codes, and municipalities alongside the rules.

To load this optional set with the ANA source, configure the root `.env` file and restart
the backend:

```dotenv
FONTE=ana
REGRAS_ARQUIVO=app/infra/fontes/dados/regras-piloto-sgb-mundau.json
```

The file is meant for the ANA source only: with `FONTE=simulada`, the demo scenario
has none of these stations and the backend refuses to start. Its `estacoes_referencia`
list documents the stations and is not read by the backend.

The seed is a development pilot, not a general set of Brazilian thresholds. The report
describes the 2023 operating season; verify the station codes and current reference
levels with SGB and the relevant Civil Defense offices before operational use. The
backend checks configured station codes against ANA during its collection cycle and
logs a warning when ANA does not recognize one. The report identifies União dos
Palmares and Murici as the municipalities receiving hydrological forecasts; the other
stations in the file provide monitoring references, not a claim that the SGB issues
municipal forecasts for all eight.

`FonteAna` loads the ANA inventory and fetches a station's adopted measurements when
its time-series route is requested. The API token is cached until shortly before
expiration. Rainfall alerts also use hourly precipitation forecasts from Open-Meteo;
forecast failures are logged and do not stop collection for other stations.

The ANA inventory is fetched by UF on the first station-list request, not during
startup, so a slow ANA response does not prevent the backend from becoming healthy.
Successful UF inventories are cached for the lifetime of the process. The service
does not automatically request time series for every Brazilian station; measurements
are fetched on demand through the station series route. ANA timestamps omit a
timezone in the documented response; the adapter currently interprets these values
in `America/Sao_Paulo` before converting them to UTC.

### Public routes

The map data is public: these routes need no account.

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Health check: `{"status":"ok"}` |
| GET | `/metadados` | Active source: `{"origem_dados":"real"}` or `"simulado"` |
| GET | `/estacoes?uf=&tipo=&apenas_telemetricas=&q=` | List stations, each with its current `severidade` and active `alerta`. `q` searches the station name, municipality and river, ignoring accents and case; without `uf` it only searches stations already loaded |
| GET | `/estacoes/proximas?lat=&lon=&raio_km=50` | Stations within a radius, nearest first |
| GET | `/estacoes/{codigo}` | One station (404 if missing) |
| GET | `/estacoes/{codigo}/limites` | Thresholds of the station's alert rules (`atencao`, `alerta`, `emergencia`); empty list when the station has no rule |
| GET | `/estacoes/{codigo}/alertas?limite=50` | Alert history of one station (active and closed), newest first |
| GET | `/estacoes/{codigo}/medicoes?grandeza=NIVEL&inicio=&fim=` | Time series (default: last 24 h, max 31 days, ISO 8601 with timezone) |
| GET | `/estacoes/{codigo}/chuva-mensal` | Rain accumulated in the current month (Brasília calendar) compared to the 1991–2020 INMET climatological normal of the nearest INMET station: `percentual` and `classificacao` (`SEM_DADOS`, `ABAIXO` < 80%, `NORMAL` 80–120%, `ACIMA` > 120%). 400 if the station does not measure rain |
| GET | `/alertas?uf=` | Active alerts, most severe first (optional `uf` filter) |
| GET | `/municipios/{uf}/{nome}/situacao` | Worst severity among the municipality's stations (name matched ignoring accents and case; 404 if none) |

### Accounts and sessions

Accounts are optional and only needed to save places (#200). Login opens a session and
returns an opaque token; send it as `Authorization: Bearer <token>`. The database stores
only the SHA-256 of the token and the argon2id hash of the password, so logout and
account suspension take effect immediately (see `docs/decisoes.md`, decision 6).
Sessions last `SESSAO_DIAS` days (default `30`); expired ones are deleted by the
collection cycle.

| Method | Path | Description |
|---|---|---|
| POST | `/auth/cadastro` | Create an account (`nome`, `email`, `senha` with 8–128 characters) and open a session. 409 if the email is taken |
| POST | `/auth/login` | Open a session. 401 for a wrong email or password, without saying which; 403 if the account is suspended |
| POST | `/auth/logout` | End the session of the token sent (204) |
| GET | `/auth/me` | Owner of the session (401 without a valid session) |

Routes under `/me` belong to the signed-in account and require the token. A saved place
of another account answers 404, like an id that does not exist.

| Method | Path | Description |
|---|---|---|
| GET | `/me/locais` | Saved places, oldest first, each with its `situacao`: the worst severity among the stations within its radius (`severidade` is `null` when there are none) |
| POST | `/me/locais` | Save a place (`rotulo` up to 40 characters, `latitude`, `longitude`, `raio_km` up to 50, default 10, optional `nome_local`). 422 above `LOCAIS_POR_USUARIO` places (default 20) |
| GET | `/me/locais/{id}` | One saved place |
| PATCH | `/me/locais/{id}` | Rename, move (`latitude` and `longitude` together) or change the radius; only the fields sent change |
| DELETE | `/me/locais/{id}` | Remove a saved place (204) |
| GET | `/me/notificacoes` | Notification preference per channel (starts disabled) |
| PUT | `/me/notificacoes/{canal}` | Turn alerts on or off and set the minimum severity (above `NORMAL`) |

### Alert notifications

When a collection cycle opens an alert or raises its severity, the owners of saved
places within the station's radius are notified (#209). Each person gets one notice
per channel and alert change, listing all their affected places, only if the
preference for that channel is on and the severity reaches its minimum. The same
alert is never notified twice at the same severity, and each place gets at most one
notice every `AVISO_INTERVALO_HORAS` hours (default `6`) unless the severity rises.
Notices go out by email over SMTP (#210) when it is configured, and to the server log
otherwise. See `docs/decisoes.md`, decisions 8 and 9.

#### Email channel

The app starts normally without email settings: notices are only logged. Setting
`SMTP_HOST` (or `CANAL_EMAIL=smtp`) turns email on, and then these are required:

| Variable | Meaning |
|---|---|
| `SMTP_HOST`, `SMTP_PORTA` | SMTP server; the port defaults to 587 (`starttls`) or 465 (`ssl`) |
| `SMTP_SEGURANCA` | `starttls` (default) or `ssl`; there is no unencrypted mode |
| `SMTP_USUARIO`, `SMTP_SENHA` | Login, if the server asks for one |
| `SMTP_REMETENTE` | Sender address, e.g. `avisos@your-domain` |
| `APP_URL` | Frontend URL, for the link to the station page |
| `API_URL_PUBLICA` | Public API URL, for the unsubscribe link |
| `DESCADASTRO_SEGREDO` | Secret (32+ characters) that signs the unsubscribe links |

`CANAL_EMAIL=log` keeps email off even with `SMTP_HOST` set. Any SMTP provider with
TLS works (Brevo, Mailgun, SES, or Gmail with an app password); the server certificate
is verified. In development, leave `SMTP_HOST` empty and read the notices in the log.

Each email lists the affected places with their distance to the station, the
severity, the station, the time of the evaluation, the data source, a link to the
station in the app and the Civil Defense disclaimer. It also carries a signed
unsubscribe link (`/notificacoes/descadastro?token=...`) and the `List-Unsubscribe`
headers, so mail clients show a one-click "unsubscribe" button. Opening the link shows
a confirmation button instead of unsubscribing at once, because some mail scanners
open every link. Without `DESCADASTRO_SEGREDO`, the unsubscribe page answers 404.

The response formats, with parameters, fields and examples, are in
`docs/contrato-api.md`. The same examples, complete, are in `frontend/src/mocks/*.json`
so the frontend can run without the backend. Both are generated from the running API:
after changing a route or `backend/app/api/schemas.py`, run
`uv run python -m scripts.gerar_contrato` in `backend/` (`tests/test_contrato.py`
fails while they are out of date).

### Climatological normals (INMET)

`backend/app/infra/normais/dados/inmet-1991-2020-precipitacao.json` holds the monthly
precipitation normals of 221 INMET stations, taken from the official spreadsheets at
<https://portal.inmet.gov.br/normais> (`Normal-Climatologica-PREC.xlsx` and
`Normal-Climatologica-ESTAÇÕES.xlsx`). To regenerate it:

```bash
cd backend
uv run --with openpyxl python -m scripts.importar_normais_inmet PREC.xlsx ESTACOES.xlsx
```

The month in progress is compared with the full-month normal, so early in the month the
classification tends to be `ABAIXO`; the comparison only uses rain readings the API
could collect for the month.

## Frontend architecture

React 19 + Vite, React Router, Leaflet for the map and Tailwind CSS. The static build is
served by nginx in Docker (`frontend/nginx.conf`) and by Vercel in production.

| Folder / file | Contents |
|---|---|
| `src/router.jsx` | Routes: `/` (map), `/informacoes` (emergency and alerts panel), `/locais` (saved places), `/estacoes/:codigo` (station page) |
| `src/App.jsx` | Layout shell: sidebar, map, mobile navigation, saved places state (`localStorage`) and dialogs |
| `src/routes/` | One component per route; `StationDetailRoute.jsx` draws the charts and thresholds |
| `src/components/` | Map (`MapView`), alerts card, monthly rain card, saved places, dialogs, Civil Defense notice |
| `src/api/cliente.js` | The only module that calls the API; one function per route, with `AbortSignal` support, and mock mode (`VITE_USAR_MOCKS`) |
| `src/api/mocks.js`, `src/mocks/*.json` | Mock responses generated from the real API (`backend/scripts/gerar_contrato.py`) |
| `src/hooks/` | `useSituacaoLocais.js` (saved-places situation within 5 km), `useNotificacoes.js` (browser notifications), `useMinhaLocalizacao.js` (browser geolocation) |
| `src/**/*.test.{js,jsx}` | Automated unit and component test suite (Vitest + Testing Library, `npm run test:coverage`) |

## Limitations

- **Pilot alert thresholds for real ANA data.** ANA does not publish alert levels.
  With `FONTE=ana` and no `REGRAS_ARQUIVO`, stations stay `NORMAL` and `/alertas` is
  empty; the repository ships a development pilot (`regras-piloto-sgb-mundau.json`,
  eight stations in the Mundaú basin), not a national set of official thresholds.
- Alert rules are loaded into memory from the configured source or `REGRAS_ARQUIVO`
  rather than stored in SQL tables.
- ANA stations are loaded per UF on demand; a search without UF only looks at stations
  already loaded. ANA timestamps are interpreted as `America/Sao_Paulo`.
- Only river and rainfall risk is covered; landslides (geological risk) are out of scope.
- The monthly rain comparison uses only the readings the API could collect for the
  month, and compares a month in progress with a full-month normal, so it tends to read
  `ABAIXO` early in the month.
- The free Render plan sleeps when idle (the first request can take about a minute) and
  the free Postgres database expires 30 days after creation.

## SonarQube

The GitHub Actions workflow runs a SonarQube scan after the backend and frontend
checks. Configure these in the repository settings before enabling the workflow:

- Secret: `SONAR_TOKEN`

The project name and key are defined in `sonar-project.properties`. The backend job
uploads `backend/coverage.xml` (`fail_under = 80` in `backend/pyproject.toml`) and the
frontend job uploads `frontend/coverage/lcov.info` (80% thresholds in
`frontend/vite.config.js`).

## CI/CD

Pull requests and pushes to `main` run the backend checks and tests, frontend lint,
format, tests with coverage, build, and SonarCloud analysis. Render builds the backend
image from the repository when deploying; CI does not publish container images.
