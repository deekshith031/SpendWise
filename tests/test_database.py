from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from database.db import Base, seed_db
from database.models import Category, Expense, Income, User


def make_user(email="a@example.com", **kw):
    return User(
        name="A",
        email=email,
        password_hash="scrypt$x",
        terms_accepted_at=datetime.now(timezone.utc),
        **kw,
    )


def make_category(slug="food", user_id=None, **kw):
    return Category(user_id=user_id, name=slug.title(), slug=slug, **kw)


def make_expense(user, category, amount="10.50"):
    return Expense(
        user_id=user.id,
        category_id=category.id,
        amount=Decimal(amount),
        expense_date=date(2026, 1, 15),
        description="test",
    )


def make_income(user, amount="500.00"):
    return Income(
        user_id=user.id,
        amount=Decimal(amount),
        income_date=date(2026, 1, 15),
        source="Salary",
        description="test",
    )


def test_tables_registered():
    assert {"users", "categories", "expenses", "income"} <= set(Base.metadata.tables)


def test_user_email_normalized_and_unique(db):
    u = make_user("  A@Example.COM ")
    db.add(u)
    db.flush()
    assert u.email == "a@example.com"
    db.add(make_user("a@example.com"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_user_budget_non_negative(db):
    db.add(make_user(monthly_budget=Decimal("-1")))
    with pytest.raises(IntegrityError):
        db.flush()


def test_expense_precision_and_constraints(db):
    u, c = make_user(), make_category()
    db.add_all([u, c])
    db.flush()
    e = make_expense(u, c, "123.45")
    db.add(e)
    db.flush()
    db.refresh(e)
    assert e.amount == Decimal("123.45") and e.currency == "INR"
    assert db.scalar(select(func.count()).select_from(Expense)) == 1


def test_expense_amount_positive(db):
    u, c = make_user(), make_category()
    db.add_all([u, c])
    db.flush()
    db.add(make_expense(u, c, "0"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_income_amount_positive(db):
    u = make_user()
    db.add(u)
    db.flush()
    db.add(make_income(u, "0"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_delete_user_deletes_only_their_income(db):
    u1, u2 = make_user("1@example.com"), make_user("2@example.com")
    db.add_all([u1, u2])
    db.flush()
    db.add_all([make_income(u1), make_income(u2)])
    db.flush()
    db.delete(u1)
    db.flush()
    assert db.scalars(select(Income.user_id)).all() == [u2.id]


def test_expense_fk_enforced(db):
    db.add(
        Expense(
            user_id=999999, category_id=999999, amount=Decimal("1"),
            expense_date=date(2026, 1, 1), description="x",
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()


def test_delete_user_cascades_but_keeps_system_categories(db):
    u = make_user()
    system = make_category("food", is_default=True)
    db.add_all([u, system])
    db.flush()
    custom = make_category("mine", user_id=u.id)
    db.add(custom)
    db.flush()
    db.add(make_expense(u, custom))
    db.add(make_expense(u, system))
    db.flush()
    db.delete(u)
    db.flush()
    assert db.scalar(select(func.count()).select_from(Expense)) == 0
    assert db.scalars(select(Category.slug)).all() == ["food"]


def test_delete_category_in_use_blocked(db):
    u, c = make_user(), make_category()
    db.add_all([u, c])
    db.flush()
    db.add(make_expense(u, c))
    db.flush()
    db.delete(c)
    with pytest.raises(IntegrityError):
        db.flush()


def test_category_slug_uniqueness(db):
    u1, u2 = make_user("1@example.com"), make_user("2@example.com")
    db.add_all([u1, u2, make_category("food")])
    db.flush()
    db.add(make_category("food"))  # duplicate system slug
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_category_slug_unique_per_user_but_allowed_across_users(db):
    u1, u2 = make_user("1@example.com"), make_user("2@example.com")
    db.add_all([u1, u2])
    db.flush()
    db.add_all([make_category("gym", u1.id), make_category("gym", u2.id)])
    db.flush()  # allowed across distinct users
    db.add(make_category("gym", u1.id))
    with pytest.raises(IntegrityError):
        db.flush()


def test_seed_is_idempotent(db):
    seed_db(db)
    seed_db(db)
    count = db.scalar(
        select(func.count()).select_from(Category).where(Category.user_id.is_(None))
    )
    assert count == 8
