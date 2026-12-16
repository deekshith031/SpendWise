"""Dashboard date filter: the From/To range, its errors, and what it must not change."""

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
MONTH_FIRST = TODAY.replace(day=1)
LAST_MONTH_LAST = MONTH_FIRST - timedelta(days=1)
LAST_MONTH_FIRST = LAST_MONTH_LAST.replace(day=1)

START_ERROR = "Start date must be on or before the end date."
MISSING_ERROR = "Please choose both a start and an end date."
INVALID_ERROR = "Please enter valid dates."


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


def add_expense(db, amount, category, when, email=EMAIL):
    """Add one expense; the category name doubles as its description."""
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
            description=f"{category} item",
        )
    )
    db.flush()


def view(client, start, end):
    response = client.get("/dashboard", params={"start": start, "end": end})
    assert response.status_code == 200
    return response.text


def in_breakdown(page, category):
    """True when the category has a bar in the category breakdown."""
    return f"<span>{category}</span>" in page


def total_shown(page, amount):
    return f'class="stat-value">₹{amount}</span>' in page


def assert_sent_to_login(response):
    assert response.status_code == 303
    assert response.headers["location"].endswith("/login")


# ---- access control ----

def test_signed_out_with_filter_is_sent_to_login(client):
    assert_sent_to_login(client.get("/dashboard?start=2026-01-01&end=2026-01-31"))


def test_tampered_cookie_with_filter_is_sent_to_login(client):
    client.cookies.set(COOKIE_NAME, "1.2.forged")
    assert_sent_to_login(client.get("/dashboard?start=2026-01-01&end=2026-01-31"))


def test_deactivated_user_with_filter_is_sent_to_login(signed_in, db):
    get_user(db).is_active = False
    db.flush()
    assert_sent_to_login(signed_in.get("/dashboard?start=2026-01-01&end=2026-01-31"))


# ---- default range ----

def test_no_params_shows_this_month_and_excludes_last_month(signed_in, db):
    add_expense(db, "100.00", "Food", TODAY)
    add_expense(db, "5000.00", "Travel", LAST_MONTH_LAST)

    page = signed_in.get("/dashboard").text

    assert total_shown(page, "100.00")
    assert in_breakdown(page, "Food")
    assert not in_breakdown(page, "Travel")
    assert "Spent this month" in page


def test_default_inputs_are_prefilled_with_this_month(signed_in):
    page = signed_in.get("/dashboard").text
    next_month_first = (MONTH_FIRST + timedelta(days=32)).replace(day=1)
    month_last = next_month_first - timedelta(days=1)

    assert f'value="{MONTH_FIRST.isoformat()}"' in page
    assert f'value="{month_last.isoformat()}"' in page


# ---- custom range ----

def test_range_covering_last_month_includes_last_month_only(signed_in, db):
    add_expense(db, "100.00", "Food", TODAY)
    add_expense(db, "5000.00", "Travel", LAST_MONTH_LAST)

    page = view(signed_in, LAST_MONTH_FIRST, LAST_MONTH_LAST)

    assert total_shown(page, "5,000.00")
    assert in_breakdown(page, "Travel")
    assert not in_breakdown(page, "Food")
    assert "Spent in this period" in page


def test_start_and_end_dates_are_both_included(signed_in, db):
    start = TODAY - timedelta(days=10)
    end = TODAY - timedelta(days=5)
    add_expense(db, "10.00", "OnStart", start)
    add_expense(db, "20.00", "OnEnd", end)

    page = view(signed_in, start, end)

    assert in_breakdown(page, "OnStart")
    assert in_breakdown(page, "OnEnd")
    assert total_shown(page, "30.00")


def test_day_before_start_and_day_after_end_are_excluded(signed_in, db):
    start = TODAY - timedelta(days=10)
    end = TODAY - timedelta(days=5)
    add_expense(db, "10.00", "DayBefore", start - timedelta(days=1))
    add_expense(db, "20.00", "DayAfter", end + timedelta(days=1))

    page = view(signed_in, start, end)

    assert not in_breakdown(page, "DayBefore")
    assert not in_breakdown(page, "DayAfter")
    assert total_shown(page, "0.00")


