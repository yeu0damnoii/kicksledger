-- KicksLedger roles: least privilege for the app and for AI-written SQL
-- Run after 003_functions.sql: psql -d kicksledger -f db/004_roles.sql
--
--   app_rw     the API's normal connection: read and write stock and sales
--   ai_reader  runs SQL written by the language model: SELECT on three views only
--
-- Roles belong to the whole PostgreSQL server, not to one database, so they
-- survive a dropdb. They are created only if missing; the GRANTs below are
-- per database and run every time.
--
-- No passwords live in this file. Local PostgreSQL trusts local connections.
-- On a hosted database, set them from a shell, never in the repo:
--   psql "$ADMIN_DATABASE_URL" -c "\password ai_reader"

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_rw') THEN
        CREATE ROLE app_rw LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ai_reader') THEN
        CREATE ROLE ai_reader LOGIN;
    END IF;
END
$$;

-- Start from nothing, then grant only what each role needs
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM app_rw, ai_reader;
REVOKE ALL ON SCHEMA public FROM app_rw, ai_reader;
GRANT USAGE ON SCHEMA public TO app_rw, ai_reader;

-- New functions are executable by everyone (PUBLIC) by default
REVOKE EXECUTE ON FUNCTION record_sale(INT, INT, NUMERIC, NUMERIC, NUMERIC, DATE) FROM PUBLIC;


-- app_rw ------------------------------------------------------------------

GRANT SELECT, INSERT, UPDATE ON brands, models, channels, pairs TO app_rw;
-- Sales are only ever added, through record_sale()
GRANT SELECT, INSERT ON sales TO app_rw;
-- The AI log is append-only: no UPDATE, no DELETE
GRANT SELECT, INSERT ON ai_query_log TO app_rw;
GRANT SELECT ON v_pair_profit, v_inventory_age, v_monthly_summary TO app_rw;
GRANT EXECUTE ON FUNCTION record_sale(INT, INT, NUMERIC, NUMERIC, NUMERIC, DATE) TO app_rw;


-- ai_reader ---------------------------------------------------------------

-- Views run with their owner's rights, so ai_reader needs no grant on the
-- base tables behind them
GRANT SELECT ON v_pair_profit, v_inventory_age, v_monthly_summary TO ai_reader;

-- Second line of defence after the GRANTs: every transaction is read-only,
-- and any statement is cancelled after 3 seconds
ALTER ROLE ai_reader SET default_transaction_read_only = on;
ALTER ROLE ai_reader SET statement_timeout = '3s';
