"""Read-only lists for form dropdowns: shoe models and sales channels."""

import psycopg
from fastapi import APIRouter, Depends

from app.db import get_conn
from app.schemas import Channel, Model

router = APIRouter(tags=["catalog"])


@router.get("/models", response_model=list[Model])
def list_models(conn: psycopg.Connection = Depends(get_conn)):
    return conn.execute(
        """
        SELECT m.model_id, b.name AS brand, m.name, m.colorway, m.sku
        FROM models m
        JOIN brands b ON b.brand_id = m.brand_id
        ORDER BY b.name, m.name, m.colorway
        """
    ).fetchall()


@router.get("/channels", response_model=list[Channel])
def list_channels(conn: psycopg.Connection = Depends(get_conn)):
    return conn.execute("SELECT channel_id, name FROM channels ORDER BY name").fetchall()
