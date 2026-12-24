#!/usr/bin/env bash
# Runs once when the trial is created: install, build, and load the demo data.
set -euo pipefail
cd "$(dirname "$0")/.."

# Offline demo settings with a fresh secret for this machine only (backend/.env is git-ignored).
if [ ! -f backend/.env ]; then
  cat > backend/.env <<EOF
MEDIGUIDE_ENV=development
MEDIGUIDE_JWT_SECRET=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')
MEDIGUIDE_LLM_PROVIDER=fake
EOF
fi

echo "==> Installing the API"
python3 -m venv backend/.venv
backend/.venv/bin/pip install --quiet -e backend

echo "==> Waiting for the database"
for _ in $(seq 60); do
  (exec 3<>/dev/tcp/localhost/5432) 2>/dev/null && break
  sleep 2
done

echo "==> Loading demo data"
(
  cd backend
  .venv/bin/alembic upgrade head
  .venv/bin/python -m app.seed.demo
)

echo "==> Building the web app"
export NEXT_TELEMETRY_DISABLED=1
npm --prefix frontend/web ci --no-audit --no-fund
npm --prefix frontend/web run build
# The standalone server does not include the CSS and JavaScript files; put them where it looks.
rm -rf frontend/web/.next/standalone/web/.next/static
cp -r frontend/web/.next/static frontend/web/.next/standalone/web/.next/static
