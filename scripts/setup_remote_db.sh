#!/usr/bin/env bash
# Build the schema and the demo data on a hosted database (Neon).
# Unlike reset_db.sh it never drops anything: it stops if tables already exist.
#
#   ADMIN_DATABASE_URL='postgresql://owner:...@host/db?sslmode=require' \
#       ./scripts/setup_remote_db.sh
#
# ADMIN_DATABASE_URL is the database owner's connection string. Afterwards set
# passwords for app_rw and ai_reader (see docs/deploy.md), then create a login
# with scripts/create_user.py.
set -euo pipefail

: "${ADMIN_DATABASE_URL:?Set ADMIN_DATABASE_URL to the owner connection string}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"

existing=$(psql -X -At "$ADMIN_DATABASE_URL" -c "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
if [ "$existing" != "0" ]; then
    echo "The database already has $existing tables. Refusing to continue." >&2
    exit 1
fi

for file in "$ROOT"/db/[0-9][0-9][0-9]_*.sql; do
    echo "==> $(basename "$file")"
    PGOPTIONS="-c client_min_messages=warning" psql -X -q -v ON_ERROR_STOP=1 "$ADMIN_DATABASE_URL" -f "$file"
done

echo "==> Seeding demo data"
DATABASE_URL="$ADMIN_DATABASE_URL" "$PYTHON" "$ROOT/db/seed.py"
