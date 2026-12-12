-- KicksLedger indexes for the dashboard filters
-- Run after 004_roles.sql: psql -d kicksledger -f db/005_indexes.sql
-- Before and after numbers: docs/benchmarks.md
--
-- Primary keys and UNIQUE columns (sales.pair_id, models.sku, ...) already
-- get an index automatically; these two are for WHERE clauses.

-- Date ranges: "sales this month", "profit last quarter"
CREATE INDEX IF NOT EXISTS sales_sold_at_idx ON sales (sold_at);

-- Stock filters: "in_stock", "listed", "returned"
CREATE INDEX IF NOT EXISTS pairs_status_idx ON pairs (status);
