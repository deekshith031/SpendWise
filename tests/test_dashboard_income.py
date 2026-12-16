"""Dashboard overview: income, net balance, sources and mixed recent activity."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import app
from database.db import get_db
from database.models import Category, Expense, Income, User

EMAIL = "asha@example.com"
OTHER_EMAIL = "ravi@example.com"
PASSWORD = "secret123"
TODAY = date.today()
START = date(2026, 1, 10)
END = date(2026, 1, 20)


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


def user_id(db, email=EMAIL):
    return db.scalar(select(User.id).where(User.email == email))


def add_income(db, amount, when=TODAY, source="Salary", description="Pay", email=EMAIL):
    db.add(
        Income(
            user_id=user_id(db, email),
            amount=Decimal(amount),
            income_date=when,
            source=source,
            description=description,
        )
    )
    db.flush()


def add_expense(db, category, amount, when=TODAY, description="Lunch"):
    db.add(
        Expense(
            user_id=user_id(db),
            category_id=category.id,
            amount=Decimal(amount),
            expense_date=when,
            description=description,
        )
    )
    db.flush()


def view_range(client):
    response = client.get("/dashboard", params={"start": START, "end": END})
    assert response.status_code == 200
    return response.text


def stat(label, value):
    """The HTML of one stat card: the label directly followed by its value."""
    return (
        f'<span class="stat-label">{label}</span>\n'
        f'            <span class="stat-value">{value}</span>'
    )


def test_totals_and_net_balance(signed_in, db, food):
    add_income(db, "5000.00")
    add_expense(db, food, "1250.00")

    page = signed_in.get("/dashboard").text

    assert stat("Income this month", "₹5,000.00") in page
    assert stat("Spent this month", "₹1,250.00") in page
    assert stat("Net balance", "₹3,750.00") in page
    assert 'bar-income" style="width: 100%"' in page
    assert 'bar-expense" style="width: 25%"' in page


def test_net_balance_can_be_negative(signed_in, db, food):
    add_income(db, "100.00")
    add_expense(db, food, "400.00")
    page = signed_in.get("/dashboard").text
    assert stat("Net balance", "−₹300.00") in page
    assert 'bar-expense" style="width: 100%"' in page


def test_no_data_shows_zero_totals_and_empty_bars(signed_in):
    page = signed_in.get("/dashboard").text
    assert stat("Income this month", "₹0.00") in page
    assert stat("Net balance", "₹0.00") in page
    assert 'bar-income" style="width: 0%"' in page
    assert 'bar-expense" style="width: 0%"' in page
    assert "No income this month." in page


def test_range_includes_both_end_dates_only(signed_in, db, food):
    add_income(db, "10.00", START)
    add_income(db, "20.00", END)
    add_income(db, "4000.00", START - timedelta(days=1), source="Gift")
    add_income(db, "8000.00", END + timedelta(days=1), source="Gift")
    add_expense(db, food, "5.00", END)
    add_expense(db, food, "900.00", END + timedelta(days=1))

    page = view_range(signed_in)

    assert stat("Income in this period", "₹30.00") in page
    assert stat("Spent in this period", "₹5.00") in page
    assert stat("Net balance", "₹25.00") in page
    assert "<span>Salary</span>" in page
    assert "<span>Gift</span>" not in page  # the source breakdown uses the range too


def test_empty_range_shows_no_income(signed_in, db):
    add_income(db, "100.00", END + timedelta(days=1))
    assert "No income in this period." in view_range(signed_in)


def test_income_by_source_is_added_up_largest_first(signed_in, db):
    add_income(db, "100.00", source="Gift")
    add_income(db, "300.00", source="Freelance")
    add_income(db, "100.00", source="Freelance")

    page = signed_in.get("/dashboard").text

    assert "<span>₹400.00</span>" in page
    assert page.index("<span>Freelance</span>") < page.index("<span>Gift</span>")


def test_recent_activity_mixes_both_kinds_newest_first(signed_in, db, food):
    add_income(db, "500.00", TODAY - timedelta(days=1), description="Middle-income")
    add_expense(db, food, "20.00", TODAY, "Newest-expense")
    add_expense(db, food, "30.00", TODAY - timedelta(days=2), "Oldest-expense")

    page = signed_in.get("/dashboard").text

    assert page.index("Newest-expense") < page.index("Middle-income")
    assert page.index("Middle-income") < page.index("Oldest-expense")
    assert '<span class="activity-type">Income</span>' in page
    assert '<span class="activity-type">Expense</span>' in page
    assert "+₹500.00" in page and "−₹20.00" in page


def test_recent_activity_lists_five_in_total(signed_in, db, food):
    for number in range(3):
        add_income(db, "1.00", TODAY - timedelta(days=number * 2), description=f"In-{number}")
        add_expense(db, food, "1.00", TODAY - timedelta(days=number * 2 + 1), f"Out-{number}")

    page = signed_in.get("/dashboard").text

    assert page.count('class="activity-type"') == 5
    assert "In-2" in page
    assert "Out-2" not in page  # the oldest of the six


def test_recent_activity_ignores_the_filter(signed_in, db):
    add_income(db, "100.00", TODAY, description="Outside range")
    assert "Outside range" in view_range(signed_in)


def test_other_users_income_is_hidden(signed_in, db):
    register(signed_in, OTHER_EMAIL)
    add_income(db, "777.00", source="Gift", description="Secret", email=OTHER_EMAIL)

    page = signed_in.get("/dashboard").text

    assert stat("Income this month", "₹0.00") in page
    assert "Secret" not in page and "777.00" not in page
    assert "<span>Gift</span>" not in page
