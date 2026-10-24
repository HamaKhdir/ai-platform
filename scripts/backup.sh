#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
DB="${1:-ai_platform}"
mkdir -p backups
OUT="backups/${DB}-$(date +%Y%m%d-%H%M%S).dump"
docker compose exec -T postgres sh -c "pg_dump -Fc -U \"\$POSTGRES_USER\" -d $DB" > "$OUT"
test -s "$OUT" || { echo "backup is empty, removing"; rm -f "$OUT"; exit 1; }
chmod 600 "$OUT"
ls -1t backups/${DB}-*.dump | tail -n +8 | xargs -r rm -f
echo "backup written: $OUT ($(wc -c < "$OUT" | tr -d ' ') bytes)"
