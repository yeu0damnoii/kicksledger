"""Shared pytest fixtures.

Tests run against their own database (kicksledger_test by default), rebuilt
from scratch once per test run with scripts/reset_db.sh, so they can commit
freely without touching the development data.
"""

import os
import secrets
import subprocess
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parent.parent
TEST_DB = os.environ.get("TEST_DB_NAME", "kicksledger_test")
TEST_USER = "tester"
# A fresh password every run, so no password is written in the repo
TEST_PASSWORD = secrets.token_urlsafe(16)


@pytest.fixture(scope="session")
def test_db():
    """Rebuild the test database once and return its connection string."""
    subprocess.run(
        [str(ROOT / "scripts" / "reset_db.sh")],
        env={**os.environ, "DB_NAME": TEST_DB},
        check=True,
        capture_output=True,
    )
    from app.auth import hash_password

    conninfo = make_conninfo(dbname=TEST_DB)
    with psycopg.connect(conninfo) as conn:
        conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (%s, %s)",
            (TEST_USER, hash_password(TEST_PASSWORD)),
        )
    return conninfo


@pytest.fixture
def connect(test_db):
    """Open connections to the test database, optionally as another role.

    Every connection opened through this fixture is closed after the test.
    """
    opened = []

    def _connect(user=None, autocommit=False):
        conninfo = make_conninfo(test_db, user=user) if user else test_db
        conn = psycopg.connect(conninfo, autocommit=autocommit)
        opened.append(conn)
        return conn

    yield _connect
    for conn in opened:
        conn.close()


@pytest.fixture
def admin(connect):
    """Owner connection with autocommit, for setting up test rows."""
    return connect(autocommit=True)


@pytest.fixture
def new_pair(admin):
    """Insert a fresh in-stock pair bought 30 days ago and return its id."""
    row = admin.execute(
        """
        INSERT INTO pairs (model_id, size, condition, purchase_price, purchased_at, status)
        VALUES ((SELECT min(model_id) FROM models), 10, 'new', 100, CURRENT_DATE - 30, 'in_stock')
        RETURNING pair_id
        """
    ).fetchone()
    return row[0]


@pytest.fixture
def anon_client(test_db):
    """HTTP client for the API (as app_rw on the test database), not logged in."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app(make_conninfo(test_db, user="app_rw"))
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(anon_client):
    """HTTP client that is logged in as the test user."""
    response = anon_client.post(
        "/auth/login", json={"username": TEST_USER, "password": TEST_PASSWORD}
    )
    assert response.status_code == 200, response.text
    return anon_client


@pytest.fixture
def credentials(test_db):
    """Username and password of the test user (the password changes every run)."""
    return {"username": TEST_USER, "password": TEST_PASSWORD}
