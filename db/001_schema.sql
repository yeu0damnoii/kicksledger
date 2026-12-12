-- KicksLedger schema: six tables, see docs/erd.md
-- Run: psql -d kicksledger -f db/001_schema.sql

-- Drop children before parents so the script can be re-run
DROP TABLE IF EXISTS sales CASCADE;
DROP TABLE IF EXISTS pairs CASCADE;
DROP TABLE IF EXISTS models CASCADE;
DROP TABLE IF EXISTS channels CASCADE;
DROP TABLE IF EXISTS brands CASCADE;
DROP TABLE IF EXISTS ai_query_log CASCADE;

CREATE TABLE brands (
    brand_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name     TEXT NOT NULL UNIQUE
);

CREATE TABLE channels (
    channel_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE
);

CREATE TABLE models (
    model_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    brand_id INT NOT NULL REFERENCES brands (brand_id),
    name     TEXT NOT NULL,
    colorway TEXT,
    sku      TEXT NOT NULL UNIQUE
);

-- One row per physical pair of shoes
CREATE TABLE pairs (
    pair_id        INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_id       INT NOT NULL REFERENCES models (model_id),
    size           NUMERIC(4, 1) NOT NULL CHECK (size > 0),
    condition      TEXT NOT NULL,
    purchase_price NUMERIC(10, 2) NOT NULL CHECK (purchase_price >= 0),
    purchased_at   DATE NOT NULL,
    source         TEXT,
    status         TEXT NOT NULL DEFAULT 'in_stock'
                   CHECK (status IN ('in_stock', 'listed', 'sold', 'returned'))
);

-- UNIQUE pair_id: a pair can be sold at most once
CREATE TABLE sales (
    sale_id    INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pair_id    INT NOT NULL UNIQUE REFERENCES pairs (pair_id),
    channel_id INT NOT NULL REFERENCES channels (channel_id),
    sale_price NUMERIC(10, 2) NOT NULL CHECK (sale_price >= 0),
    fee        NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (fee >= 0),
    shipping   NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (shipping >= 0),
    sold_at    DATE NOT NULL
);

CREATE TABLE ai_query_log (
    log_id        INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    asked_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    question      TEXT NOT NULL,
    generated_sql TEXT,
    blocked       BOOLEAN NOT NULL DEFAULT false,
    error         TEXT,
    row_count     INT,
    duration_ms   INT
);
