"""Login / logout: password check, session cookie, and routes.

Every user here is created through the real POST /register and then signs in with
the same email and password. Runs on the isolated TEST_DATABASE_URL session.
"""

import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import session as session_module
from app import app
from database.db import get_db, hash_password, verify_password
from database.models import User
from session import COOKIE_NAME, create_session_token, read_session_token

EMAIL = "asha@example.com"
PASSWORD = "secret123"
REGISTER = {
    "name": "Asha Rao",
    "email": EMAIL,
    "password": PASSWORD,
    "confirm_password": PASSWORD,
    "accept_terms": "yes",
}
GENERIC_ERROR = "Incorrect email or password."


@pytest.fixture
def client(db):
    def _get_db():
        yield db

    app.dependency_overrides[get_db] = _get_db
    try:
        yield TestClient(app, follow_redirects=False)
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def registered(client):
    assert client.post("/register", data=REGISTER).status_code == 303
    return client


def sign_in(client, email=EMAIL, password=PASSWORD):
    return client.post("/login", data={"email": email, "password": password})


# --- verify_password -----------------------------------------------------------


def test_verify_password_round_trip():
    stored = hash_password("hunter2hunter2")
    assert verify_password("hunter2hunter2", stored)
    assert not verify_password("wrong-password", stored)


@pytest.mark.parametrize("bad", ["", "plaintext", "$2b$12$short", "scrypt$1$2"])
def test_verify_password_malformed_hash_is_false(bad):
    assert verify_password("anything", bad) is False


# --- session token -------------------------------------------------------------


def test_token_round_trip():
    assert read_session_token(create_session_token(42)) == 42


def test_token_rejects_tampering_and_garbage():
    user_id, issued_at, signature = create_session_token(1).split(".")
    for bad in (
        f"2.{issued_at}.{signature}",
        f"{user_id}.{issued_at}.{signature}x",
        f"{user_id}.{issued_at}",
        "a.b.c",
        "",
        None,
    ):
        assert read_session_token(bad) is None


def test_token_expires(monkeypatch):
    token = create_session_token(1)
    future = time.time() + session_module.get_settings().session_max_age_seconds + 10
    monkeypatch.setattr(session_module.time, "time", lambda: future)
    assert read_session_token(token) is None


# --- POST /login ---------------------------------------------------------------


def test_login_success_sets_cookie_and_redirects(registered):
    response = sign_in(registered)
    assert response.status_code == 303
    assert response.headers["location"].endswith("/dashboard")
    cookie = response.headers["set-cookie"].lower()
    assert COOKIE_NAME in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert PASSWORD not in response.headers["set-cookie"]


def test_login_email_is_case_and_space_insensitive(registered):
    assert sign_in(registered, email="  ASHA@Example.COM ").status_code == 303


@pytest.mark.parametrize(
    "email,password",
    [
        (EMAIL, "wrong-password"),
        ("never-registered@example.com", PASSWORD),
        (EMAIL, "x" * 500),
        ("a" * 300 + "@example.com", PASSWORD),
    ],
)
def test_login_failure_is_generic_and_sets_no_cookie(registered, email, password):
    response = sign_in(registered, email=email, password=password)
    assert response.status_code == 200
    assert GENERIC_ERROR in response.text
    assert "set-cookie" not in response.headers


def test_login_failure_refills_email_but_not_password(registered):
    response = sign_in(registered, password="wrong-password")
    assert f'value="{EMAIL}"' in response.text
    assert "wrong-password" not in response.text


@pytest.mark.parametrize("email,password", [("", PASSWORD), (EMAIL, ""), ("", "")])
def test_login_empty_fields(registered, email, password):
    response = sign_in(registered, email=email, password=password)
    assert response.status_code == 200
    assert "Please enter your email and password." in response.text
    assert "set-cookie" not in response.headers


def test_inactive_user_cannot_sign_in(registered, db):
    db.scalar(select(User).where(User.email == EMAIL)).is_active = False
    db.flush()
    response = sign_in(registered)
    assert GENERIC_ERROR in response.text
    assert "set-cookie" not in response.headers


# --- landing page reflects the session -----------------------------------------


def test_landing_signed_out(client):
    page = client.get("/").text
    assert 'class="hero-btn">Create free account' in page
    assert ">Sign in</a>" in page
    assert "Sign out" not in page
    assert "Welcome back" not in page


def test_landing_signed_in_shows_welcome_and_navbar_sign_out(registered):
    sign_in(registered)
    page = registered.get("/").text
    assert "Welcome back, Asha Rao!" in page
    assert page.count("Sign out") == 1
    assert 'class="nav-signout">Sign out' in page
    assert ">Sign in</a>" not in page
    assert 'class="hero-btn">Create free account' not in page


@pytest.mark.parametrize("path", ["/register", "/terms", "/privacy"])
def test_navbar_shows_sign_out_on_other_pages_when_signed_in(registered, path):
    sign_in(registered)
    page = registered.get(path).text
    assert 'class="nav-signout">Sign out' in page
    assert 'class="nav-cta"' not in page


@pytest.mark.parametrize("path", ["/register", "/terms", "/privacy", "/login"])
def test_navbar_shows_sign_in_on_other_pages_when_signed_out(client, path):
    page = client.get(path).text
    assert ">Sign in</a>" in page
    assert "Sign out" not in page


def test_login_page_redirects_when_signed_in(registered):
    sign_in(registered)
    response = registered.get("/login")
    assert response.status_code == 303
    assert response.headers["location"].endswith("/dashboard")


def test_login_page_is_not_cached(client):
    assert client.get("/login").headers["cache-control"] == "no-store"


@pytest.mark.parametrize("path", ["/login", "/register"])
def test_home_link_in_menu_on_sign_in_and_register_pages(client, path):
    page = client.get(path).text
    assert 'href="http://testserver/" class="nav-dashboard">Home</a>' in page


def test_landing_page_has_no_home_link(client):
    assert ">Home</a>" not in client.get("/").text


def test_logo_opens_dashboard_only_when_signed_in(registered):
    assert 'href="http://testserver/" class="nav-brand"' in registered.get("/terms").text
    sign_in(registered)
    page = registered.get("/terms").text
    assert 'href="http://testserver/dashboard" class="nav-brand"' in page


def test_session_stops_working_if_user_deactivated_or_deleted(registered, db):
    sign_in(registered)
    user = db.scalar(select(User).where(User.email == EMAIL))
    user.is_active = False
    db.flush()
    assert "Sign out" not in registered.get("/").text
    user.is_active = True
    db.delete(user)
    db.flush()
    assert "Sign out" not in registered.get("/").text


# --- POST /logout --------------------------------------------------------------


def test_logout_clears_session(registered):
    sign_in(registered)
    response = registered.post("/logout")
    assert response.status_code == 303
    assert response.headers["location"].endswith("/login")
    assert COOKIE_NAME in response.headers["set-cookie"]
    registered.cookies.clear()
    assert "Sign out" not in registered.get("/").text


def test_logout_when_signed_out_still_redirects(client):
    response = client.post("/logout")
    assert response.status_code == 303
    assert response.headers["location"].endswith("/login")


def test_logout_get_not_allowed(client):
    assert client.get("/logout").status_code == 405
