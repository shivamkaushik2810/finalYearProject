#!/usr/bin/env bash
# Applies the generated structure to snapclass_local only.
set -euo pipefail
export PATH="/opt/homebrew/opt/postgresql@16/bin:$PATH"
DB="${1:-snapclass_local}"
if [ "$DB" != "snapclass_local" ]; then echo "REFUSED: only snapclass_local is allowed"; exit 1; fi
if env | grep -q "qlxy"; then echo "REFUSED: environment mentions the production ref"; exit 1; fi
psql -d "$DB" -v ON_ERROR_STOP=1 -f tests/local_pg/prod_structure.sql
echo "structure applied to $DB"
