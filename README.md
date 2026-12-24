# MediGuide

Medicine reference and treatment-guidance app for pharmacists, clinicians and the public, with an
agentic pipeline that publishes cited daily updates from regulators and manufacturers.
Region: Cambodia + global. Languages: English and Khmer.

> Information, not medical advice.

Design (architecture, agent workflow, ERD, API outline):
[MediGuide architecture and schema](https://claude.ai/artifact/BCHtDtDSVTB91Uc5sQweFW)

## Try it in your browser

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/Macie-miracle/MedGuide?quickstart=1)

Click the button, sign in to GitHub and choose **Create codespace** (or **Resume**). The first
start installs everything and takes several minutes; MediGuide then opens in a new tab. If the
tab is blocked, open the **Ports** tab and click the globe next to port 3000.

This is a private trial with demo data: only you can open its address, the medicines have not
been reviewed by a pharmacist, and the AI assistant uses an offline stand-in. Sign in with
`public@demo.mediguide`, `pro@demo.mediguide`, `reviewer@demo.mediguide` or
`admin@demo.mediguide`; the password is `demo-password-123`. Keep port 3000 private, because
these passwords are public. Stop the codespace at https://github.com/codespaces when you finish.

## Status

| Step | Scope | Status |
| --- | --- | --- |
| 1 | Foundation: skeleton, Docker, 38-table schema + migration, auth, roles, CI | Done |
| 2 | Medicine, ATC, disease and treatment APIs; version history; seed data (14 ATC groups) | Done |
| 3 | Agent pipeline, source manager, review queue, audit, sample daily run | Done |
| 4 | Subscriptions, push/email, recall fast lane (15-minute target) | Done |
| 5 | AI assistant (RAG, Professional/Public modes, guardrails) | Done |
| 6 | Next.js web + admin, React Native (Expo) app | Done |
| 7 | Pharmacy stock (FEFO), final tests, deployment docs | Done |

## Layout

