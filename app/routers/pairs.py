"""Stock: list, read, add and edit pairs."""

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import sql

from app.db import get_conn
from app.schemas import Pair, PairCreate, PairUpdate, Status

router = APIRouter(prefix="/pairs", tags=["pairs"])

# Names joined in so the front end does not need three more requests
PAIR_SELECT = """
    SELECT p.pair_id, p.model_id, b.name AS brand, m.name AS model, m.colorway,
           p.size, p.condition, p.purchase_price, p.purchased_at, p.source, p.status
    FROM pairs p
    JOIN models m ON m.model_id = p.model_id
    JOIN brands b ON b.brand_id = m.brand_id
"""


def fetch_pair(conn: psycopg.Connection, pair_id: int) -> dict:
    row = conn.execute(PAIR_SELECT + " WHERE p.pair_id = %s", (pair_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"pair {pair_id} does not exist")
    return row


@router.get("", response_model=list[Pair])
def list_pairs(
    status: Status | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    conn: psycopg.Connection = Depends(get_conn),
):
    # %s placeholders: psycopg sends values separately from the SQL text,
    # so a value can never change the shape of the query
    return conn.execute(
        PAIR_SELECT
        + """
        WHERE (%(status)s::text IS NULL OR p.status = %(status)s)
        ORDER BY p.pair_id DESC
        LIMIT %(limit)s OFFSET %(offset)s
        """,
        {"status": status, "limit": limit, "offset": offset},
    ).fetchall()


@router.get("/{pair_id}", response_model=Pair)
def get_pair(pair_id: int, conn: psycopg.Connection = Depends(get_conn)):
    return fetch_pair(conn, pair_id)


@router.post("", response_model=Pair, status_code=201)
def create_pair(body: PairCreate, conn: psycopg.Connection = Depends(get_conn)):
    pair_id = conn.execute(
        """
        INSERT INTO pairs (model_id, size, condition, purchase_price, purchased_at, source, status)
        VALUES (%(model_id)s, %(size)s, %(condition)s, %(purchase_price)s,
                %(purchased_at)s, %(source)s, %(status)s)
        RETURNING pair_id
        """,
        body.model_dump(),
    ).fetchone()["pair_id"]
    return fetch_pair(conn, pair_id)


@router.patch("/{pair_id}", response_model=Pair)
def update_pair(
    pair_id: int, body: PairUpdate, conn: psycopg.Connection = Depends(get_conn)
):
    changes = body.model_dump(exclude_unset=True)
    current = fetch_pair(conn, pair_id)
    if not changes:
        return current
    if current["status"] == "sold" and "status" in changes:
        raise HTTPException(
            status_code=409, detail=f"pair {pair_id} is sold; its status cannot change"
        )

    # Column names cannot be %s parameters. They come from the PairUpdate
    # fields (never from the raw request) and sql.Identifier quotes them.
    assignments = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(column), sql.Placeholder(column))
        for column in changes
    )
    conn.execute(
        sql.SQL("UPDATE pairs SET {} WHERE pair_id = %(pair_id)s").format(assignments),
        {**changes, "pair_id": pair_id},
    )
    return fetch_pair(conn, pair_id)
