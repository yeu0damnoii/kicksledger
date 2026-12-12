"""Stock: list, read, add and edit pairs."""

from decimal import Decimal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import sql

from app.db import get_conn
from app.schemas import Pair, PairCreate, PairSummary, PairUpdate, Status

router = APIRouter(prefix="/pairs", tags=["pairs"])

# Names joined in so the front end does not need three more requests
PAIR_SELECT = """
    SELECT p.pair_id, p.model_id, b.name AS brand, m.name AS model, m.colorway, m.sku,
           p.size, p.condition, p.purchase_price, p.purchased_at, p.source, p.status
    FROM pairs p
    JOIN models m ON m.model_id = p.model_id
    JOIN brands b ON b.brand_id = m.brand_id
"""


def contains_pattern(text: str) -> str:
    """LIKE pattern for "contains text". Escapes the wildcards % and _ so a
    user typing them searches for the characters themselves."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def fetch_pair(conn: psycopg.Connection, pair_id: int) -> dict:
    row = conn.execute(PAIR_SELECT + " WHERE p.pair_id = %s", (pair_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"pair {pair_id} does not exist")
    return row


@router.get("", response_model=list[Pair])
def list_pairs(
    status: Status | None = None,
    q: str | None = Query(default=None, max_length=100, description="Part of a model, brand or SKU"),
    older_than: int | None = Query(
        default=None, ge=0, description="Only unsold pairs bought more than this many days ago"
    ),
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
          AND (%(older_than)s::int IS NULL
               OR (p.status IN ('in_stock', 'listed')
                   AND p.purchased_at < CURRENT_DATE - %(older_than)s::int))
          AND (%(q)s::text IS NULL
               OR concat_ws(' ', b.name, m.name, m.colorway, m.sku) ILIKE %(pattern)s)
        ORDER BY p.pair_id DESC
        LIMIT %(limit)s OFFSET %(offset)s
        """,
        {
            "status": status,
            "q": q,
            "older_than": older_than,
            "pattern": contains_pattern(q or ""),
            "limit": limit,
            "offset": offset,
        },
    ).fetchall()


@router.get("/summary", response_model=PairSummary)
def pair_summary(conn: psycopg.Connection = Depends(get_conn)):
    """Pairs per status, and the money tied up in pairs not sold yet."""
    rows = conn.execute(
        "SELECT status, count(*) AS n, sum(purchase_price) AS cost FROM pairs GROUP BY status"
    ).fetchall()
    counts = {status: 0 for status in ("in_stock", "listed", "sold", "returned")}
    counts.update({row["status"]: row["n"] for row in rows})
    stock_value = sum(
        (row["cost"] for row in rows if row["status"] in ("in_stock", "listed")), Decimal("0")
    )
    return {"counts": counts, "stock_value": stock_value}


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
