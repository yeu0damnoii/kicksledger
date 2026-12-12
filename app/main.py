"""KicksLedger API.

Run locally:
    uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs
"""

import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI

from app.db import make_pool
from app.errors import register_error_handlers
from app.routers import pairs, sales


def create_app(database_url: str) -> FastAPI:
    pool = make_pool(database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool.open(wait=True)
        yield
        pool.close()

    app = FastAPI(title="KicksLedger API", lifespan=lifespan)
    app.state.pool = pool
    register_error_handlers(app)
    app.include_router(pairs.router)
    app.include_router(sales.router)

    @app.get("/health", tags=["health"])
    def health():
        return {"status": "ok"}

    return app


load_dotenv()
# The API connects as app_rw, never as the database owner
app = create_app(os.environ.get("DATABASE_URL", "dbname=kicksledger user=app_rw"))
