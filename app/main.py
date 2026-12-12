"""KicksLedger API.

Run locally:
    uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles

from app.auth import current_user
from app.ai_client import AIClient
from app.db import make_pool
from app.errors import register_error_handlers
from app.routers import ask, auth, catalog, dashboard, pairs, sales

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def create_app(
    database_url: str,
    cookie_secure: bool = False,
    ai_database_url: str | None = None,
    ai_client: AIClient | None = None,
) -> FastAPI:
    pool = make_pool(database_url)
    # SQL written by the model runs on its own pool, connected as ai_reader
    ai_pool = make_pool(ai_database_url, max_size=2) if ai_database_url else None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pool.open(wait=True)
        if ai_pool:
            ai_pool.open(wait=True)
        yield
        if ai_pool:
            ai_pool.close()
        pool.close()

    app = FastAPI(title="KicksLedger API", lifespan=lifespan)
    app.state.pool = pool
    app.state.cookie_secure = cookie_secure
    app.state.ai_pool = ai_pool
    # /ask answers 503 until both the ai_reader connection and a model are set
    app.state.ai_client = ai_client if ai_pool else None
    register_error_handlers(app)

    app.include_router(auth.router)
    # Every data route needs a logged-in user; without one they answer 401
    logged_in = [Depends(current_user)]
    app.include_router(pairs.router, dependencies=logged_in)
    app.include_router(sales.router, dependencies=logged_in)
    app.include_router(catalog.router, dependencies=logged_in)
    app.include_router(dashboard.router, dependencies=logged_in)
    app.include_router(ask.router, dependencies=logged_in)

    @app.get("/health", tags=["health"])
    def health():
        return {"status": "ok"}

    # Mounted last so the API routes above win. Serving the pages from the
    # same origin as the API means the browser needs no CORS setup.
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
    return app


load_dotenv()
# The API connects as app_rw, never as the database owner
app = create_app(
    os.environ.get("DATABASE_URL", "dbname=kicksledger user=app_rw"),
    # Set COOKIE_SECURE=1 when the site is served over HTTPS
    cookie_secure=os.environ.get("COOKIE_SECURE") == "1",
    ai_database_url=os.environ.get("AI_DATABASE_URL", "dbname=kicksledger user=ai_reader"),
    ai_client=None,  # the model provider is plugged in here once it is chosen
)
