"""Registration: schema rules and POST /register / GET /login behaviour.

Route tests run against the isolated TEST_DATABASE_URL session (see conftest.py),
never the development database.
"""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app import app
from database.db import get_db
from database.models import User
from schemas import RegisterForm

VALID = {
    "name": "Asha Rao",
    "email": "asha@example.com",
    "password": "secret123",
    "confirm_password": "secret123",
    "accept_terms": "yes",
}


@pytest.fixture
def client(db):
    def _get_db():
        yield db

    app.dependency_overrides[get_db] = _get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)


def user_count(db) -> int:
    return db.scalar(select(func.count()).select_from(User))


# --- RegisterForm (no database needed) ---------------------------------------


def test_form_trims_name_and_normalizes_email():
    form = RegisterForm(**{**VALID, "name": "  Asha Rao  ", "email": "  Asha@Example.COM "})
    assert form.name == "Asha Rao"
    assert form.email == "asha@example.com"


@pytest.mark.parametrize(
    "field, value",
    [
        ("name", ""),
        ("name", "   "),
        ("name", "x" * 121),
        ("email", ""),
        ("email", "not-an-email"),
        ("email", "a b@example.com"),
        ("email", "asha@example"),
        ("email", "a" * 250 + "@example.com"),
        ("password", "1234567"),
        ("password", "x" * 129),
        ("confirm_password", ""),
        ("confirm_password", "different123"),
    ],
)
def test_form_rejects_invalid_values(field, value):
    data = {**VALID, field: value}
    with pytest.raises(ValidationError):
        RegisterForm(**data)


def test_form_password_boundaries_and_spaces_kept():
    for password in ("x" * 8, "x" * 128, "  spaced pw  "):
        data = {**VALID, "password": password, "confirm_password": password}
        assert RegisterForm(**data).password == password


# --- POST /register ----------------------------------------------------------


def test_register_success_creates_user_and_redirects(client, db):
    response = client.post("/register", data=VALID, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].endswith("/login?registered=1")

    user = db.scalar(select(User))
    assert user_count(db) == 1
    assert user.name == "Asha Rao"
    assert user.email == "asha@example.com"
    assert user.password_hash.startswith("$2b$")  # bcrypt hash
    assert user.password_hash != VALID["password"]
    assert user.terms_accepted_at is not None


def test_register_normalizes_email_and_trims_name(client, db):
    data = {**VALID, "name": "  Asha Rao ", "email": "  Asha@Example.COM "}
    assert client.post("/register", data=data, follow_redirects=False).status_code == 303
    user = db.scalar(select(User))
    assert (user.name, user.email) == ("Asha Rao", "asha@example.com")


def test_register_follows_redirect_to_login_banner(client):
    response = client.post("/register", data=VALID)  # follows the redirect
    assert response.status_code == 200
    assert "Account created. Please sign in." in response.text


@pytest.mark.parametrize("email", ["asha@example.com", "ASHA@Example.com"])
def test_register_duplicate_email_rejected(client, db, email):
    assert client.post("/register", data=VALID, follow_redirects=False).status_code == 303
    response = client.post("/register", data={**VALID, "email": email}, follow_redirects=False)
    assert response.status_code == 200
    assert "An account with this email already exists." in response.text
    assert user_count(db) == 1


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("password", "1234567", "at least 8 characters"),
        ("password", "x" * 129, "at most 128 characters"),
        ("confirm_password", "different123", "Passwords do not match."),
        ("confirm_password", None, "Passwords do not match."),
        ("email", "not-an-email", "valid email address"),
        ("name", "   ", "enter your name"),
        ("accept_terms", None, "accept the Terms"),
    ],
)
def test_register_invalid_input_shows_error_and_creates_nothing(client, db, field, value, message):
    data = {**VALID, field: value}
    if value is None:
        del data[field]  # simulate a field missing from the form
    response = client.post("/register", data=data, follow_redirects=False)
    assert response.status_code == 200
    assert message in response.text
    assert user_count(db) == 0
    # Typed values come back; the password never does.
    assert "secret123" not in response.text
    assert "different123" not in response.text
    if field != "name":
        assert 'value="Asha Rao"' in response.text
    if field != "email":
        assert 'value="asha@example.com"' in response.text


def test_register_integrity_error_shows_duplicate_message(client, db, monkeypatch):
    def failing_commit():
        raise IntegrityError("INSERT", {}, Exception("duplicate key"))

    monkeypatch.setattr(db, "commit", failing_commit)
    response = client.post("/register", data=VALID, follow_redirects=False)
    assert response.status_code == 200
    assert "An account with this email already exists." in response.text
    # The route rolled back; the session is still usable and nothing was stored.
    monkeypatch.undo()
    assert user_count(db) == 0


# --- GET /login success banner -----------------------------------------------


def test_login_shows_banner_only_after_registration():
    client = TestClient(app)
    assert "Account created" in client.get("/login?registered=1").text
    assert "Account created" not in client.get("/login").text
    assert "Account created" not in client.get("/login?registered=0").text
