#!/usr/bin/env bash
# Build the schema and demo data on a hosted PostgreSQL (for example Neon).
#
#   ADMIN_DATABASE_URL='postgresql://owner:...@host/db?sslmode=require' \
#       ./scripts/init_remote_db.sh
#
# Uses the owner connection string, which stays on your machine. It only runs
# the SQL files and the seed script, which holds made-up data. Afterwards set
# passwords for the two app roles from a shell (see the end of the output).
set -euo pipefail

: "${ADMIN_DATABASE_URL:?Set ADMIN_DATABASE_URL to the owner connection string}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "This will DROP and rebuild every KicksLedger table in the target database."
read -r -p "Type 'rebuild' to continue: " answer
[ "$answer" = "rebuild" ] || { echo "Cancelled."; exit 1; }

for file in "$ROOT"/db/[0-9][0-9][0-9]_*.sql; do
    echo "    $(basename "$file")"
    PGOPTIONS="-c client_min_messages=warning" \
        psql -X -q -v ON_ERROR_STOP=1 "$ADMIN_DATABASE_URL" -f "$file"
done

echo "==> Seeding demo data (made up, no real customers)"
DATABASE_URL="$ADMIN_DATABASE_URL" "$ROOT/.venv/bin/python" "$ROOT/db/seed.py"

cat <<'MSG'

Next, set a password for each app role (psql asks for it, nothing is stored):
  psql "$ADMIN_DATABASE_URL" -c '\password app_rw'
  psql "$ADMIN_DATABASE_URL" -c '\password ai_reader'
Then create the login user:
  DATABASE_URL="$ADMIN_DATABASE_URL" .venv/bin/python scripts/create_user.py <name>
MSG