def test_single_day_range_counts_only_that_day(signed_in, db):
    day = TODAY - timedelta(days=3)
    add_expense(db, "40.00", "Chosen", day)
    add_expense(db, "50.00", "Before", day - timedelta(days=1))
    add_expense(db, "60.00", "After", day + timedelta(days=1))

    page = view(signed_in, day, day)

    assert in_breakdown(page, "Chosen")
    assert not in_breakdown(page, "Before")
    assert not in_breakdown(page, "After")
    assert total_shown(page, "40.00")


def test_future_range_is_allowed_and_empty(signed_in, db):
    add_expense(db, "100.00", "Food", TODAY)
    future = TODAY + timedelta(days=400)

    page = view(signed_in, future, future + timedelta(days=5))

    assert START_ERROR not in page and INVALID_ERROR not in page
    assert "No expenses in this period." in page


def test_inputs_show_the_applied_range(signed_in):
    start = TODAY - timedelta(days=20)
    end = TODAY - timedelta(days=2)

    page = view(signed_in, start, end)

    assert f'value="{start.isoformat()}"' in page
    assert f'value="{end.isoformat()}"' in page


# ---- errors fall back to this month ----

def assert_fell_back_to_this_month(page, error):
    assert error in page
    assert total_shown(page, "100.00")  # this month's expense only
    assert not in_breakdown(page, "Travel")
    assert f'value="{MONTH_FIRST.isoformat()}"' in page


def test_start_after_end_shows_error_and_this_month(signed_in, db):
    add_expense(db, "100.00", "Food", TODAY)
    add_expense(db, "5000.00", "Travel", LAST_MONTH_LAST)

    page = view(signed_in, TODAY, TODAY - timedelta(days=3))

    assert_fell_back_to_this_month(page, START_ERROR)


@pytest.mark.parametrize(
    "start,end",
    [
        ("abc", "2026-01-31"),
        ("2026-02-30", "2026-03-10"),
        ("2026-01-01", "9999-12-31"),  # last possible date: adding a day would crash
    ],
)
def test_invalid_or_impossible_date_shows_error(signed_in, db, start, end):
    add_expense(db, "100.00", "Food", TODAY)
    add_expense(db, "5000.00", "Travel", LAST_MONTH_LAST)

    page = view(signed_in, start, end)

    assert_fell_back_to_this_month(page, INVALID_ERROR)


@pytest.mark.parametrize("start,end", [(TODAY.isoformat(), ""), ("", TODAY.isoformat())])
def test_only_one_date_shows_missing_error(signed_in, db, start, end):
    add_expense(db, "100.00", "Food", TODAY)
    add_expense(db, "5000.00", "Travel", LAST_MONTH_LAST)

    page = view(signed_in, start, end)

    assert_fell_back_to_this_month(page, MISSING_ERROR)


def test_valid_range_shows_no_error(signed_in):
    page = view(signed_in, TODAY - timedelta(days=2), TODAY)
    assert START_ERROR not in page
    assert MISSING_ERROR not in page
    assert INVALID_ERROR not in page


# ---- Recent Transactions is not filtered ----

def test_recent_transactions_ignore_the_filter(signed_in, db):
    add_expense(db, "100.00", "Food", TODAY)
    add_expense(db, "5000.00", "Travel", LAST_MONTH_LAST)

    page = view(signed_in, TODAY, TODAY)

    assert "Travel item" in page  # outside the range, still listed
    assert "Food item" in page


# ---- data isolation ----

def test_other_users_expenses_are_not_in_the_range(signed_in, db):
    register(signed_in, OTHER_EMAIL)
    add_expense(db, "777.00", "Secret", TODAY, email=OTHER_EMAIL)
    add_expense(db, "100.00", "Food", TODAY)

    page = view(signed_in, MONTH_FIRST, TODAY)

    assert total_shown(page, "100.00")
    assert not in_breakdown(page, "Secret")
    assert "777.00" not in page


# ---- safety ----

@pytest.mark.parametrize("bad", ["<script>alert(1)</script>", '"><img src=x onerror=alert(1)>'])
def test_malicious_query_text_is_not_echoed(signed_in, bad):
    for params in ({"start": bad, "end": bad}, {"start": bad, "end": ""}):
        page = signed_in.get("/dashboard", params=params).text
        assert bad not in page
        assert "alert(1)" not in page


def test_passwords_and_hashes_never_appear(signed_in, db):
    page = view(signed_in, MONTH_FIRST, TODAY)
    assert PASSWORD not in page
    assert get_user(db).password_hash not in page
