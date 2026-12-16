# MediGuide

Medicine reference and treatment-guidance app for pharmacists, clinicians and the public, with an
agentic pipeline that publishes cited daily updates from regulators and manufacturers.
Region: Cambodia + global. Languages: English and Khmer.

> Information, not medical advice.

Design (architecture, agent workflow, ERD, API outline):
[MediGuide architecture and schema](https://claude.ai/artifact/BCHtDtDSVTB91Uc5sQweFW)

## Status

| Step | Scope | Status |
| --- | --- | --- |
| 1 | Foundation: skeleton, Docker, 38-table schema + migration, auth, roles, CI | Done |
| 2 | Medicine, ATC, disease and treatment APIs; version history; seed data (14 ATC groups) | Done |
| 3 | Agent pipeline, source manager, review queue, audit, sample daily run | Next |
| 4 | Subscriptions, push/email, recall fast lane (15-minute target) | |
| 5 | AI assistant (RAG, Professional/Public modes, guardrails) | |
| 6 | Next.js web + admin, React Native app | |
| 7 | Pharmacy stock (FEFO), final tests, deployment docs | |

## Layout

```
backend/            FastAPI API (and, from step 3, the agent worker)
  app/core/         settings, database, JWT, role checks, audit helper
  app/models/       SQLAlchemy models, 4 areas: catalog, treatment, pipeline, users/stock
  app/api/v1/       routes: auth, medicines, atc, diseases/treatments, review, health
  app/services/     medicine versioning and review logic, language and mode helpers
  app/seed/         starter data (ATC tree, 93 medicines, diseases, guides) and loader
  app/cli/          admin commands
  alembic/          migrations (0001 = full initial schema)
  tests/            pytest suite, runs real migrations against PostgreSQL
docker-compose.yml  Postgres + pgvector, Redis, MinIO, API
.github/workflows/  CI: lint, tests, migration drift check, Docker build
```

## Run locally with Docker

```bash
cp .env.example .env              # then set MEDIGUIDE_JWT_SECRET and MINIO_ROOT_PASSWORD
docker compose up --build
docker compose exec api python -m app.cli.create_admin --email you@example.org
```

API: http://localhost:8000, interactive docs at http://localhost:8000/docs.

## Starter data

```bash
python -m app.seed.load            # loads medicines as drafts, each with an open review task
python -m app.seed.load --publish  # development only: publish without review
```

The starter set has 93 medicines covering all 14 ATC main groups (5 to 12 each), 42 ICD-11
codes, 8 disease pages, 12 treatment methods, 12 patient-type guides and 6 reference topics.
**It is draft content written for development.** By default every medicine loads as a draft
with an open review task, so a pharmacist-reviewer must check each one against its cited label
before it is published. Legal status values and ICD-11 codes also need checking against Cambodia
DDF registration and the WHO ICD-11 browser.

## How medicine changes work

Live records are never edited directly. `POST /api/v1/medicines` and `PUT /api/v1/medicines/{id}`
(pharmacist-reviewer or admin) store the full proposed record as a review task. Another reviewer
approves or rejects it in `/api/v1/review/tasks` (nobody can approve their own proposal). Approval
applies the change, increases the version number, saves a snapshot and diff in
`medicine_version`, and writes the audit log. Every clinical statement, indication and interaction
must cite a source and a verified date, or the proposal is rejected.

## Main endpoints (all under `/api/v1`)

| Endpoint | Who | Notes |
| --- | --- | --- |
| `GET /medicines?q=&atc=&class=&form=&route=&legal_status=&technology_type=&disease=&letter=` | anyone | Search and browse, paged |
| `GET /medicines/{id}` | anyone | Detail with ATC path, brands, products, indications, statements, special populations, interactions, `sources[]`; Public mode hides dosing notes and interaction management |
| `GET /medicines/{id}/versions`, `/versions/{n}` | professional+ | Version history and snapshots |
| `POST /medicines`, `PUT /medicines/{id}` | reviewer, admin | Proposals go to review |
| `POST /interactions/check` | professional+ | Pairwise check, sorted by severity |
| `GET /atc`, `/atc/{code}`, `/atc/{code}/medicines` | anyone | ATC browser |
| `GET /diseases?q=`, `/diseases/{id}` | anyone | Overview, treatment options by goal, medicine classes, guides |
| `GET /treatment-methods`, `/patient-guides?type=`, `/reference-topics` | anyone | |
| `GET /review/tasks`, `/review/tasks/{id}`, `POST .../approve`, `.../reject` | reviewer, admin | Review queue |

Text comes back in Khmer when `Accept-Language: km` (or `?lang=km`) is sent and a Khmer value
exists; otherwise English.

## Run without Docker

Needs Python 3.12+, PostgreSQL 16 with the `pgvector` extension, and Redis.

```bash
cd backend
uv venv && . .venv/bin/activate
uv pip install -e ".[dev]"
export MEDIGUIDE_DATABASE_URL=postgresql+psycopg://mediguide:mediguide@localhost:5432/mediguide
export MEDIGUIDE_JWT_SECRET=$(python -c "import secrets; print(secrets.token_urlsafe(48))")
alembic upgrade head
uvicorn app.main:app --reload
```

## Tests

The suite migrates a separate database (`mediguide_test`) down and up, then runs API and schema tests.

```bash
cd backend
createdb mediguide_test   # once; the user needs rights to create extensions, or pre-create
                          # vector, citext and pg_trgm in that database
pytest -q
ruff check . && ruff format --check .
alembic check             # models and migrations agree
```

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `MEDIGUIDE_DATABASE_URL` | local Postgres | SQLAlchemy URL (`postgresql+psycopg://...`) |
| `MEDIGUIDE_REDIS_URL` | `redis://localhost:6379/0` | Queues and cache |
| `MEDIGUIDE_JWT_SECRET` | dev placeholder | **Must** be set to a long random value outside development |
| `MEDIGUIDE_ACCESS_TOKEN_MINUTES` | `15` | Access token lifetime |
| `MEDIGUIDE_REFRESH_TOKEN_DAYS` | `30` | Refresh token lifetime |
| `MEDIGUIDE_COUNTRY_CODE` | `KH` | Local country |
| `MEDIGUIDE_TIMEZONE` | `Asia/Phnom_Penh` | Scheduler time zone |
| `MEDIGUIDE_EMERGENCY_NUMBER` | `119` | Shown on emergency keywords (verify before launch) |
| `MEDIGUIDE_DAILY_RUN_TIME` | `06:00` | Daily pipeline time, local |
| `MEDIGUIDE_RECALL_POLL_MINUTES` | `10` | Recall fast-lane interval |
| `MEDIGUIDE_S3_ENDPOINT`, `MEDIGUIDE_S3_BUCKET` | MinIO | Raw source snapshots |
| `ANTHROPIC_API_KEY` | none | Agents and assistant (from step 3) |

## Roles

| Role | Can |
| --- | --- |
| `public` | Read public content; default for self-registration; Public mode only |
| `professional` | Professional mode, version history, interaction checker, trends |
| `pharmacist_reviewer` | Everything above + review queue decisions |
| `admin` | Everything, including roles, sources and pipeline runs |

Only an admin can change roles (`PATCH /api/v1/users/{id}/role`); each change is written to the
append-only `audit_event` table, which a database trigger protects from updates and deletes.

## Open items before launch

- Khmer disclaimer text is a draft translation; have a native-speaking pharmacist review it.
- Confirm emergency number 119 and the DDF/MoH source pages.
- Check licence terms for the WHO ATC/DDD index and ICD-11 API before commercial use.
