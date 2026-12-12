"""KicksLedger API.

Run locally:
    uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.db import make_pool
from app.errors import register_error_handlers
from app.routers import catalog, dashboard, pairs, sales

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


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
    app.include_router(catalog.router)
    app.include_router(dashboard.router)

    @app.get("/health", tags=["health"])
    def health():
        return {"status": "ok"}

    # Mounted last so the API routes above win. Serving the pages from the
    # same origin as the API means the browser needs no CORS setup.
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
    return app


load_dotenv()
# The API connects as app_rw, never as the database owner
app = create_app(os.environ.get("DATABASE_URL", "dbname=kicksledger user=app_rw"))
