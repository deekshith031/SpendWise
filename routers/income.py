"""Income pages: list, add, edit and delete. Same structure as routers/expenses.py."""

from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from database.db import get_db
from database.models import Income, User
from database.queries import get_user_income, list_income
from helpers import MAX_DB_INTEGER, first_error_message, templates
from schemas import INCOME_SOURCES, IncomeForm
from session import get_current_user

# Fixed texts for ?msg= on the income page; the raw msg is never shown.
INCOME_MESSAGES = {
    "added": "Income added.",
    "updated": "Income updated.",
    "deleted": "Income deleted.",
}

# Friendly messages for Pydantic's built-in type errors, by field name.
INCOME_FIELD_ERRORS = {
    "amount": "Please enter an amount greater than 0 with at most 2 decimal places.",
    "income_date": "Please enter a valid date.",
}

INCOME_FORM_TEXT = {
    "add": {"heading": "Add Income", "submit_label": "Save income"},
    "edit": {"heading": "Edit Income", "submit_label": "Save changes"},
}

router = APIRouter()


def income_form_values(
    amount: str = Form(""),
    income_date: str = Form(""),
    source: str = Form(""),
    description: str = Form(""),
    notes: str = Form(""),
) -> dict:
    """Read the five income form fields once, for both the add and edit routes."""
    return {
        "amount": amount,
        "income_date": income_date,
        "source": source,
        "description": description,
        "notes": notes,
    }


def _values_from_income(income: Income) -> dict:
    """The stored income as text, to prefill the edit form."""
    return {
        "amount": str(income.amount),
        "income_date": income.income_date.isoformat(),
        "source": income.source,
        "description": income.description,
        "notes": income.notes or "",
    }


def _income_form_page(
    request: Request, user: User, values: dict, error=None, income_id=None
):
    """Show the add form (no income_id) or the edit form, with an optional error."""
    if income_id is None:
        mode = "add"
        action_url = request.url_for("income_new")
    else:
        mode = "edit"
        action_url = request.url_for("income_edit", income_id=income_id)
    context = {
        "user": user,
        "sources": INCOME_SOURCES,
        "action_url": action_url,
        "error": error,
    }
    context.update(INCOME_FORM_TEXT[mode])
    context.update(values)
    response = templates.TemplateResponse(request, "income_form.html", context)
    response.headers["Cache-Control"] = "no-store"  # don't keep income data cached
    return response


def _check_income_form(values: dict):
    """Validate the form. Returns (form, None) if valid, or (None, error message)."""
    try:
        return IncomeForm(**values), None
    except ValidationError as exc:
        return None, first_error_message(exc, INCOME_FIELD_ERRORS)


def _copy_form_to_income(form: IncomeForm, income: Income) -> None:
    """Set the editable fields. user_id and currency never come from the form."""
    income.amount = form.amount
    income.income_date = form.income_date
    income.source = form.source
    income.description = form.description
    income.notes = form.notes


def _find_income_or_404(db: Session, user_id: int, income_id: int) -> Income:
    """The user's income, or a 404. Someone else's income looks the same as a missing one."""
    income = None
    # Ids outside the INTEGER range cannot exist (and would make PostgreSQL error).
    if 0 < income_id <= MAX_DB_INTEGER:
        income = get_user_income(db, user_id, income_id)
    if income is None:
        raise HTTPException(status_code=404)
    return income


def _redirect_to_income(request: Request, msg: str) -> RedirectResponse:
    # 303 makes the browser GET the list, so a refresh does not submit the form again.
    url = request.url_for("income").include_query_params(msg=msg)
    return RedirectResponse(url, status_code=303)


@router.get("/income", name="income")
async def income_page(
    request: Request,
    msg: str = "",
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    context = {
        "user": user,
        "income_list": list_income(db, user.id),
        "message": INCOME_MESSAGES.get(msg),
    }
    response = templates.TemplateResponse(request, "income.html", context)
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/income/new", name="income_new")
async def income_new_page(
    request: Request,
    user: User | None = Depends(get_current_user),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    values = {
        "amount": "",
        "income_date": date.today().isoformat(),
        "source": "",
        "description": "",
        "notes": "",
    }
    return _income_form_page(request, user, values)


@router.post("/income/new")
async def income_new_submit(
    request: Request,
    values: dict = Depends(income_form_values),
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    form, error = _check_income_form(values)
    if error:
        return _income_form_page(request, user, values, error)
    income = Income(user_id=user.id)  # always the signed-in user, never from the form
    _copy_form_to_income(form, income)
    db.add(income)
    db.commit()
    return _redirect_to_income(request, "added")


@router.get("/income/{income_id}/edit", name="income_edit")
async def income_edit_page(
    request: Request,
    income_id: int,
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    income = _find_income_or_404(db, user.id, income_id)
    values = _values_from_income(income)
    return _income_form_page(request, user, values, income_id=income.id)


@router.post("/income/{income_id}/edit")
async def income_edit_submit(
    request: Request,
    income_id: int,
    values: dict = Depends(income_form_values),
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    income = _find_income_or_404(db, user.id, income_id)
    form, error = _check_income_form(values)
    if error:
        return _income_form_page(request, user, values, error, income.id)
    _copy_form_to_income(form, income)
    db.commit()
    return _redirect_to_income(request, "updated")


@router.post("/income/{income_id}/delete", name="income_delete")
async def income_delete(
    request: Request,
    income_id: int,
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    # Only finds the income if it belongs to this user, so nobody can delete others'.
    income = _find_income_or_404(db, user.id, income_id)
    db.delete(income)
    db.commit()
    return _redirect_to_income(request, "deleted")
