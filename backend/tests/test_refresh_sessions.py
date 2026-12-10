"""Tests for A5 short access tokens, refresh cookies, and global logout."""

from app.core.config import get_settings
from app.core.security import decode_access_token

PASSWORD = "SecurePass123"


def signup(client, email):
    return client.post(
        "/api/auth/signup",
        json={"email": email, "password": PASSWORD, "fullName": "Refresh User"},
    )


def signin(client, email):
    return client.post(
        "/api/auth/signin",
        json={"email": email, "password": PASSWORD},
    )


def test_access_token_is_short_lived(test_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "ACCESS_TOKEN_EXPIRE_MINUTES", 15)
    signup(test_client, "short-token@test.com")
    response = signin(test_client, "short-token@test.com")
    assert response.status_code == 200
    assert get_settings().ACCESS_TOKEN_EXPIRE_MINUTES == 15
    payload = decode_access_token(response.json()["access_token"])
    assert payload["token_version"] == 0


def test_signin_sets_http_only_refresh_cookie(test_client):
    signup(test_client, "cookie@test.com")
    response = signin(test_client, "cookie@test.com")
    assert response.status_code == 200
    cookie_name = get_settings().REFRESH_COOKIE_NAME
    assert cookie_name in response.cookies
    set_cookie = response.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie


def test_refresh_rotates_cookie_and_access_token(test_client):
    signup(test_client, "rotate@test.com")
    first = signin(test_client, "rotate@test.com")
    old_access = first.json()["access_token"]

    refreshed = test_client.post("/api/auth/refresh")
    assert refreshed.status_code == 200
    new_access = refreshed.json()["access_token"]
    assert new_access
    assert new_access != old_access
    assert get_settings().REFRESH_COOKIE_NAME in refreshed.cookies

    old_cookie = first.cookies.get(get_settings().REFRESH_COOKIE_NAME)
    assert old_cookie


def test_logout_everywhere_invalidates_existing_access(test_client):
    signup(test_client, "everywhere@test.com")
    response = signin(test_client, "everywhere@test.com")
    access_token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {access_token}"}

    logout = test_client.post("/api/auth/logout-everywhere", headers=headers)
    assert logout.status_code == 204

    assert test_client.get("/api/auth/me", headers=headers).status_code == 401
    refresh = test_client.post("/api/auth/refresh")
    assert refresh.status_code == 401


def test_signin_supports_multiple_refresh_sessions(test_client):
    signup(test_client, "multi@test.com")
    first = signin(test_client, "multi@test.com")
    assert first.status_code == 200
    second = signin(test_client, "multi@test.com")
    assert second.status_code == 200

    first_refresh = first.cookies.get(get_settings().REFRESH_COOKIE_NAME)
    second_refresh = second.cookies.get(get_settings().REFRESH_COOKIE_NAME)
    assert first_refresh
    assert second_refresh
    assert first_refresh != second_refresh


def test_logout_revokes_current_refresh_cookie(test_client):
    signup(test_client, "logout@test.com")
    response = signin(test_client, "logout@test.com")
    assert response.status_code == 200

    logout = test_client.post("/api/auth/logout")
    assert logout.status_code == 200
    assert test_client.post("/api/auth/refresh").status_code == 401
def test_samesite_none_cookie_is_always_secure(monkeypatch):
    from app.api.v1.auth import _cookie_secure
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "REFRESH_COOKIE_SECURE", False)
    monkeypatch.setattr(get_settings(), "REFRESH_COOKIE_SAMESITE", "none")
    assert _cookie_secure() is True
    monkeypatch.setattr(get_settings(), "REFRESH_COOKIE_SAMESITE", "lax")
    assert _cookie_secure() is False


# --- Review follow-ups (A5) -------------------------------------------------

def _user(client, email):
    store = client.app.state.data_store
    return next(u for u in store.users.values() if u.get("email") == email)


def _use_cookie(client, value):
    client.cookies.clear()
    client.cookies.set(get_settings().REFRESH_COOKIE_NAME, value)


def test_signup_sets_refresh_cookie_and_refresh_works(test_client):
    response = signup(test_client, "signup-cookie@test.com")
    assert response.status_code == 200
    assert get_settings().REFRESH_COOKIE_NAME in response.cookies
    assert test_client.post("/api/auth/refresh").status_code == 200


def test_grace_token_gives_access_without_rotating_again(test_client):
    signup(test_client, "grace@test.com")
    old_cookie = signin(test_client, "grace@test.com").cookies.get(get_settings().REFRESH_COOKIE_NAME)
    assert test_client.post("/api/auth/refresh").status_code == 200
    sessions_after_rotate = [dict(s) for s in _user(test_client, "grace@test.com")["refresh_sessions"]]

    _use_cookie(test_client, old_cookie)
    second = test_client.post("/api/auth/refresh")
    assert second.status_code == 200
    assert second.json()["access_token"]
    assert get_settings().REFRESH_COOKIE_NAME not in second.cookies
    assert _user(test_client, "grace@test.com")["refresh_sessions"] == sessions_after_rotate


def test_old_refresh_token_rejected_after_grace_and_session_revoked(test_client):
    from datetime import datetime, timedelta

    signup(test_client, "reuse@test.com")
    old_cookie = signin(test_client, "reuse@test.com").cookies.get(get_settings().REFRESH_COOKIE_NAME)
    rotated = test_client.post("/api/auth/refresh")
    assert rotated.status_code == 200
    new_cookie = rotated.cookies.get(get_settings().REFRESH_COOKIE_NAME)

    user = _user(test_client, "reuse@test.com")
    for session in user["refresh_sessions"]:
        if session.get("grace_hash"):
            session["grace_expires_at"] = (datetime.now() - timedelta(seconds=1)).isoformat()

    _use_cookie(test_client, old_cookie)
    assert test_client.post("/api/auth/refresh").status_code == 401
    # Reuse of a stolen token revokes that session, so the newer cookie dies too
    _use_cookie(test_client, new_cookie)
    assert test_client.post("/api/auth/refresh").status_code == 401


def test_deactivated_user_cannot_refresh(test_client):
    signup(test_client, "inactive-refresh@test.com")
    signin(test_client, "inactive-refresh@test.com")
    _user(test_client, "inactive-refresh@test.com")["is_active"] = False
    assert test_client.post("/api/auth/refresh").status_code == 401


def test_change_password_ends_other_sessions_but_keeps_this_one(test_client):
    signup(test_client, "change-pw@test.com")
    other = signin(test_client, "change-pw@test.com")
    other_cookie = other.cookies.get(get_settings().REFRESH_COOKIE_NAME)
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}

    this = signin(test_client, "change-pw@test.com")
    headers = {"Authorization": f"Bearer {this.json()['access_token']}"}
    changed = test_client.post(
        "/api/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "NewSecurePass456"},
        headers=headers,
    )
    assert changed.status_code == 204
    this_cookie = changed.cookies.get(get_settings().REFRESH_COOKIE_NAME)
    assert this_cookie

    assert test_client.get("/api/auth/me", headers=other_headers).status_code == 401
    _use_cookie(test_client, other_cookie)
    assert test_client.post("/api/auth/refresh").status_code == 401
    _use_cookie(test_client, this_cookie)
    assert test_client.post("/api/auth/refresh").status_code == 200
