"""Login, logout, and the 401 wall in front of the data."""

import pytest

from app.auth import COOKIE_NAME, hash_password, verify_password

PROTECTED = [
    ("GET", "/pairs"),
    ("GET", "/pairs/1"),
    ("GET", "/pairs/summary"),
    ("POST", "/pairs"),
    ("PATCH", "/pairs/1"),
    ("POST", "/sales"),
    ("GET", "/models"),
    ("GET", "/channels"),
    ("GET", "/dashboard/monthly"),
    ("GET", "/dashboard/brands"),
    ("GET", "/dashboard/inventory-age"),
    ("GET", "/auth/me"),
]


def login(client, credentials, **overrides):
    return client.post("/auth/login", json={**credentials, **overrides})


@pytest.mark.parametrize("method,path", PROTECTED)
def test_data_routes_need_login(anon_client, method, path):
    response = anon_client.request(method, path, json={})
    assert response.status_code == 401


def test_public_routes_stay_open(anon_client):
    assert anon_client.get("/health").status_code == 200
    assert anon_client.get("/login.html").status_code == 200


def test_login_sets_a_safe_cookie(anon_client, credentials):
    response = login(anon_client, credentials)
    assert response.status_code == 200
    assert response.json() == {"username": credentials["username"]}
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE_NAME}=")
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert anon_client.get("/auth/me").json() == {"username": credentials["username"]}


def test_username_is_not_case_sensitive(anon_client, credentials):
    upper = credentials["username"].upper()
    assert login(anon_client, credentials, username=upper).status_code == 200


def test_wrong_password_and_unknown_user_look_the_same(anon_client, credentials):
    wrong_password = login(anon_client, credentials, password="not-the-password")
    unknown_user = login(anon_client, credentials, username="nobody")
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()
    assert "set-cookie" not in wrong_password.headers


def test_logout_ends_the_session(client):
    assert client.get("/pairs/summary").status_code == 200
    assert client.post("/auth/logout").status_code == 204
    assert client.get("/pairs/summary").status_code == 401


def test_a_made_up_cookie_is_rejected(anon_client):
    anon_client.cookies.set(COOKIE_NAME, "made-up-token")
    assert anon_client.get("/pairs").status_code == 401


def test_database_stores_only_hashes(client, admin, credentials):
    token = client.cookies.get(COOKIE_NAME)
    stored = admin.execute("SELECT token_hash FROM sessions").fetchall()
    assert token not in {row[0] for row in stored}
    password_hash = admin.execute(
        "SELECT password_hash FROM users WHERE username = %s", (credentials["username"],)
    ).fetchone()[0]
    assert password_hash.startswith("$argon2id$")
    assert credentials["password"] not in password_hash


def test_expired_session_is_rejected(client, admin):
    admin.execute("UPDATE sessions SET expires_at = now() - interval '1 second'")
    assert client.get("/pairs").status_code == 401


def test_hashes_are_salted():
    first, second = hash_password("same password"), hash_password("same password")
    assert first != second
    assert verify_password(first, "same password")
    assert not verify_password(first, "other password")
    assert not verify_password(None, "same password")
    assert not verify_password("not a hash", "same password")


def test_app_rw_cannot_change_password_hashes(connect):
    from psycopg import errors

    app = connect(user="app_rw")
    with pytest.raises(errors.InsufficientPrivilege):
        app.execute("UPDATE users SET password_hash = 'x'")


def test_ai_reader_cannot_see_users_or_sessions(connect):
    from psycopg import errors

    ai = connect(user="ai_reader")
    with pytest.raises(errors.InsufficientPrivilege):
        ai.execute("SELECT * FROM users")
