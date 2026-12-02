#!/usr/bin/env bash
# LOCAL ONLY. Throwaway database. Order: stubs, then draft migration, then tests.
set -uo pipefail
export PATH="/opt/homebrew/opt/postgresql@16/bin:$PATH"
DB=snapclass_override_test
cd "$(dirname "$0")/../.." || exit 1
pg_isready -q || { echo "Local Postgres not running."; exit 1; }
for r in anon authenticated service_role; do
  psql -At -d postgres -c "select 1 from pg_roles where rolname='$r'" | grep -q 1 \
    || { echo "Missing local role $r."; exit 1; }
done
psql -q -d postgres -v ON_ERROR_STOP=1 -c "drop database if exists $DB" -c "create database $DB" || exit 1
psql -q -d $DB -v ON_ERROR_STOP=1 -f tests/local_pg/stubs.sql || exit 1
psql -q -d $DB -v ON_ERROR_STOP=1 -f sql/12_override_v2.sql || exit 1
psql -q -d $DB -f tests/local_pg/override_harness.sql
FAILS=$(psql -At -d $DB -c "select count(*) from harness_results where ok is not true")
COUNT=$(psql -At -d $DB -c "select count(*) from harness_results")
if [ "$FAILS" = "0" ] && [ "$COUNT" = "8" ]; then
  echo "HARNESS PASSED: 8 of 8 checks, 0 failures. Dropping $DB."
  psql -q -d postgres -c "drop database $DB"
  exit 0
fi
echo "HARNESS FAILED: $COUNT results (expected 8), $FAILS failing. Database $DB kept for inspection."
exit 1
