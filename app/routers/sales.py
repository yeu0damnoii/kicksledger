"""Sales: every sale goes through the record_sale() database function."""

import psycopg
from fastapi import APIRouter, Depends

from app.db import get_conn
from app.schemas import Sale, SaleCreate

router = APIRouter(prefix="/sales", tags=["sales"])


@router.post("", response_model=Sale, status_code=201)
def create_sale(body: SaleCreate, conn: psycopg.Connection = Depends(get_conn)):
    # Errors raised inside record_sale (already sold, unknown pair...) are
    # turned into 404/409/422 by app/errors.py
    sale_id = conn.execute(
        """
        SELECT record_sale(%(pair_id)s, %(channel_id)s, %(sale_price)s,
                           %(fee)s, %(shipping)s, COALESCE(%(sold_at)s::date, CURRENT_DATE))
            AS sale_id
        """,
        body.model_dump(),
    ).fetchone()["sale_id"]

    return conn.execute(
        """
        SELECT s.sale_id, s.pair_id, s.channel_id, c.name AS channel,
               s.sale_price, s.fee, s.shipping, s.sold_at,
               s.sale_price - s.fee - s.shipping - p.purchase_price AS profit
        FROM sales s
        JOIN pairs p    ON p.pair_id = s.pair_id
        JOIN channels c ON c.channel_id = s.channel_id
        WHERE s.sale_id = %s
        """,
        (sale_id,),
    ).fetchone()
