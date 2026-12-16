"""The dashboard: an overview of the chosen date range."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from database.db import get_db
from database.models import User
from database.queries import (
    current_month_range,
    income_by_source,
    income_total,
    month_summary,
    recent_activity,
    spend_by_category,
)
from helpers import templates
from schemas import DateRangeForm
from session import get_current_user

DATE_MISSING_ERROR = "Please choose both a start and an end date."
DATE_INVALID_ERROR = "Please enter valid dates."

router = APIRouter()


def _this_month() -> tuple[date, date]:
    """First and last day of the current month (both included)."""
    first_day, next_month = current_month_range()
    return first_day, next_month - timedelta(days=1)


def _read_date_range(start: str, end: str) -> tuple[date, date, str | None]:
    """Turn the ?start=&end= text into dates; fall back to this month on bad input."""
    month_first, month_last = _this_month()
    start, end = start.strip(), end.strip()
    if not start and not end:
        return month_first, month_last, None
    if not start or not end:
        return month_first, month_last, DATE_MISSING_ERROR
    try:
        form = DateRangeForm(start=start, end=end)
    except ValidationError as exc:
        error = exc.errors()[0]
        if error["type"] == "value_error":  # our own "start after end" rule
            return month_first, month_last, error["msg"].removeprefix("Value error, ")
        return month_first, month_last, DATE_INVALID_ERROR  # not a real date
    return form.start, form.end, None


def _range_totals(db: Session, user_id: int, start: date, end: date) -> dict:
    """Every total and breakdown for the chosen dates, so they all use the same range."""
    # The queries use "< end", so add a day to include the chosen end date.
    end_exclusive = end + timedelta(days=1)
    spending = month_summary(db, user_id, start, end_exclusive)
    income = income_total(db, user_id, start, end_exclusive)
    return {
        "month": spending,
        "income": income,
        "net_balance": income - spending.total,
        "larger_total": max(income, spending.total),
        "categories": spend_by_category(db, user_id, start, end_exclusive),
        "sources": income_by_source(db, user_id, start, end_exclusive),
    }


@router.get("/dashboard", name="dashboard")
async def dashboard(
    request: Request,
    start: str = "",
    end: str = "",
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    start_date, end_date, filter_error = _read_date_range(start, end)
    is_this_month = (start_date, end_date) == _this_month()
    context = {
        "user": user,
        "recent": recent_activity(db, user.id),  # always the latest, not filtered
        "start": start_date,
        "end": end_date,
        "filter_error": filter_error,
        "period_label": "this month" if is_this_month else "in this period",
    }
    context.update(_range_totals(db, user.id, start_date, end_date))
    response = templates.TemplateResponse(request, "dashboard.html", context)
    # Stop the browser keeping a copy, so Back after sign-out can't show private data.
    response.headers["Cache-Control"] = "no-store"
    return response
