"""POST /ask: answer a question about the shop with AI-written SQL.

Flow for one question:
  1. the model drafts one SELECT from the prompt (layer 1)
  2. sql_guard checks it and adds a LIMIT (layer 2)
  3. it runs on a connection as ai_reader: SELECT on three views only,
     read-only transaction, 3 s statement timeout (layer 3)
  4. if PostgreSQL rejects it, the model gets one try to fix it
Every attempt is written to ai_query_log, blocked ones included, with the
layer that blocked it in blocked_by.
"""

import time
from datetime import date
from decimal import Decimal

import psycopg
from fastapi import APIRouter, HTTPException, Request
from psycopg.rows import tuple_row
from pydantic import BaseModel, Field

from app import ai_prompt
from app.ai_client import AIUnavailable, Draft, parse_draft
from app.sql_guard import check_sql

router = APIRouter(prefix="/ask", tags=["ask"])

# PostgreSQL errors that mean "ai_reader may not do this" (layer 3 said no).
# They are not mistakes the model can fix, so they get no repair try.
REFUSED_BY_DATABASE = (
    psycopg.errors.InsufficientPrivilege,    # table or function not granted
    psycopg.errors.ReadOnlySqlTransaction,   # tried to write
    psycopg.errors.QueryCanceled,            # hit the 3 s statement_timeout
)


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=300)


class AskOut(BaseModel):
    question: str
    answered: bool
    explanation: str
    sql: str | None = None
    columns: list[str] = []
    rows: list[list] = []
    row_count: int = 0
    reason: str | None = None  # declined | blocked | timeout | failed
    blocked_by: str | None = None  # model | guard | database
    duration_ms: int = 0


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _log(request: Request, question: str, sql: str | None, blocked_by: str | None,
         error: str | None, row_count: int | None, started: float) -> None:
    with request.app.state.pool.connection() as conn:
        conn.execute(
            """
            INSERT INTO ai_query_log
                (question, generated_sql, blocked, blocked_by, error, row_count, duration_ms)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (question, sql, blocked_by is not None, blocked_by, error, row_count,
             _elapsed_ms(started)),
        )


def _draft(client, system: str, user: str) -> Draft:
    try:
        return parse_draft(client.complete(system, user))
    except AIUnavailable as error:
        raise HTTPException(503, "Trợ lý AI đang không trả lời, thử lại sau.") from error
    except ValueError as error:
        raise HTTPException(502, "Trợ lý AI trả lời sai định dạng, thử hỏi lại.") from error


def _run(request: Request, sql: str) -> tuple[list[str], list[list]]:
    with request.app.state.ai_pool.connection() as conn:
        # Belt and braces: ai_reader is read-only by default, this makes it explicit
        conn.read_only = True
        # Rows as plain tuples: the columns are whatever the model chose
        cur = conn.cursor(row_factory=tuple_row)
        cur.execute(sql)
        columns = [c.name for c in cur.description]
        rows = [[_json_value(v) for v in row] for row in cur.fetchall()]
        conn.rollback()
    return columns, rows


def _json_value(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


@router.post("", response_model=AskOut)
def ask(body: AskIn, request: Request):
    client = request.app.state.ai_client
    if client is None:
        raise HTTPException(503, "Chưa cấu hình trợ lý AI trên máy chủ.")

    question = body.question.strip()
    started = time.perf_counter()
    system = ai_prompt.system_prompt(date.today())
    draft = _draft(client, system, ai_prompt.user_prompt(question))

    for attempt in (1, 2):
        if draft.sql is None:
            _log(request, question, None, "model", "model declined", None, started)
            return AskOut(duration_ms=_elapsed_ms(started), question=question, answered=False, explanation=draft.explanation,
                          reason="declined", blocked_by="model")

        guard = check_sql(draft.sql)
        if not guard.ok:
            _log(request, question, draft.sql, "guard", guard.reason, None, started)
            return AskOut(duration_ms=_elapsed_ms(started), question=question, answered=False, explanation=draft.explanation,
                          sql=draft.sql, reason="blocked", blocked_by="guard")

        try:
            columns, rows = _run(request, guard.sql)
        except REFUSED_BY_DATABASE as error:
            timeout = isinstance(error, psycopg.errors.QueryCanceled)
            message = "timeout" if timeout else error.diag.message_primary
            _log(request, question, guard.sql, "database", message, None, started)
            return AskOut(duration_ms=_elapsed_ms(started), question=question, answered=False, explanation=draft.explanation,
                          sql=guard.sql, reason="timeout" if timeout else "blocked",
                          blocked_by="database")
        except psycopg.Error as error:
            message = error.diag.message_primary or type(error).__name__
            _log(request, question, guard.sql, None, message, None, started)
            if attempt == 2:
                return AskOut(duration_ms=_elapsed_ms(started), question=question, answered=False,
                              explanation=draft.explanation, sql=guard.sql, reason="failed")
            draft = _draft(client, system,
                           ai_prompt.repair_prompt(question, guard.sql, message))
            continue

        _log(request, question, guard.sql, None, None, len(rows), started)
        return AskOut(duration_ms=_elapsed_ms(started), question=question, answered=True, explanation=draft.explanation,
                      sql=guard.sql, columns=columns, rows=rows, row_count=len(rows))
