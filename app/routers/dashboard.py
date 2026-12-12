"""Dashboard data. Every query reads from the views in db/002_views.sql."""

from datetime import date
from decimal import Decimal

import psycopg
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.db import get_conn

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

TOP_BRANDS = 5  # the rest are added up as "Khác" (other)
AGE_BUCKETS = ["0-30", "31-60", "61-90", "90+"]

# months=0 means every month since the first sale
Months = Query(default=12, ge=0, le=120, description="How many months back; 0 = all")


def first_month(conn: psycopg.Connection, months: int) -> date:
    """First day of the oldest month to show."""
    if months == 0:
        row = conn.execute(
            "SELECT coalesce(min(month), date_trunc('month', CURRENT_DATE)::date) AS m"
            " FROM v_monthly_summary"
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT (date_trunc('month', CURRENT_DATE) - make_interval(months => %s))::date AS m",
            (months - 1,),
        ).fetchone()
    return row["m"]


class MonthRow(BaseModel):
    month: date
    pairs_sold: int
    revenue: Decimal
    profit: Decimal


class BrandRow(BaseModel):
    brand: str
    pairs_sold: int
    profit: Decimal


class AgeRow(BaseModel):
    bucket: str
    pairs: int
    cost: Decimal


@router.get("/monthly", response_model=list[MonthRow])
def monthly(months: int = Months, conn: psycopg.Connection = Depends(get_conn)):
    """One row per month up to this month, oldest first. Months without sales show as 0."""
    return conn.execute(
        """
        SELECT m::date                       AS month,
               coalesce(s.pairs_sold, 0)     AS pairs_sold,
               coalesce(s.revenue, 0)        AS revenue,
               coalesce(s.profit, 0)         AS profit
        FROM generate_series(
                 %s::date,
                 date_trunc('month', CURRENT_DATE),
                 interval '1 month') AS m
        LEFT JOIN v_monthly_summary s ON s.month = m::date
        ORDER BY m
        """,
        (first_month(conn, months),),
    ).fetchall()


@router.get("/brands", response_model=list[BrandRow])
def brands(months: int = Months, conn: psycopg.Connection = Depends(get_conn)):
    """Profit per brand over the same months, highest first; small brands grouped at the end."""
    rows = conn.execute(
        """
        SELECT brand, count(*) AS pairs_sold, sum(profit) AS profit
        FROM v_pair_profit
        WHERE sold_at >= %s
        GROUP BY brand
        ORDER BY profit DESC
        """,
        (first_month(conn, months),),
    ).fetchall()
    if len(rows) <= TOP_BRANDS + 1:
        return rows
    rest = rows[TOP_BRANDS:]
    other = {
        "brand": "Khác",
        "pairs_sold": sum(r["pairs_sold"] for r in rest),
        "profit": sum((r["profit"] for r in rest), Decimal("0")),
    }
    return rows[:TOP_BRANDS] + [other]


@router.get("/inventory-age", response_model=list[AgeRow])
def inventory_age(conn: psycopg.Connection = Depends(get_conn)):
    """Unsold pairs grouped by days in stock. All four buckets are always returned."""
    rows = conn.execute(
        """
        SELECT CASE
                   WHEN age_days <= 30 THEN '0-30'
                   WHEN age_days <= 60 THEN '31-60'
                   WHEN age_days <= 90 THEN '61-90'
                   ELSE '90+'
               END                  AS bucket,
               count(*)             AS pairs,
               sum(purchase_price)  AS cost
        FROM v_inventory_age
        GROUP BY bucket
        """
    ).fetchall()
    found = {row["bucket"]: row for row in rows}
    return [found.get(b, {"bucket": b, "pairs": 0, "cost": Decimal("0")}) for b in AGE_BUCKETS]
