-- KicksLedger users and login sessions
-- Run after 005_indexes.sql: psql -d kicksledger -f db/006_users.sql
--
-- Passwords are stored only as Argon2id hashes (made in Python, see app/auth.py).
-- Sessions are stored server side; the browser only holds a random token in an
-- HttpOnly cookie, and the database keeps the SHA-256 of that token, so a copy
-- of this table cannot be used to log in.

DROP TABLE IF EXISTS sessions;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    user_id       INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE CHECK (username = lower(username) AND length(username) BETWEEN 3 AND 40),
    password_hash TEXT NOT NULL CHECK (password_hash LIKE '$argon2id$%'),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY,               -- hex SHA-256 of the cookie value
    user_id    INT NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX sessions_user_id_idx ON sessions (user_id);

-- The API reads users and creates and ends sessions. It never changes a password
-- hash, and ai_reader gets nothing here.
GRANT SELECT ON users TO app_rw;
GRANT SELECT, INSERT, DELETE ON sessions TO app_rw;
