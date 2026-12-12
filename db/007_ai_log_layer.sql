-- Record which of the three safety layers stopped an AI question
-- Run after 006_users.sql: psql -d kicksledger -f db/007_ai_log_layer.sql
--
--   model     the model itself declined (layer 1, the prompt)
--   guard     sqlglot rejected the SQL (layer 2)
--   database  PostgreSQL refused it as ai_reader: no privilege,
--             read-only transaction, or the 3 s timeout (layer 3)
-- NULL means nothing blocked the question.

ALTER TABLE ai_query_log
    ADD COLUMN blocked_by TEXT
        CHECK (blocked_by IN ('model', 'guard', 'database')),
    ADD CONSTRAINT ai_query_log_blocked_matches
        CHECK (blocked = (blocked_by IS NOT NULL));

CREATE INDEX ai_query_log_asked_at_idx ON ai_query_log (asked_at);
