#!/usr/bin/env bash
# Runs every time the trial starts: launch the API and the web app, then wait until both answer.
set -euo pipefail
cd "$(dirname "$0")/.."
logs=/tmp/mediguide
mkdir -p "$logs"

wait_for() { # url, name, log file
  for _ in $(seq 60); do
    curl -fsS -o /dev/null "$1" 2>/dev/null && return 0
    sleep 2
  done
  echo "$2 did not start. Last log lines:" >&2
  tail -n 40 "$3" >&2
  return 1
}

if ! curl -fsS -o /dev/null http://localhost:8000/health 2>/dev/null; then
  (cd backend && setsid nohup .venv/bin/uvicorn app.main:app --port 8000 \
    > "$logs/api.log" 2>&1 < /dev/null &)
fi
wait_for http://localhost:8000/health "The API" "$logs/api.log"

if ! curl -fsS -o /dev/null http://localhost:3000 2>/dev/null; then
  (cd frontend/web && HOSTNAME=0.0.0.0 PORT=3000 MEDIGUIDE_API_URL=http://localhost:8000 \
    setsid nohup node .next/standalone/web/server.js > "$logs/web.log" 2>&1 < /dev/null &)
fi
wait_for http://localhost:3000 "The web app" "$logs/web.log"

echo
echo "MediGuide is running. Open the Ports tab and click the globe next to port 3000."
echo "Sign in with public@demo.mediguide / demo-password-123 (demo account)."
