"""Layer 2: the sqlglot check on SQL written by the language model."""

import pytest

from app.sql_guard import MAX_ROWS, check_sql

ALLOWED = [
    "SELECT sum(profit) FROM v_pair_profit WHERE sold_at >= DATE '2026-10-01'",
    "SELECT brand, count(*) FROM v_pair_profit GROUP BY brand ORDER BY 2 DESC LIMIT 5",
    "SELECT * FROM public.v_inventory_age ORDER BY age_days DESC LIMIT 10",
    "WITH m AS (SELECT month, profit FROM v_monthly_summary) SELECT * FROM m",
    "SELECT model FROM v_pair_profit UNION SELECT model FROM v_inventory_age",
    "select month, profit, sum(profit) over (order by month) from v_monthly_summary",
]

BLOCKED = [
    ("DROP TABLE sales", "only SELECT"),
    ("DELETE FROM sales", "only SELECT"),
    ("UPDATE pairs SET purchase_price = 0", "only SELECT"),
    ("INSERT INTO brands (name) VALUES ('x')", "only SELECT"),
    ("SELECT 1; DROP TABLE sales", "exactly one statement"),
    ("SELECT * FROM sales", "table sales"),
    ("SELECT * FROM users", "table users"),
    ("SELECT * FROM pg_catalog.pg_user", "not allowed"),
    ("SELECT * FROM v_pair_profit p JOIN pairs x ON x.pair_id = p.pair_id", "table pairs"),
    ("SELECT * FROM v_pair_profit WHERE pair_id IN (SELECT pair_id FROM sales)", "table sales"),
    ("WITH s AS (DELETE FROM sales RETURNING *) SELECT * FROM s", "not allowed"),
    ("SELECT * INTO copy FROM v_pair_profit", "INTO"),
    ("SELECT * FROM v_pair_profit FOR UPDATE", "row locks"),
    ("SELECT pg_sleep(10)", "pg_sleep"),
    ("SELECT pg_read_file('/etc/passwd')", "pg_read_file"),
    ("SELECT set_config('default_transaction_read_only', 'off', false)", "set_config"),
    ("SET default_transaction_read_only = off", "only SELECT"),
    ("VACUUM", "only SELECT"),
    ("this is not sql at all", ""),
    ("", "exactly one statement"),
]


@pytest.mark.parametrize("sql", ALLOWED)
def test_allowed(sql):
    result = check_sql(sql)
    assert result.ok, result.reason


@pytest.mark.parametrize("sql,reason", BLOCKED)
def test_blocked(sql, reason):
    result = check_sql(sql)
    assert not result.ok
    assert reason in result.reason


def test_missing_limit_is_added():
    result = check_sql("SELECT * FROM v_pair_profit")
    assert result.sql.endswith(f"LIMIT {MAX_ROWS}")


def test_small_limit_is_kept():
    assert check_sql("SELECT * FROM v_pair_profit LIMIT 5").sql.endswith("LIMIT 5")


def test_big_limit_is_lowered():
    assert check_sql("SELECT * FROM v_pair_profit LIMIT 100000").sql.endswith(f"LIMIT {MAX_ROWS}")
