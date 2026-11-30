# MAC0413---TaPoo

Initial FastAPI + React scaffold for Tapoo project

## Requirements

`uv`, `python`, `npm`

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
| Frontend (Vercel) | Pending deployment confirmation |
| API (Render) | <https://tapoo-api.onrender.com> |
| API documentation | <https://tapoo-api.onrender.com/docs> |
| API healthcheck | <https://tapoo-api.onrender.com/health> → HTTP 200, `{"status":"ok"}` |

After confirming the frontend deployment, replace its pending entry with the
actual URL.

## Backend architecture

The backend follows the layers described in `docs/diagramas-de-classe-ana.md`.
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
`ANA_IDENTIFICADOR` and `ANA_SENHA`; `fake` and `simulada` use fictional stations
9000000x from the JSON scenario. `fake` remains an alias for `simulada`. If `FONTE` is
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
| GET | `/estacoes?uf=&tipo=&apenas_telemetricas=&q=` | List stations, each with its current `severidade` and active `alerta`. `q` searches the station name, municipality and river, ignoring accents and case; without `uf` it only searches stations already loaded |
| GET | `/estacoes/proximas?lat=&lon=&raio_km=50` | Stations within a radius, nearest first |
| GET | `/estacoes/{codigo}` | One station (404 if missing) |
| GET | `/estacoes/{codigo}/alertas?limite=50` | Alert history of one station (active and closed), newest first |
| GET | `/estacoes/{codigo}/medicoes?grandeza=NIVEL&inicio=&fim=` | Time series (default: last 24 h, max 31 days, ISO 8601 with timezone) |
| GET | `/estacoes/{codigo}/chuva-mensal` | Rain accumulated in the current month (Brasília calendar) compared to the 1991–2020 INMET climatological normal of the nearest INMET station: `percentual` and `classificacao` (`ABAIXO` < 80%, `NORMAL` 80–120%, `ACIMA` > 120%). 400 if the station does not measure rain |
| GET | `/alertas` | Active alerts, most severe first |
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

## SonarQube

The GitHub Actions workflow runs a SonarQube scan after the backend and frontend
checks. Configure these in the repository settings before enabling the workflow:

- Secret: `SONAR_TOKEN`

The project name and key are defined in `sonar-project.properties`. The backend job
uploads `coverage.xml` for the scan and fails if total coverage (lines and branches)
drops below 80%. The threshold is `fail_under` in `[tool.coverage.report]` of
`backend/pyproject.toml`, so `uv run pytest --cov` enforces it locally too.

## CI/CD

Pull requests and pushes to `main` run the backend checks, frontend build, and
SonarCloud analysis. Render builds the backend image from the repository when
deploying; CI does not publish container images.
