#!/usr/bin/env bash
# Refuses any connection string that is not the staging project.
set -euo pipefail
STAGING_REF="dktvimdhioexkxzdjqhg"
PROD_REF="qlxy"
: "${STAGING_DB_URL:?set STAGING_DB_URL at a hidden prompt, never in chat}"
case "$STAGING_DB_URL" in
  *"$PROD_REF"*) echo "REFUSED: production ref found"; exit 1 ;;
esac
case "$STAGING_DB_URL" in
  *"$STAGING_REF"*) ;;
  *) echo "REFUSED: URL does not contain the staging ref"; exit 1 ;;
esac
echo "guard passed: staging only"
