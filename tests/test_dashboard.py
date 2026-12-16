"""Dashboard: access control and the monthly spending summary."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import app
from database.db import get_db
from database.models import Category, Expense, User
from session import COOKIE_NAME

EMAIL = "asha@example.com"
PASSWORD = "secret123"
OTHER_EMAIL = "ravi@example.com"
TODAY = date.today()
LAST_MONTH = TODAY.replace(day=1) - timedelta(days=1)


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


def sign_in(client, email=EMAIL):
    return client.post("/login", data={"email": email, "password": PASSWORD})


@pytest.fixture
def signed_in(client):
    register(client)
    sign_in(client)
    return client


def get_user(db, email=EMAIL):
    return db.scalar(select(User).where(User.email == email))


def add_expense(db, amount, description, category="Food", when=TODAY, email=EMAIL):
    found = db.scalar(select(Category).where(Category.name == category))
    if found is None:
        found = Category(user_id=None, name=category, slug=category.lower())
        db.add(found)
        db.flush()
    db.add(
        Expense(
            user_id=get_user(db, email).id,
            category_id=found.id,
            amount=Decimal(amount),
            expense_date=when,
            description=description,
        )
    )
    db.flush()


def assert_sent_to_login(response):
    assert response.status_code == 303
    assert response.headers["location"].endswith("/login")


def test_signed_out_is_sent_to_login(client):
    assert_sent_to_login(client.get("/dashboard"))


def test_tampered_cookie_is_sent_to_login(client):
    client.cookies.set(COOKIE_NAME, "1.2.forged")
    assert_sent_to_login(client.get("/dashboard"))


def test_deactivated_user_is_sent_to_login(signed_in, db):
    get_user(db).is_active = False
    db.flush()
    assert_sent_to_login(signed_in.get("/dashboard"))


def test_login_goes_to_dashboard(client):
    register(client)
    assert sign_in(client).headers["location"].endswith("/dashboard")


def test_new_user_sees_empty_states(signed_in):
    response = signed_in.get("/dashboard")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert "₹0.00" in response.text
    assert "No expenses this month." in response.text
    assert "No income or expenses yet." in response.text


def test_user_details_are_shown(signed_in, db):
    user = get_user(db)
    page = signed_in.get("/dashboard").text
    assert "Asha Rao" in page and EMAIL in page
    assert user.created_at.strftime("%B %Y") in page
    assert "Monthly budget" not in page  # hidden until one is set
    assert user.password_hash not in page


def test_navbar_hides_name_and_marks_dashboard_as_current(signed_in):
    dashboard = signed_in.get("/dashboard").text
    assert 'class="nav-user"' not in dashboard
    assert 'aria-current="page" class="nav-dashboard">Dashboard' in dashboard
    assert dashboard.count('aria-current="page"') == 1  # only one link is active
    assert 'class="nav-dashboard">Income' in dashboard
    assert 'class="nav-dashboard">Expenses' in dashboard
    assert 'class="nav-signout">Sign out' in dashboard


@pytest.mark.parametrize("path", ["/expenses", "/expenses/new"])
def test_navbar_hides_only_name_on_expense_pages(signed_in, path):
    page = signed_in.get(path).text
    assert 'class="nav-user"' not in page
    assert 'class="nav-dashboard">Dashboard' in page
    assert 'class="nav-signout">Sign out' in page


def test_navbar_still_shows_name_on_other_pages(signed_in):
    assert '<span class="nav-user">Asha</span>' in signed_in.get("/terms").text


@pytest.mark.parametrize("budget,shown", [("25000", "₹25,000.00"), ("0", "Monthly budget: ₹0.00")])
def test_budget_is_formatted(signed_in, db, budget, shown):
    get_user(db).monthly_budget = Decimal(budget)
    db.flush()
    page = signed_in.get("/dashboard").text
    assert shown in page


def test_month_totals_and_category_order(signed_in, db):
    add_expense(db, "100.00", "Lunch", "Food")
    add_expense(db, "200.00", "Dinner", "Food")
    add_expense(db, "900.00", "Internet", "Bills")
    add_expense(db, "5000.00", "Old flight", "Travel", when=LAST_MONTH)

    page = signed_in.get("/dashboard").text

    assert "₹1,200.00" in page  # month total, without last month
    assert 'class="stat-value">3</span>' in page
    assert 'class="stat-value">Bills</span>' in page  # top category
    assert page.index("<span>Bills</span>") < page.index("<span>Food</span>")
    assert "width: 100%" in page and "width: 33%" in page  # sized against Bills
    assert "Old flight" in page  # still listed under recent expenses
    assert "<span>Travel</span>" not in page  # but not in this month's categories


def test_other_users_expenses_are_hidden(signed_in, db):
    register(signed_in, OTHER_EMAIL)
    add_expense(db, "777.00", "Secret purchase", email=OTHER_EMAIL)

    page = signed_in.get("/dashboard").text

    assert "Secret purchase" not in page
    assert "777.00" not in page


def test_only_five_newest_expenses_are_listed(signed_in, db):
    for number in range(6):
        add_expense(db, "10.00", f"Item-{number}", when=TODAY - timedelta(days=number))

    page = signed_in.get("/dashboard").text

    assert "Item-0" in page and "Item-4" in page
    assert "Item-5" not in page


def test_description_is_escaped(signed_in, db):
    add_expense(db, "10.00", "<script>alert(1)</script>")
    page = signed_in.get("/dashboard").text
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page
