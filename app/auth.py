"""Passwords and login sessions.

Passwords: Argon2id, a slow, memory-hard hash built for passwords.
Sessions: a random token in an HttpOnly cookie; the database keeps only its
SHA-256, so someone who reads the sessions table still cannot log in.
"""

import hashlib
import secrets

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request

from app.db import get_conn

COOKIE_NAME = "kl_session"
SESSION_DAYS = 7

_hasher = PasswordHasher()  # argon2id with the library's current recommended cost
# Checked when the username does not exist, so a wrong username takes as long
# as a wrong password and response time does not reveal which usernames exist
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """True only for a real user's hash and the right password."""
    if password_hash is None:
        password_hash, known_user = _DUMMY_HASH, False
    else:
        known_user = True
    try:
        _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False
    return known_user


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def find_user(conn: psycopg.Connection, username: str) -> dict | None:
    return conn.execute(
        "SELECT user_id, username, password_hash FROM users WHERE username = %s",
        (username.strip().lower(),),
    ).fetchone()


def start_session(conn: psycopg.Connection, user_id: int) -> str:
    """Create a session and return the token for the cookie."""
    conn.execute("DELETE FROM sessions WHERE expires_at < now()")  # tidy up old ones
    token = secrets.token_urlsafe(32)
    conn.execute(
        """
        INSERT INTO sessions (token_hash, user_id, expires_at)
        VALUES (%s, %s, now() + make_interval(days => %s))
        """,
        (_token_hash(token), user_id, SESSION_DAYS),
    )
    return token


def end_session(conn: psycopg.Connection, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash = %s", (_token_hash(token),))


def current_user(request: Request, conn: psycopg.Connection = Depends(get_conn)) -> dict:
    """FastAPI dependency: the logged-in user, or 401."""
    token = request.cookies.get(COOKIE_NAME)
    user = None
    if token:
        user = conn.execute(
            """
            SELECT u.user_id, u.username
            FROM sessions s
            JOIN users u ON u.user_id = s.user_id
            WHERE s.token_hash = %s AND s.expires_at > now()
            """,
            (_token_hash(token),),
        ).fetchone()
    if user is None:
        raise HTTPException(status_code=401, detail="not logged in")
    return user
