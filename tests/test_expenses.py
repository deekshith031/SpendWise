"""Expenses pages: list, add, edit and delete, and who may do it."""

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import app
from database.db import get_db
from database.models import Category, Expense, User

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


@pytest.fixture
def food(db):
    category = Category(user_id=None, name="Food", slug="food")
    db.add(category)
    db.flush()
    return category


def get_user(db, email=EMAIL):
    return db.scalar(select(User).where(User.email == email))


def add_expense(db, category, email=EMAIL, description="Lunch"):
    expense = Expense(
        user_id=get_user(db, email).id,
        category_id=category.id,
        amount=Decimal("120.00"),
        expense_date=date(2026, 1, 15),
        description=description,
    )
    db.add(expense)
    db.flush()
    return expense


def form_data(category, **changes):
    data = {
        "amount": "250.50",
        "expense_date": "2026-02-10",
        "category_id": str(category.id),
        "description": "Dinner",
        "notes": "",
    }
    data.update(changes)
    return data


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/expenses"),
        ("GET", "/expenses/new"),
        ("POST", "/expenses/new"),
        ("GET", "/expenses/1/edit"),
        ("POST", "/expenses/1/edit"),
        ("POST", "/expenses/1/delete"),
    ],
)
def test_signed_out_is_sent_to_login(client, method, path):
    response = client.request(method, path)
    assert response.status_code == 303
    assert response.headers["location"].endswith("/login")


def test_empty_list(signed_in):
    response = signed_in.get("/expenses")
    assert response.status_code == 200
    assert "No expenses yet." in response.text


def test_pages_are_not_cached(signed_in, db, food):
    expense = add_expense(db, food)
    for path in ["/expenses", "/expenses/new", f"/expenses/{expense.id}/edit"]:
        assert signed_in.get(path).headers["cache-control"] == "no-store"


def test_add_expense(signed_in, db, food):
    data = form_data(food, description="  Dinner  ", notes="  with team  ")
    response = signed_in.post("/expenses/new", data=data)

    assert response.status_code == 303
    assert response.headers["location"].endswith("/expenses?msg=added")
    expense = db.scalar(select(Expense))
    assert expense.user_id == get_user(db).id
    assert expense.amount == Decimal("250.50") and expense.currency == "INR"
    assert expense.expense_date == date(2026, 2, 10)
    assert expense.description == "Dinner" and expense.notes == "with team"


def test_list_shows_message_and_expense(signed_in, db, food):
    add_expense(db, food)
    page = signed_in.get("/expenses?msg=added").text
    assert "Expense added." in page
    assert "Lunch" in page and "₹120.00" in page


def test_unknown_message_is_not_shown(signed_in):
    assert "hacked" not in signed_in.get("/expenses?msg=hacked").text


def test_posted_user_id_is_ignored(signed_in, db, food):
    register(signed_in, OTHER_EMAIL)
    other_id = get_user(db, OTHER_EMAIL).id
    signed_in.post("/expenses/new", data=form_data(food, user_id=str(other_id)))
    assert db.scalar(select(Expense)).user_id == get_user(db).id


@pytest.mark.parametrize(
    "changes,error",
    [
        ({"amount": ""}, "Please enter an amount greater than 0"),
        ({"amount": "0"}, "Please enter an amount greater than 0"),
        ({"amount": "-5"}, "Please enter an amount greater than 0"),
        ({"amount": "1.234"}, "Please enter an amount greater than 0"),
        ({"amount": "10000000000.00"}, "Please enter an amount greater than 0"),
        ({"expense_date": "2026-02-30"}, "Please enter a valid date."),
        ({"category_id": ""}, "Please choose a category."),
        ({"category_id": str(MISSING_ID)}, "Please choose a category."),
        ({"category_id": str(TOO_BIG_ID)}, "Please choose a category."),
        ({"description": "   "}, "Please enter a description."),
        ({"description": "x" * 201}, "Description must be at most 200 characters."),
        ({"notes": "x" * 1001}, "Notes must be at most 1000 characters."),
    ],
)
def test_invalid_form_shows_error_and_saves_nothing(signed_in, db, food, changes, error):
    response = signed_in.post("/expenses/new", data=form_data(food, **changes))
    assert response.status_code == 200
    assert error in response.text
    assert 'value="2026-02-' in response.text  # typed values are kept
    assert db.scalar(select(Expense)) is None


def test_other_users_category_is_refused(signed_in, db):
    register(signed_in, OTHER_EMAIL)
    private = Category(user_id=get_user(db, OTHER_EMAIL).id, name="Private", slug="private")
    db.add(private)
    db.flush()
    page = signed_in.post("/expenses/new", data=form_data(private)).text
    assert "Please choose a category." in page
    assert db.scalar(select(Expense)) is None


def test_edit_form_is_prefilled(signed_in, db, food):
    expense = add_expense(db, food)
    page = signed_in.get(f"/expenses/{expense.id}/edit").text
    assert 'value="120.00"' in page
    assert 'value="2026-01-15"' in page
    assert 'value="Lunch"' in page


def test_edit_expense(signed_in, db, food):
    expense = add_expense(db, food)
    response = signed_in.post(f"/expenses/{expense.id}/edit", data=form_data(food))
    assert response.headers["location"].endswith("/expenses?msg=updated")
    db.refresh(expense)
    assert expense.description == "Dinner" and expense.amount == Decimal("250.50")


def test_invalid_edit_changes_nothing(signed_in, db, food):
    expense = add_expense(db, food)
    data = form_data(food, amount="0")
    assert signed_in.post(f"/expenses/{expense.id}/edit", data=data).status_code == 200
    db.refresh(expense)
    assert expense.amount == Decimal("120.00") and expense.description == "Lunch"


def test_delete_expense(signed_in, db, food):
    expense = add_expense(db, food)
    response = signed_in.post(f"/expenses/{expense.id}/delete")
    assert response.headers["location"].endswith("/expenses?msg=deleted")
    assert db.scalar(select(Expense)) is None


def test_delete_by_link_is_not_allowed(signed_in, db, food):
    expense = add_expense(db, food)
    assert signed_in.get(f"/expenses/{expense.id}/delete").status_code == 405
    assert db.scalar(select(Expense)) is not None


def test_other_users_expense_is_hidden_and_protected(signed_in, db, food):
    register(signed_in, OTHER_EMAIL)
    expense = add_expense(db, food, email=OTHER_EMAIL, description="Secret")
    url = f"/expenses/{expense.id}"

    assert "Secret" not in signed_in.get("/expenses").text
    assert signed_in.get(f"{url}/edit").status_code == 404
    assert signed_in.post(f"{url}/edit", data=form_data(food)).status_code == 404
    assert signed_in.post(f"{url}/delete").status_code == 404
    db.refresh(expense)
    assert expense.description == "Secret"


@pytest.mark.parametrize("expense_id", [0, MISSING_ID, TOO_BIG_ID])
def test_missing_expense_is_404(signed_in, expense_id):
    assert signed_in.get(f"/expenses/{expense_id}/edit").status_code == 404
    assert signed_in.post(f"/expenses/{expense_id}/delete").status_code == 404
