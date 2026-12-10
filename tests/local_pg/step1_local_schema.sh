#!/usr/bin/env bash
# Step 1: create the local database and roles, generate and apply the structure.
set -euo pipefail
export PATH="/opt/homebrew/opt/postgresql@16/bin:$PATH"
createdb snapclass_local 2>/dev/null || true
psql -d snapclass_local -v ON_ERROR_STOP=1 -c "
do \$\$ begin
  if not exists (select 1 from pg_roles where rolname='anon') then create role anon nologin; end if;
  if not exists (select 1 from pg_roles where rolname='authenticated') then create role authenticated nologin; end if;
  if not exists (select 1 from pg_roles where rolname='service_role') then create role service_role nologin; end if;
end \$\$;"
python3 tests/local_pg/build_structure.py
bash tests/local_pg/apply_local.sh snapclass_local
psql -d snapclass_local -c "\dt"
