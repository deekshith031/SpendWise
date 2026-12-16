"""Income pages: list, add, edit and delete, and who may do it."""

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import app
from database.db import get_db
from database.models import Income, User

EMAIL = "asha@example.com"
OTHER_EMAIL = "ravi@example.com"
PASSWORD = "secret123"
MISSING_ID = 999_999
TOO_BIG_ID = 2_147_483_648  # one more than a PostgreSQL INTEGER can hold


@pytest.fixture
def client(db):
    def _get_db():
        yield db

    app.dependency_overrides[get_db] = _get_db
    try:
        yield TestClient(app, follow_redirects=False)
    finally:
        app.dependency_overrides.pop(get_db, None)


def register(client, email=EMAIL):
    data = {
        "name": "Asha Rao",
        "email": email,
        "password": PASSWORD,
        "confirm_password": PASSWORD,
        "accept_terms": "yes",
    }
    assert client.post("/register", data=data).status_code == 303


@pytest.fixture
def signed_in(client):
    register(client)
    client.post("/login", data={"email": EMAIL, "password": PASSWORD})
    return client


def get_user(db, email=EMAIL):
    return db.scalar(select(User).where(User.email == email))


def add_income(db, email=EMAIL, description="January pay", when=date(2026, 1, 15)):
    income = Income(
        user_id=get_user(db, email).id,
        amount=Decimal("5000.00"),
        income_date=when,
        source="Salary",
        description=description,
    )
    db.add(income)
    db.flush()
    return income


def form_data(**changes):
    data = {
        "amount": "2500.50",
        "income_date": "2026-02-10",
        "source": "Freelance",
        "description": "Logo design",
        "notes": "",
    }
    data.update(changes)
    return data


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/income"),
        ("GET", "/income/new"),
        ("POST", "/income/new"),
        ("GET", "/income/1/edit"),
        ("POST", "/income/1/edit"),
        ("POST", "/income/1/delete"),
    ],
)
def test_signed_out_is_sent_to_login(client, method, path):
    response = client.request(method, path)
    assert response.status_code == 303
    assert response.headers["location"].endswith("/login")


def test_empty_list(signed_in):
    response = signed_in.get("/income")
    assert response.status_code == 200
    assert "No income yet." in response.text


def test_income_link_is_marked_as_current(signed_in):
    page = signed_in.get("/income").text
    assert 'aria-current="page" class="nav-dashboard">Income' in page
    assert page.count('aria-current="page"') == 1


def test_pages_are_not_cached(signed_in, db):
    income = add_income(db)
    for path in ["/income", "/income/new", f"/income/{income.id}/edit"]:
        assert signed_in.get(path).headers["cache-control"] == "no-store"


def test_add_income(signed_in, db):
    data = form_data(description="  Logo design  ", notes="  paid by UPI  ")
    response = signed_in.post("/income/new", data=data)

    assert response.status_code == 303
    assert response.headers["location"].endswith("/income?msg=added")
    income = db.scalar(select(Income))
    assert income.user_id == get_user(db).id
    assert income.amount == Decimal("2500.50") and income.currency == "INR"
    assert income.income_date == date(2026, 2, 10)
    assert income.source == "Freelance"
    assert income.description == "Logo design" and income.notes == "paid by UPI"


def test_list_shows_message_and_income(signed_in, db):
    add_income(db)
    page = signed_in.get("/income?msg=added").text
    assert "Income added." in page
    assert "January pay" in page and "Salary" in page and "₹5,000.00" in page


def test_list_is_newest_first(signed_in, db):
    add_income(db, description="Older pay", when=date(2026, 1, 1))
    add_income(db, description="Newer pay", when=date(2026, 2, 1))
    page = signed_in.get("/income").text
    assert page.index("Newer pay") < page.index("Older pay")


def test_unknown_message_is_not_shown(signed_in):
    assert "hacked" not in signed_in.get("/income?msg=hacked").text


def test_description_is_escaped(signed_in, db):
    add_income(db, description="<script>alert(1)</script>")
    page = signed_in.get("/income").text
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page


