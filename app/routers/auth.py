"""Log in, log out, and who am I."""

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.auth import (
    COOKIE_NAME, SESSION_DAYS, current_user, end_session, find_user, start_session,
    verify_password,
)
from app.db import get_conn

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=200)


class Me(BaseModel):
    username: str


@router.post("/login", response_model=Me)
def login(
    body: LoginBody,
    request: Request,
    response: Response,
    conn: psycopg.Connection = Depends(get_conn),
):
    user = find_user(conn, body.username)
    if not verify_password(user["password_hash"] if user else None, body.password):
        # Same message for unknown user and wrong password
        raise HTTPException(status_code=401, detail="wrong username or password")

    token = start_session(conn, user["user_id"])
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_DAYS * 24 * 3600,
        httponly=True,  # JavaScript cannot read it, so an XSS bug cannot steal it
        secure=request.app.state.cookie_secure,  # HTTPS only when deployed
        samesite="lax",  # not sent on POSTs from other sites
        path="/",
    )
    return {"username": user["username"]}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, conn: psycopg.Connection = Depends(get_conn)):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        end_session(conn, token)
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me", response_model=Me)
def me(user: dict = Depends(current_user)):
    return user
