"""Read-only queries for the dashboard and the expenses pages.

Every query filters by user_id, so one user can never see another's expenses.
"""

from datetime import date, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from database.models import Category, Expense


def current_month_range() -> tuple[date, date]:
    """First day of this month and first day of the next month."""
    start = date.today().replace(day=1)
    next_start = (start + timedelta(days=32)).replace(day=1)
    return start, next_start


def month_summary(db: Session, user_id: int, start: date, end: date):
    """Total amount and number of expenses from start up to (not including) end."""
    query = select(
        func.coalesce(func.sum(Expense.amount), 0).label("total"),
        func.count(Expense.id).label("expense_count"),
    ).where(
        Expense.user_id == user_id,
        Expense.expense_date >= start,
        Expense.expense_date < end,
    )
    return db.execute(query).one()


def spend_by_category(db: Session, user_id: int, start: date, end: date):
    """Total for each category from start up to (not including) end, largest first."""
    total = func.sum(Expense.amount).label("total")
    query = (
        select(Category.name, Category.color, total)
        .join(Expense, Expense.category_id == Category.id)
        .where(
            Expense.user_id == user_id,
            Expense.expense_date >= start,
            Expense.expense_date < end,
        )
        .group_by(Category.id)
        .order_by(total.desc())
    )
    return db.execute(query).all()


def recent_expenses(db: Session, user_id: int, limit: int = 5):
    """The newest expenses from any month, with their categories loaded."""
    query = (
        select(Expense)
        .options(joinedload(Expense.category))
        .where(Expense.user_id == user_id)
        .order_by(Expense.expense_date.desc(), Expense.id.desc())
        .limit(limit)
    )
    return db.scalars(query).all()


def list_expenses(db: Session, user_id: int):
    """All of the user's expenses, newest first, with their categories loaded."""
    query = (
        select(Expense)
        .options(joinedload(Expense.category))
        .where(Expense.user_id == user_id)
        .order_by(Expense.expense_date.desc(), Expense.id.desc())
    )
    return db.scalars(query).all()


def get_user_expense(db: Session, user_id: int, expense_id: int) -> Expense | None:
    """One expense, but only if it belongs to this user.

    Another user's expense returns None, exactly like one that does not exist.
    """
    query = select(Expense).where(Expense.id == expense_id, Expense.user_id == user_id)
    return db.scalar(query)


def available_categories(db: Session, user_id: int):
    """The default categories (no owner) plus the user's own, sorted by name."""
    query = (
        select(Category)
        .where(or_(Category.user_id.is_(None), Category.user_id == user_id))
        .order_by(Category.name)
    )
    return db.scalars(query).all()
