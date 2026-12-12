"""Database rules: record_sale() and the two roles."""

import threading

import psycopg
import pytest
from psycopg import errors

SELL = "SELECT record_sale(%s, 1, 150, 10, 12, CURRENT_DATE)"


def pair_status(admin, pair_id):
    return admin.execute(
        "SELECT status FROM pairs WHERE pair_id = %s", (pair_id,)
    ).fetchone()[0]


# record_sale ---------------------------------------------------------------


def test_record_sale_inserts_sale_and_marks_pair_sold(admin, new_pair):
    sale_id = admin.execute(SELL, (new_pair,)).fetchone()[0]

    row = admin.execute(
        "SELECT pair_id, sale_price FROM sales WHERE sale_id = %s", (sale_id,)
    ).fetchone()
    assert row[0] == new_pair
    assert row[1] == 150
    assert pair_status(admin, new_pair) == "sold"


def test_selling_the_same_pair_twice_fails(admin, new_pair):
    admin.execute(SELL, (new_pair,))
    with pytest.raises(errors.ObjectNotInPrerequisiteState, match="cannot be sold"):
        admin.execute(SELL, (new_pair,))

    count = admin.execute(
        "SELECT count(*) FROM sales WHERE pair_id = %s", (new_pair,)
    ).fetchone()[0]
    assert count == 1


def test_unknown_pair_fails(admin):
    with pytest.raises(errors.NoDataFound):
        admin.execute(SELL, (999_999,))


def test_sale_before_purchase_date_fails(admin, new_pair):
    with pytest.raises(errors.InvalidParameterValue):
        admin.execute(
            "SELECT record_sale(%s, 1, 150, 0, 0, CURRENT_DATE - 365)", (new_pair,)
        )
    assert pair_status(admin, new_pair) == "in_stock"


def test_failed_insert_rolls_back_the_whole_sale(admin, new_pair):
    # The negative price breaks a CHECK on sales; the status change must not stay
    with pytest.raises(errors.CheckViolation):
        admin.execute("SELECT record_sale(%s, 1, -5)", (new_pair,))
    assert pair_status(admin, new_pair) == "in_stock"


def test_two_sales_at_the_same_moment_only_one_wins(connect, new_pair):
    first = connect()
    second = connect()

    # First sale holds the row lock because its transaction is still open
    first.execute(SELL, (new_pair,))

    result = {}

    def sell_again():
        try:
            second.execute(SELL, (new_pair,))
            second.commit()
            result["outcome"] = "sold"
        except psycopg.Error as exc:
            second.rollback()
            result["outcome"] = type(exc)

    worker = threading.Thread(target=sell_again)
    worker.start()
    worker.join(timeout=1)
    assert worker.is_alive(), "second sale should wait for the first one's lock"

    first.commit()
    worker.join(timeout=5)
    assert result["outcome"] is errors.ObjectNotInPrerequisiteState


# app_rw --------------------------------------------------------------------


def test_app_rw_can_record_a_sale(connect, admin, new_pair):
    app = connect(user="app_rw")
    app.execute(SELL, (new_pair,))
    app.commit()
    assert pair_status(admin, new_pair) == "sold"


def test_app_rw_cannot_delete_sales(connect):
    app = connect(user="app_rw")
    with pytest.raises(errors.InsufficientPrivilege):
        app.execute("DELETE FROM sales")


def test_app_rw_cannot_edit_the_ai_log(connect):
    app = connect(user="app_rw")
    app.execute("INSERT INTO ai_query_log (question) VALUES ('test')")
    with pytest.raises(errors.InsufficientPrivilege):
        app.execute("UPDATE ai_query_log SET question = 'changed'")


# ai_reader -----------------------------------------------------------------


@pytest.mark.parametrize("view", ["v_pair_profit", "v_inventory_age", "v_monthly_summary"])
def test_ai_reader_can_read_the_views(connect, view):
    ai = connect(user="ai_reader")
    count = ai.execute(f"SELECT count(*) FROM {view}").fetchone()[0]
    assert count > 0


@pytest.mark.parametrize("table", ["sales", "pairs", "ai_query_log"])
def test_ai_reader_cannot_read_base_tables(connect, table):
    ai = connect(user="ai_reader")
    with pytest.raises(errors.InsufficientPrivilege):
        ai.execute(f"SELECT * FROM {table}")


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO brands (name) VALUES ('Fake Brand')",
        "UPDATE pairs SET purchase_price = 0",
        "DELETE FROM sales",
        "DROP TABLE sales",
        "SELECT record_sale(1, 1, 100)",
    ],
)
def test_ai_reader_cannot_write(connect, statement):
    ai = connect(user="ai_reader")
    with pytest.raises((errors.InsufficientPrivilege, errors.ReadOnlySqlTransaction)):
        ai.execute(statement)


def test_ai_reader_sessions_are_read_only(connect):
    ai = connect(user="ai_reader")
    assert ai.execute("SHOW default_transaction_read_only").fetchone()[0] == "on"
    assert ai.execute("SHOW statement_timeout").fetchone()[0] == "3s"


def test_ai_reader_slow_query_is_cancelled(connect):
    ai = connect(user="ai_reader")
    with pytest.raises(errors.QueryCanceled):
        ai.execute("SELECT pg_sleep(5)")
