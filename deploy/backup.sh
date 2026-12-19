#!/bin/sh
# Nightly database backup. Run from cron on the server, for example at 02:30 local time:
#   30 2 * * * /opt/mediguide/deploy/backup.sh >> /var/log/mediguide-backup.log 2>&1
# Keeps 14 daily dumps locally; copy BACKUP_DIR off the server (e.g. to S3) as well.
set -eu
cd "$(dirname "$0")"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/mediguide}"
KEEP_DAYS="${KEEP_DAYS:-14}"
mkdir -p "$BACKUP_DIR"
file="$BACKUP_DIR/mediguide-$(date +%Y%m%d-%H%M).dump"
docker compose -f docker-compose.prod.yml --env-file .env exec -T db \
  pg_dump -U mediguide -d mediguide --format=custom > "$file"
test -s "$file"
find "$BACKUP_DIR" -name 'mediguide-*.dump' -mtime +"$KEEP_DAYS" -delete
echo "backup ok: $file"
