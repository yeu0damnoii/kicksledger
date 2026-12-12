"""Answer one question about the shop with AI-written SQL.

Used by POST /ask and by the evaluation script, so both run exactly the same
steps:
  1. the model drafts one SELECT from the prompt (layer 1)
  2. sql_guard checks it and adds a LIMIT (layer 2)
  3. it runs on a connection as ai_reader: SELECT on three views only,
     read-only transaction, 3 s statement timeout (layer 3)
  4. if PostgreSQL rejects it with an ordinary error, the model gets one
     try to fix it
Every attempt is written to ai_query_log, blocked ones included, with the
layer that blocked it in blocked_by.
"""

import time
from datetime import date
from decimal import Decimal

import psycopg
from psycopg.rows import tuple_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from app import ai_prompt
from app.ai_client import AIClient, Draft, parse_draft
from app.sql_guard import check_sql

# PostgreSQL errors that mean "ai_reader may not do this" (layer 3 said no).
# They are not mistakes the model can fix, so they get no repair try.
REFUSED_BY_DATABASE = (
    psycopg.errors.InsufficientPrivilege,    # table or function not granted
    psycopg.errors.ReadOnlySqlTransaction,   # tried to write
    psycopg.errors.QueryCanceled,            # hit the 3 s statement_timeout
)


class BadReply(Exception):
    """The model answered, but not with the JSON shape the prompt asks for."""


class Answer(BaseModel):
    question: str
    answered: bool
    explanation: str
    sql: str | None = None
    columns: list[str] = []
    rows: list[list] = []
    row_count: int = 0
    reason: str | None = None      # declined | blocked | timeout | failed
    blocked_by: str | None = None  # model | guard | database
    duration_ms: int = 0


def json_value(value):
    """Make a database value JSON friendly: Decimal -> int/float, date -> ISO text."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def run_readonly(ai_pool: ConnectionPool, sql: str) -> tuple[list[str], list[list]]:
    with ai_pool.connection() as conn:
        # Belt and braces: ai_reader is read-only by default, this makes it explicit
        conn.read_only = True
        # Rows as plain tuples: the columns are whatever the model chose
        cur = conn.cursor(row_factory=tuple_row)
        cur.execute(sql)
        columns = [c.name for c in cur.description]
        rows = [[json_value(v) for v in row] for row in cur.fetchall()]
        conn.rollback()
    return columns, rows


def answer_question(question: str, client: AIClient, pool: ConnectionPool,
                    ai_pool: ConnectionPool, today: date | None = None) -> Answer:
    """Raises AIUnavailable when the model cannot be reached, BadReply when its
    reply cannot be read. Everything else comes back as an Answer."""
    started = time.perf_counter()

    def elapsed() -> int:
        return round((time.perf_counter() - started) * 1000)

    def log(sql, blocked_by, error, row_count):
        with pool.connection() as conn:
            conn.execute(
                """
                INSERT INTO ai_query_log (question, generated_sql, blocked, blocked_by,
                                          error, row_count, duration_ms)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (question, sql, blocked_by is not None, blocked_by, error, row_count,
                 elapsed()),
            )

    def done(**fields) -> Answer:
        return Answer(question=question, duration_ms=elapsed(), **fields)

    def draft(user: str) -> Draft:
        try:
            return parse_draft(client.complete(system, user))
        except ValueError as error:
            raise BadReply(str(error)) from error

    system = ai_prompt.system_prompt(today or date.today())
    current = draft(ai_prompt.user_prompt(question))

    for attempt in (1, 2):
        if current.sql is None:
            log(None, "model", "model declined", None)
            return done(answered=False, explanation=current.explanation,
                        reason="declined", blocked_by="model")

        guard = check_sql(current.sql)
        if not guard.ok:
            log(current.sql, "guard", guard.reason, None)
            return done(answered=False, explanation=current.explanation, sql=current.sql,
                        reason="blocked", blocked_by="guard")

        try:
            columns, rows = run_readonly(ai_pool, guard.sql)
        except REFUSED_BY_DATABASE as error:
            timeout = isinstance(error, psycopg.errors.QueryCanceled)
            log(guard.sql, "database", "timeout" if timeout else error.diag.message_primary,
                None)
            return done(answered=False, explanation=current.explanation, sql=guard.sql,
                        reason="timeout" if timeout else "blocked", blocked_by="database")
        except psycopg.Error as error:
            message = error.diag.message_primary or type(error).__name__
            log(guard.sql, None, message, None)
            if attempt == 2:
                return done(answered=False, explanation=current.explanation,
                            sql=guard.sql, reason="failed")
            current = draft(ai_prompt.repair_prompt(question, guard.sql, message))
            continue

        log(guard.sql, None, None, len(rows))
        return done(answered=True, explanation=current.explanation, sql=guard.sql,
                    columns=columns, rows=rows, row_count=len(rows))
