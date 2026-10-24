#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
DB="${1:-ai_platform}"
DUMP="$(ls -1t backups/${DB}-*.dump | head -n 1)"
test -n "$DUMP" || { echo "no dump found"; exit 1; }
PSQL='psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER"'
run() { docker compose exec -T postgres sh -c "$1"; }
cleanup() { run "$PSQL -d postgres -c 'DROP DATABASE IF EXISTS restore_check'" >/dev/null 2>&1 || true; }
trap cleanup EXIT
cleanup
run "$PSQL -d postgres -c 'CREATE DATABASE restore_check'" >/dev/null
run 'pg_restore --no-owner -U "$POSTGRES_USER" -d restore_check' < "$DUMP"
count() { run "$PSQL -d $1 -tAc \"SELECT (SELECT count(*) FROM tenants)||','||(SELECT count(*) FROM users)||','||(SELECT count(*) FROM chunks)\""; }
A="$(count "$DB")"; B="$(count restore_check)"
echo "original: $A | restored: $B"
test "$A" = "$B" && echo "RESTORE OK" || { echo "RESTORE MISMATCH"; exit 1; }
