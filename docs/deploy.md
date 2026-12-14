# Deploying KicksLedger

The database runs on Neon and the app on Render, both on free plans. The demo
uses only the fake data from `db/seed.py`.

## 1. Database on Neon

1. Create a project and a database. Copy the owner connection string; it ends
   in `?sslmode=require`.
2. Build the schema and the demo data:

   ```
   ADMIN_DATABASE_URL='postgresql://...?sslmode=require' ./scripts/setup_remote_db.sh
   ```

3. Give the two application roles a password (run in `psql "$ADMIN_DATABASE_URL"`):

   ```sql
   ALTER ROLE app_rw PASSWORD '<long random string>';
   ALTER ROLE ai_reader PASSWORD '<another long random string>';
   ```

   `app_rw` runs the API. `ai_reader` runs the SQL the model writes and can
   only SELECT from three views.
4. Create the demo login:

   ```
   DATABASE_URL='<owner connection string>' .venv/bin/python scripts/create_user.py demo
   ```

## 2. App on Render

1. New, Blueprint, pick this repository (it reads `render.yaml`).
2. Fill in the three secret values:
   - `DATABASE_URL`: the Neon host, user `app_rw`, its password, `?sslmode=require`
   - `AI_DATABASE_URL`: the same host, user `ai_reader`, its password, `?sslmode=require`
   - `GEMINI_API_KEY`: from Google AI Studio
3. Open `https://<name>.onrender.com/health`, then log in with the demo user.

The free web service sleeps after a few idle minutes, so the first request can
take up to a minute.

## 3. Tests on GitHub Actions

`.github/workflows/tests.yml` starts a PostgreSQL 16 service and runs
`pytest` on every push to `main` and on every pull request.
