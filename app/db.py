"""Database connections.

One connection pool per app. Each request borrows a connection, and the
`with pool.connection()` block commits when the request succeeds and rolls
back if it raises.
"""

from collections.abc import Iterator

import psycopg
from fastapi import Request
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


def make_pool(conninfo: str, max_size: int = 5) -> ConnectionPool:
    return ConnectionPool(
        conninfo,
        min_size=1,
        max_size=max_size,
        kwargs={"row_factory": dict_row},
        open=False,
    )


def get_conn(request: Request) -> Iterator[psycopg.Connection]:
    """FastAPI dependency: a connection for the length of one request."""
    with request.app.state.pool.connection() as conn:
        yield conn