def test_posted_user_id_is_ignored(signed_in, db):
    register(signed_in, OTHER_EMAIL)
    other_id = get_user(db, OTHER_EMAIL).id
    signed_in.post("/income/new", data=form_data(user_id=str(other_id)))
    assert db.scalar(select(Income)).user_id == get_user(db).id


@pytest.mark.parametrize(
    "changes,error",
    [
        ({"amount": ""}, "Please enter an amount greater than 0"),
        ({"amount": "0"}, "Please enter an amount greater than 0"),
        ({"amount": "-5"}, "Please enter an amount greater than 0"),
        ({"amount": "1.234"}, "Please enter an amount greater than 0"),
        ({"amount": "10000000000.00"}, "Please enter an amount greater than 0"),
        ({"income_date": ""}, "Please enter a valid date."),
        ({"income_date": "2026-02-30"}, "Please enter a valid date."),
        ({"source": ""}, "Please choose a source."),
        ({"source": "Lottery"}, "Please choose a source."),  # not in the dropdown
        ({"description": "   "}, "Please enter a description."),
        ({"description": "x" * 201}, "Description must be at most 200 characters."),
        ({"notes": "x" * 1001}, "Notes must be at most 1000 characters."),
    ],
)
def test_invalid_form_shows_error_and_saves_nothing(signed_in, db, changes, error):
    response = signed_in.post("/income/new", data=form_data(**changes))
    assert response.status_code == 200
    assert error in response.text
    assert db.scalar(select(Income)) is None


def test_typed_values_are_kept_after_an_error(signed_in):
    page = signed_in.post("/income/new", data=form_data(amount="0")).text
    assert 'value="2026-02-10"' in page
    assert 'value="Logo design"' in page
    assert '<option value="Freelance" selected>' in page


def test_edit_form_is_prefilled(signed_in, db):
    income = add_income(db)
    page = signed_in.get(f"/income/{income.id}/edit").text
    assert 'value="5000.00"' in page
    assert 'value="2026-01-15"' in page
    assert 'value="January pay"' in page
    assert '<option value="Salary" selected>' in page


def test_edit_income(signed_in, db):
    income = add_income(db)
    response = signed_in.post(f"/income/{income.id}/edit", data=form_data())
    assert response.headers["location"].endswith("/income?msg=updated")
    db.refresh(income)
    assert income.description == "Logo design" and income.amount == Decimal("2500.50")
    assert income.source == "Freelance"


def test_invalid_edit_changes_nothing(signed_in, db):
    income = add_income(db)
    data = form_data(amount="0")
    assert signed_in.post(f"/income/{income.id}/edit", data=data).status_code == 200
    db.refresh(income)
    assert income.amount == Decimal("5000.00") and income.description == "January pay"


def test_delete_income(signed_in, db):
    income = add_income(db)
    response = signed_in.post(f"/income/{income.id}/delete")
    assert response.headers["location"].endswith("/income?msg=deleted")
    assert db.scalar(select(Income)) is None


def test_delete_by_link_is_not_allowed(signed_in, db):
    income = add_income(db)
    assert signed_in.get(f"/income/{income.id}/delete").status_code == 405
    assert db.scalar(select(Income)) is not None


def test_other_users_income_is_hidden_and_protected(signed_in, db):
    register(signed_in, OTHER_EMAIL)
    income = add_income(db, email=OTHER_EMAIL, description="Secret")
    url = f"/income/{income.id}"

    assert "Secret" not in signed_in.get("/income").text
    assert signed_in.get(f"{url}/edit").status_code == 404
    assert signed_in.post(f"{url}/edit", data=form_data()).status_code == 404
    assert signed_in.post(f"{url}/delete").status_code == 404
    db.refresh(income)
    assert income.description == "Secret"


@pytest.mark.parametrize("income_id", [0, MISSING_ID, TOO_BIG_ID])
def test_missing_income_is_404(signed_in, income_id):
    assert signed_in.get(f"/income/{income_id}/edit").status_code == 404
    assert signed_in.post(f"/income/{income_id}/delete").status_code == 404