```
backend/            FastAPI API and the agent worker
  app/core/         settings, database, JWT, role checks, audit helper
  app/models/       SQLAlchemy models, 4 areas: catalog, treatment, pipeline, users/stock
  app/api/v1/       routes: auth, medicines, atc, diseases/treatments, review, sources,
                    pipeline runs, digest/alerts/trends, health
  app/services/     medicine versioning and review logic, language and mode helpers
  app/agents/       agent specs, versioned prompts (prompts/*.md), tools, Claude client, fake LLM
  app/pipeline/     fetchers, LangGraph graph, nodes (one per agent), runner CLI, sample data
  app/assistant/    knowledge index, embeddings, hybrid retrieval, guardrails, answer agent
  app/notify/       subscription matching, fan-out, push (Expo) and email (SMTP) delivery
  app/worker.py     scheduler: 06:00 daily run, 10-minute recall lane, 1-minute delivery
  app/seed/         starter data (ATC tree, 93 medicines, diseases, guides, sources) and loader
  app/cli/          admin commands
  alembic/          migrations (0001 initial schema, 0002 pipeline text, 0003 delivery,
                    0004 assistant)
  tests/            pytest suite, runs real migrations against PostgreSQL
frontend/core/      shared TypeScript: API client, types, English/Khmer strings, labels, formatting
frontend/web/       Next.js web app + admin (review queue, sources, pipeline runs)
frontend/mobile/    Expo React Native app (iOS, Android), push notifications
docs/sample-run/    logs and digest output from the offline sample run
docs/deployment.md  production deployment, backups, phone app release, launch checklist
.devcontainer/      one-click browser trial in GitHub Codespaces
deploy/             production Docker Compose, Caddy (HTTPS), env template, backup script
docker-compose.yml  Postgres + pgvector, Redis, MinIO, API, worker
.github/workflows/  CI: backend lint/tests/migration check/Docker build; frontend lint/types/tests/builds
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

### Demo data for the apps

```bash
python -m app.seed.demo   # refuses to run when MEDIGUIDE_ENV=production
```

Publishes the starter set, approves the sample sources, runs one offline pipeline pass with
sample feeds (no network, no API key) and builds the assistant index. It also creates four demo
users, all with the password `demo-password-123`: `admin@demo.mediguide`,
`reviewer@demo.mediguide`, `pro@demo.mediguide` and `public@demo.mediguide`.

## Web and mobile apps

Both apps use the shared code in `frontend/core`. Needs Node 22.

**Web** (`frontend/web`, Next.js). The browser never sees a token: sign-in goes through
`/api/session`, which keeps the access and refresh tokens in httpOnly cookies, and every API
call goes through `/api/mg/*`, which adds the token, refreshes it once when it expires, and
rejects cross-site writes.

```bash
cd frontend/web
cp .env.example .env.local      # MEDIGUIDE_API_URL=http://localhost:8000
npm ci && npm run dev           # http://localhost:3000
```

**Mobile** (`frontend/mobile`, Expo). Tokens are kept in the device keychain (Expo SecureStore).
The app registers for push after sign-in; a tapped alert opens the news item.

```bash
cd frontend/mobile
npm ci
EXPO_PUBLIC_API_URL=http://<your-computer-ip>:8000/api/v1 npx expo start
```

For real push notifications, create an EAS project (`npx eas init`), which fills
`extra.eas.projectId` in `app.json`, and set `MEDIGUIDE_PUSH_PROVIDER=expo` on the API.
For a phone on the same network, add the web/Expo origins to `MEDIGUIDE_CORS_ORIGINS`.

Screens: Home (daily digest and alerts), Search (filters, A to Z, interaction checker),
ATC browser, Medicine detail (with version history), Diseases and treatments, Patient-type
guides, Trends (charts with a table view), AI assistant, Settings and notifications, and for
reviewers and admins the Review queue, Source manager and Pipeline runs.

**Pharmacy stock.** Pharmacy owners and staff receive batches (batch number, expiry,
quantity), dispense, adjust counts and write off expired stock. Dispensing always takes the
batch that expires first and never uses expired stock; two tills cannot oversell a batch
(rows are locked during a change). The stock list flags expired, expiring-soon (90 days by
default), below-minimum and recalled items; a recall flag links to the published recall
notice. The phone app covers the counter tasks; members and minimums are managed on the web.

## Deploying

See [docs/deployment.md](docs/deployment.md): one-server Docker Compose with automatic HTTPS,
backups, the phone app release and a launch checklist.

## Daily agent pipeline

The worker (`python -m app.worker`, the `worker` service in Docker) runs the pipeline at
**06:00 Asia/Phnom_Penh** every day and runs a **recall fast lane every 10 minutes** that only
reads recall feeds. A Redis lock per run kind stops runs from overlapping. Admins can also start
a run with `POST /api/v1/pipeline/runs`.

```
collect -> extract -> verify -> classify -> summarize -> publish (gate) -> trend (daily only)
```

| Agent | What it does | How |
| --- | --- | --- |
| Collector | Fetches approved sources (API/JSON, RSS, web page), honours robots.txt, stores new documents, skips ones already seen (content hash) | Code |
| Extractor | Decides if a document reports a medicine event and pulls out drug, event type, region, date, recall class, key facts, regulatory fact vs marketing claim | Claude |
| Verifier | Checks every extracted field against the source text, finds duplicates and corroborating items from other sources; rules then set confidence (official = high, secondary = medium unless an official source corroborates, marketing = low) | Claude + rules |
| Classifier | Links the event to a catalogue medicine, ATC code and ICD-11 codes using two tools (`lookup_medicine`, `lookup_icd11`), and flags urgent and clinical changes. Ids and codes the model returns are checked against the database | Claude + tools |
| Summarizer | Headline, professional summary and plain-language summary in English and Khmer; no personal dosing or diagnosis | Claude |
| Publisher | The review gate. Sponsored or marketing items, clinical changes and anything below high confidence go to the pharmacist review queue. High-confidence regulatory items publish at once; urgent ones are queued as alerts and also get a post-publish check | Code |
| Trend Analyst | Weekly counts by event type, ATC group and medicine, plus a short bilingual narrative | Claude |

Every step writes an `audit_event` row with the run id, agent, model and prompt version, so any
digest entry can be traced back to its source document and model output
(`GET /api/v1/pipeline/runs/{id}` shows a run's full trail). Fetched text is treated as untrusted
data: prompts say so, inputs are wrapped in tags, model output is schema-checked, and the publish
decision is made by code, not by the model.

**Claude settings.** Model `claude-opus-5-5` with adaptive thinking, an explicit effort level per
agent, structured JSON output (`output_config.format`) and strict tools. Server-side refusal
fallbacks are switched on (`fallbacks: "default"`), so if Claude declines a request on policy
grounds the API retries it on a fallback model inside the same call; remove the `betas` and
`fallbacks` arguments in `app/agents/llm.py` if you'd rather the item just fail and be logged.
Credentials: run `ant auth login` for local development, or set `ANTHROPIC_API_KEY`.

**Sources.** `python -m app.seed.sources` adds the starting list (openFDA recalls, FDA MedWatch,
WHO Medical Product Alerts, Cambodia DDF, and two synthetic test sources) **disabled**. An admin
checks each site's robots.txt and terms, previews it with `POST /api/v1/sources/{id}/test`, then
approves it with `PATCH /api/v1/sources/{id}` (`enabled` and `robots_checked` true).

**Sample run.** [`docs/sample-run/`](docs/sample-run/) holds the log, audit trail and digest output
of an offline run against synthetic sample documents. To repeat it:

```bash
export MEDIGUIDE_LLM_PROVIDER=fake           # deterministic stand-in, no API calls
python -m app.seed.load && python -m app.seed.sources --approve
python -m app.pipeline.runner --kind daily --fixtures app/pipeline/sample_data --print-audit
```

Drop `MEDIGUIDE_LLM_PROVIDER=fake` to run the same documents through Claude.

## Alerts and subscriptions

Users subscribe in `/api/v1/me/subscriptions` to an **ATC group** (any level: `C` matches every
cardiovascular item, `C08CA` only dihydropyridines), a **brand**, a **disease** (ICD-11 code;
`BA00` also matches `BA00.x`) or a **manufacturer**, on any of `push`, `email` and `in_app`, and
can ask for urgent items only. A recall of a generic medicine also reaches subscribers to each of
its brands.

When an item is published (by the gate or by a pharmacist approving it), MediGuide works out who
matches and queues one notification per user and channel. Delivery then runs straight away at
the end of the pipeline run, and a delivery job every minute retries anything left: urgent items
go first, failures back off (30 s, 1, 2, 4 min for urgent; longer otherwise) and stop after 5
tries. A device token that the push service reports as unregistered is deleted. If a pharmacist
retracts an urgent item, anything not yet sent about it is cancelled. Several workers can run
delivery at once: rows are claimed with `SKIP LOCKED`.

Push goes through the **Expo push service** (for the React Native app in step 6); email through
**SMTP**. Both default to log-only senders, so nothing leaves a development machine until
`MEDIGUIDE_PUSH_PROVIDER=expo` and `MEDIGUIDE_EMAIL_PROVIDER=smtp` are set.

**15-minute recall target.** The recall lane polls every 10 minutes, the run takes a minute or
two, and delivery starts as soon as the run publishes. The worker logs a warning at start-up if
the poll interval leaves less than 3 minutes of the target. Tests measure time from first fetching
a recall to sending its push. Recalls held for a pharmacist (for example from a secondary source)
wait for that review, by design.

## AI assistant

`POST /api/v1/assistant/ask` answers questions **only from MediGuide's own published data**:
medicines, disease pages, patient guides, reference topics, treatment methods and the last 180
days of the Daily Digest. Every fact in an answer carries a numbered citation that links to the
MediGuide page and its original sources.

How an answer is made:

1. **Emergency check (code, before anything else).** Words such as chest pain, can't breathe,
   overdose, poisoning, seizure or suicide, in English or Khmer, get an immediate reply with the
   emergency number (119) and no model call. The Khmer word list is a draft for clinical review.
2. **Retrieval.** The question is matched against the knowledge index by vector similarity and by
   keyword (trigram) match, and the two rankings are fused. Public mode never sees chunks marked
   for professionals (dosing notes, interaction management, professional summaries).
3. **Claude** (`claude-opus-5-5`, structured output, refusal fallbacks on) answers from the
   numbered sources with a mode-specific prompt (`app/assistant/prompts/`). Public mode: plain
   language, no diagnosis, no personal doses, no advice to start or stop a medicine.
   Professional mode: concise, with the cautions the sources mention.
4. **Checks in code after the model.** Citations must point at real sources (others are removed
   and the rest renumbered); an answer that cites nothing is replaced with "not in MediGuide's
   sources"; a Public-mode answer that tells the reader to take a dose is replaced with a
   referral to their pharmacist or doctor.

Modes follow the user: anonymous and Public-role users always get Public mode. Answers include
the disclaimer. **Chats are stored only for signed-in users who turn on the
`store_chat_history` consent** (`POST /api/v1/me/consents/store_chat_history`); revoking it deletes
every stored chat. Otherwise the app sends recent turns with each question and nothing is kept.
The audit log records each answer's mode, outcome and sources used, never the question text.
Each user or IP gets 20 questions a minute.

**Knowledge index.** `python -m app.assistant.index` builds it; the worker refreshes it every hour
and after the daily run, re-embedding only chunks whose text changed. Embeddings: set
`MEDIGUIDE_EMBEDDING_PROVIDER=voyage` and `MEDIGUIDE_VOYAGE_API_KEY` for Voyage AI embeddings
(recommended). The default, `hash`, needs no service and works offline, but matches words rather
than meaning, so paraphrased questions find less. Switching provider re-embeds everything on the
next run.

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
| `GET /review/tasks?entity_type=`, `/review/tasks/{id}`, `POST .../approve`, `.../reject` | reviewer, admin | Review queue for medicine changes and held digest items; approving a digest item can carry edits to its headline and summaries |
| `GET /digest?date=` | anyone | Daily Digest for one local day: urgent items, sections by event type, sponsored items kept apart and labelled |
| `GET /digest/items/{id}` | anyone (reviewers also see held items) | One digest item with its sources |
| `GET /alerts/active?days=` | anyone | Urgent published items |
| `GET /trends/latest?period=week` | anyone (metrics: professional+) | Latest trend report |
| `GET/POST /sources`, `GET/PATCH /sources/{id}`, `POST /sources/{id}/test` | admin | Source manager |
| `POST /pipeline/runs` | admin | Start a daily or recall run |
| `GET /pipeline/runs`, `/pipeline/runs/{id}` | reviewer, admin | Run history and audit trail |
| `GET/POST /me/subscriptions`, `PATCH/DELETE /me/subscriptions/{id}` | signed in | Alert subscriptions |
| `POST /me/devices`, `DELETE /me/devices?token=` | signed in | Register or remove a push token |
| `GET /me/notifications?unread=`, `POST /me/notifications/{id}/read` | signed in | In-app alert feed |
| `POST /assistant/ask` | anyone | Ask the assistant; body `question`, optional `mode`, `lang`, `session_id`, `history` |
| `GET /assistant/sessions`, `GET/DELETE /assistant/sessions/{id}` | signed in | Stored chats (with consent) |
| `GET /me/consents`, `POST/DELETE /me/consents/{kind}` | signed in | Consents, including chat history |
| `GET /products?q=` | signed in | Products to pick when receiving stock |
| `GET/POST /pharmacies`, `GET/PATCH /pharmacies/{id}` | members (open: professional+) | Pharmacies you belong to; the creator becomes owner |
| `POST /pharmacies/{id}/members`, `DELETE .../members/{user_id}` | owner | Add staff or owners by email |
| `GET /pharmacies/{id}/stock?flag=` | members | Stock by product, batches in FEFO order, flags: expired, near_expiry, low_stock, recall |
| `POST /pharmacies/{id}/receive`, `/dispense`, `/batches/{b}/adjust`, `/write-off-expired` | members | Every change is a movement row plus an audit row |
| `GET /pharmacies/{id}/movements`, `PUT .../thresholds/{product_id}` | members, owner | Stock history; low-stock minimum and near-expiry window |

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

Frontend, in each of `frontend/core`, `frontend/web` and `frontend/mobile`:

```bash
npm ci && npm run typecheck && npm test   # web and mobile also: npm run lint
```

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `MEDIGUIDE_DATABASE_URL` | local Postgres | SQLAlchemy URL (`postgresql+psycopg://...`) |
| `MEDIGUIDE_REDIS_URL` | `redis://localhost:6379/0` | Queues and cache |
| `MEDIGUIDE_ENV` | `development` | `production` turns on start-up safety checks (secret, LLM, CORS) |
| `MEDIGUIDE_JWT_SECRET` | dev placeholder | **Must** be set to a long random value outside development |
| `MEDIGUIDE_ACCESS_TOKEN_MINUTES` | `15` | Access token lifetime |
| `MEDIGUIDE_REFRESH_TOKEN_DAYS` | `30` | Refresh token lifetime |
| `MEDIGUIDE_COUNTRY_CODE` | `KH` | Local country |
| `MEDIGUIDE_TIMEZONE` | `Asia/Phnom_Penh` | Scheduler time zone |
| `MEDIGUIDE_EMERGENCY_NUMBER` | `119` | Shown on emergency keywords (verify before launch) |
| `MEDIGUIDE_DAILY_RUN_TIME` | `06:00` | Daily pipeline time, local |
| `MEDIGUIDE_RECALL_POLL_MINUTES` | `10` | Recall fast-lane interval |
| `MEDIGUIDE_S3_ENDPOINT`, `MEDIGUIDE_S3_BUCKET` | MinIO | Raw source snapshots |
| `ANTHROPIC_API_KEY` | none | Claude API key for the agents (or use `ant auth login` locally) |
| `MEDIGUIDE_LLM_PROVIDER` | `anthropic` | `fake` = offline deterministic stand-in for tests only |
| `MEDIGUIDE_LLM_MODEL` | `claude-opus-5-5` | Model for the agents |
| `MEDIGUIDE_PUSH_PROVIDER` | `log` | `expo` to send real push notifications |
| `MEDIGUIDE_EXPO_ACCESS_TOKEN` | none | Optional, if push security is on in Expo |
| `MEDIGUIDE_EMAIL_PROVIDER` | `log` | `smtp` to send real email |
| `MEDIGUIDE_SMTP_HOST`, `_PORT`, `_USERNAME`, `_PASSWORD`, `_STARTTLS` | localhost:587 | SMTP server |
| `MEDIGUIDE_EMAIL_FROM` | placeholder | Sender address for alerts |
| `MEDIGUIDE_APP_BASE_URL` | `http://localhost:3000` | Links in emails |
| `MEDIGUIDE_ALERT_TARGET_MINUTES` | `15` | Used for the start-up budget check |
| `MEDIGUIDE_EMBEDDING_PROVIDER` | `hash` | `voyage` for Voyage AI embeddings (recommended in production) |
| `MEDIGUIDE_VOYAGE_API_KEY`, `MEDIGUIDE_VOYAGE_MODEL` | none, `voyage-3.5` | Voyage AI settings |
| `MEDIGUIDE_ASSISTANT_RATE_PER_MINUTE` | `20` | Questions per user or IP per minute |
| `MEDIGUIDE_CORS_ORIGINS` | `["http://localhost:3000"]` | Browser origins allowed to call the API (JSON list) |
| `MEDIGUIDE_API_URL` (web) | `http://localhost:8000` | Where the Next.js server reaches the API |
| `EXPO_PUBLIC_API_URL` (mobile) | `extra.apiUrl` in `app.json` | API base URL for the app, including `/api/v1` |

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
- Before enabling each monitored source, check its robots.txt and terms; confirm the FDA MedWatch
  feed URL and the DDF announcements page.
- Review the assistant's Khmer emergency words and replies with a Khmer-speaking clinician.
- Khmer summaries written by the Summarizer should be spot-checked by a Khmer-speaking pharmacist
  during the first weeks; the "Sponsored" label's Khmer wording is a draft.
- The app's Khmer interface strings (`frontend/core/src/i18n.ts` and `labels.ts`) are drafts;
  have a native speaker review them.
- Set up an EAS project for push and store builds, and an SMTP account for email.
- Check licence terms for the WHO ATC/DDD index and ICD-11 API before commercial use.
