#!/usr/bin/env bash
# Loads a schema-only file into the STAGING project only. Runs the guard first.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${STAGING_DB_URL:?set STAGING_DB_URL at a hidden prompt}"
bash tests/staging/guard.sh
SCHEMA_FILE="${1:-schema_public.sql}"
[ -f "$SCHEMA_FILE" ] || { echo "missing $SCHEMA_FILE"; exit 1; }
psql "$STAGING_DB_URL" -v ON_ERROR_STOP=1 -f "$SCHEMA_FILE"
psql "$STAGING_DB_URL" -tAc "select count(*) from information_schema.tables where table_schema = 'public';"
echo "structure loaded into staging"
