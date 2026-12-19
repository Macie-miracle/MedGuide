# Deploying MediGuide

This guide runs the whole system on one Linux server with Docker. That is enough for a
pharmacy chain or a national pilot. Split the database out to a managed Postgres service
when traffic or uptime needs grow; nothing in the code assumes a single server.

```
            HTTPS (Caddy, automatic certificates)
   web domain ──> web (Next.js)  ──> api (FastAPI) ──> Postgres + pgvector
   api domain ──────────────────────> api              Redis
                                       worker (06:00 daily run, 10-minute recall lane,
                                               notification delivery)
```

Files: `deploy/docker-compose.prod.yml`, `deploy/Caddyfile`, `deploy/.env.example`,
`deploy/backup.sh`, `frontend/web/Dockerfile`, `backend/Dockerfile`.

## 1. What you need

- A server with 2 vCPU, 4 GB RAM and 40 GB disk (Ubuntu 24.04 or similar), Docker Engine
  and the Docker Compose plugin, ports 80 and 443 open.
- Two DNS names pointing at the server, for example `mediguide.example.org` (web) and
  `api.mediguide.example.org` (API, used by the phone app).
- Accounts and keys: an Anthropic API key (agents and assistant), a Voyage AI key
  (assistant search), an SMTP account (alert emails) and an Expo account (push and app
  builds).

## 2. First deploy

```bash
git clone https://github.com/Macie-miracle/MedGuide.git /opt/mediguide
cd /opt/mediguide
cp deploy/.env.example deploy/.env
chmod 600 deploy/.env
# Edit deploy/.env: domains, POSTGRES_PASSWORD, MEDIGUIDE_JWT_SECRET and the API keys.
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env up -d --build
```

The API applies database migrations when it starts. It refuses to start in production with
the placeholder JWT secret, the offline test LLM or localhost CORS origins.

Then, once:

```bash
C="docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env"
$C exec api python -m app.cli.create_admin --email you@your-domain
$C exec api python -m app.seed.load        # starter medicines, as drafts with review tasks
$C exec api python -m app.seed.sources     # monitored sources, disabled until approved
```

Do not run `python -m app.seed.demo` on a production server (it refuses to anyway).

Check it works:

```bash
curl https://api.mediguide.example.org/health   # {"status":"ok"}
curl https://api.mediguide.example.org/ready    # checks the database too
```

Sign in to the web app as the admin. In **Sources**, check each source's terms and
robots.txt, then enable it. In **Review queue**, pharmacist reviewers check each starter
medicine against its cited label before it is published.

## 3. The phone app

1. `cd frontend/mobile && npx eas init` creates the Expo project and fills
   `extra.eas.projectId` in `app.json`. Commit that change.
2. Set `extra.apiUrl` in `app.json` to `https://api.mediguide.example.org/api/v1`
   (or pass `EXPO_PUBLIC_API_URL` at build time).
3. Push notifications: on Android, add the FCM credentials in the Expo dashboard; on iOS,
   EAS creates the push key when you build. Set `MEDIGUIDE_PUSH_PROVIDER=expo` on the server.
4. Build and submit: `npx eas build -p android` and `npx eas build -p ios`, then
   `npx eas submit`. Store listings need a privacy policy and the medical disclaimer.

## 4. Updating

```bash
cd /opt/mediguide && git pull
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env up -d --build
```

Take a backup first (below). Migrations run on API start; the worker waits for the API.

## 5. Backups and restore

`deploy/backup.sh` writes a compressed `pg_dump` and keeps 14 days. Schedule it from cron
and copy the backup folder off the server (another region or an S3 bucket):

```
30 2 * * * /opt/mediguide/deploy/backup.sh >> /var/log/mediguide-backup.log 2>&1
```

Restore into an empty database:

```bash
$C exec -T db pg_restore -U mediguide -d mediguide --clean --if-exists < mediguide-YYYYMMDD-HHMM.dump
```

Test a restore on a spare machine at least once before launch. The audit log is part of the
database, so it is covered by the same backup.

## 6. Watching it

- `GET /health` (process up) and `GET /ready` (database reachable): point an uptime monitor
  at both, every minute.
- Logs: `$C logs -f api worker`. Each pipeline run is listed in the web admin under
  **Pipeline runs** with its status; a `failed` or `partial` run needs a look.
- The recall lane must deliver within 15 minutes. The worker logs a warning at start-up if
  the poll interval and delivery time cannot meet that target.
- Anthropic usage and cost: the Claude Console. Set a monthly spend limit there.

## 7. Security notes

- Secrets live only in `deploy/.env` on the server (mode 600), never in git.
- Postgres and Redis are not published on any port; only Caddy listens publicly.
- The web app keeps tokens in httpOnly cookies and blocks cross-site writes. The phone app
  keeps them in the device keychain.
- Every clinical change, review decision, role change and stock movement writes an audit
  row; a database trigger stops audit rows being edited or deleted.
- Keep the server patched (`unattended-upgrades`) and allow SSH by key only.

## 8. Launch checklist

- [ ] Native Khmer speaker has reviewed the interface strings (`frontend/core/src/i18n.ts`,
      `labels.ts`), the disclaimer, the assistant's emergency words and the Sponsored label.
- [ ] Emergency number 119 confirmed for Cambodia.
- [ ] DDF/MoH source pages and the FDA/EMA/WHO feed URLs confirmed; each source's terms
      checked before it is enabled.
- [ ] Starter medicines reviewed and published by a pharmacist reviewer; legal status values
      checked against DDF registration; ICD-11 codes checked.
- [ ] Licence terms checked for the WHO ATC/DDD index and the ICD-11 API.
- [ ] Anthropic, Voyage, SMTP and Expo credentials set; a test recall alert reaches a phone
      and an inbox within 15 minutes.
- [ ] Backups scheduled, copied off the server, and one restore tested.
- [ ] Uptime monitor on `/health` and `/ready`.
- [ ] Privacy policy and terms published; consent wording reviewed.
