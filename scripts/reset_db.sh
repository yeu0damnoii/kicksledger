#!/usr/bin/env bash
# Rebuild the local database from scratch: drop, create, schema, seed.
# Usage: ./scripts/reset_db.sh            (uses database "kicksledger")
#        DB_NAME=other ./scripts/reset_db.sh
set -euo pipefail

DB_NAME="${DB_NAME:-kicksledger}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="$ROOT/.venv/bin/python"

if [ ! -x "$PYTHON" ]; then
    echo "No virtual environment found. Run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
    exit 1
fi

echo "==> Dropping and creating $DB_NAME"
# --force closes other open connections (psql sessions, the API) first
dropdb --if-exists --force "$DB_NAME"
createdb "$DB_NAME"

echo "==> Applying schema"
for file in "$ROOT"/db/[0-9][0-9][0-9]_*.sql; do
    echo "    $(basename "$file")"
    PGOPTIONS="-c client_min_messages=warning" psql -X -q -v ON_ERROR_STOP=1 -d "$DB_NAME" -f "$file"
done

echo "==> Seeding"
DATABASE_URL="dbname=$DB_NAME" "$PYTHON" "$ROOT/db/seed.py"

echo "==> Done"
