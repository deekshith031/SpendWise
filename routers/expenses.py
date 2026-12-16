"""Expenses pages: list, add, edit and delete."""

from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from database.db import get_db
from database.models import Category, Expense, User
from database.queries import available_categories, get_user_expense, list_expenses
from helpers import MAX_DB_INTEGER, first_error_message, templates
from schemas import ExpenseForm
from session import get_current_user

CATEGORY_ERROR = "Please choose a category."

# Fixed texts for ?msg= on the expenses page; the raw msg is never shown.
EXPENSE_MESSAGES = {
    "added": "Expense added.",
    "updated": "Expense updated.",
    "deleted": "Expense deleted.",
}

# Friendly messages for Pydantic's built-in type errors, by field name.
EXPENSE_FIELD_ERRORS = {
    "amount": "Please enter an amount greater than 0 with at most 2 decimal places.",
    "expense_date": "Please enter a valid date.",
    "category_id": CATEGORY_ERROR,
}

EXPENSE_FORM_TEXT = {
    "add": {"heading": "Add Expense", "submit_label": "Save expense"},
    "edit": {"heading": "Edit Expense", "submit_label": "Save changes"},
}

router = APIRouter()


def expense_form_values(
    amount: str = Form(""),
    expense_date: str = Form(""),
    category_id: str = Form(""),
    description: str = Form(""),
    notes: str = Form(""),
) -> dict:
    """Read the five expense form fields once, for both the add and edit routes."""
    return {
        "amount": amount,
        "expense_date": expense_date,
        "category_id": category_id,
        "description": description,
        "notes": notes,
    }


def _values_from_expense(expense: Expense) -> dict:
    """The stored expense as text, to prefill the edit form."""
    return {
        "amount": str(expense.amount),
        "expense_date": expense.expense_date.isoformat(),
        "category_id": str(expense.category_id),
        "description": expense.description,
        "notes": expense.notes or "",
    }


def _expense_form_page(
    request: Request, db: Session, user: User, values: dict, error=None, expense_id=None
):
    """Show the add form (no expense_id) or the edit form, with an optional error."""
    if expense_id is None:
        mode = "add"
        action_url = request.url_for("expense_new")
    else:
        mode = "edit"
        action_url = request.url_for("expense_edit", expense_id=expense_id)
    context = {
        "user": user,
        "categories": available_categories(db, user.id),
        "action_url": action_url,
        "error": error,
    }
    context.update(EXPENSE_FORM_TEXT[mode])
    context.update(values)
    response = templates.TemplateResponse(request, "expense_form.html", context)
    response.headers["Cache-Control"] = "no-store"  # don't keep expense data cached
    return response


def _check_expense_form(db: Session, user_id: int, values: dict):
    """Validate the form. Returns (form, None) if valid, or (None, error message)."""
    try:
        form = ExpenseForm(**values)
    except ValidationError as exc:
        return None, first_error_message(exc, EXPENSE_FIELD_ERRORS)

    # The database cannot check category ownership, so we do it here: only the
    # default categories (no owner) or the user's own categories are allowed.
    if not 0 < form.category_id <= MAX_DB_INTEGER:
        return None, CATEGORY_ERROR
    category = db.get(Category, form.category_id)
    if category is None or category.user_id not in (None, user_id):
        return None, CATEGORY_ERROR
    return form, None


def _copy_form_to_expense(form: ExpenseForm, expense: Expense) -> None:
    """Set the editable fields. user_id and currency never come from the form."""
    expense.amount = form.amount
    expense.expense_date = form.expense_date
    expense.category_id = form.category_id
    expense.description = form.description
    expense.notes = form.notes


def _find_expense_or_404(db: Session, user_id: int, expense_id: int) -> Expense:
    """The user's expense, or a 404. Someone else's expense looks the same as a missing one."""
    expense = None
    # Ids outside the INTEGER range cannot exist (and would make PostgreSQL error).
    if 0 < expense_id <= MAX_DB_INTEGER:
        expense = get_user_expense(db, user_id, expense_id)
    if expense is None:
        raise HTTPException(status_code=404)
    return expense


def _redirect_to_expenses(request: Request, msg: str) -> RedirectResponse:
    # 303 makes the browser GET the list, so a refresh does not submit the form again.
    url = request.url_for("expenses").include_query_params(msg=msg)
    return RedirectResponse(url, status_code=303)


@router.get("/expenses", name="expenses")
async def expenses_page(
    request: Request,
    msg: str = "",
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    context = {
        "user": user,
        "expenses": list_expenses(db, user.id),
        "message": EXPENSE_MESSAGES.get(msg),
    }
    response = templates.TemplateResponse(request, "expenses.html", context)
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/expenses/new", name="expense_new")
async def expense_new_page(
    request: Request,
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    values = {
        "amount": "",
        "expense_date": date.today().isoformat(),
        "category_id": "",
        "description": "",
        "notes": "",
    }
    return _expense_form_page(request, db, user, values)


@router.post("/expenses/new")
async def expense_new_submit(
    request: Request,
    values: dict = Depends(expense_form_values),
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    form, error = _check_expense_form(db, user.id, values)
    if error:
        return _expense_form_page(request, db, user, values, error)
    expense = Expense(user_id=user.id)  # always the signed-in user, never from the form
    _copy_form_to_expense(form, expense)
    db.add(expense)
    db.commit()
    return _redirect_to_expenses(request, "added")


@router.get("/expenses/{expense_id}/edit", name="expense_edit")
async def expense_edit_page(
    request: Request,
    expense_id: int,
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    expense = _find_expense_or_404(db, user.id, expense_id)
    values = _values_from_expense(expense)
    return _expense_form_page(request, db, user, values, expense_id=expense.id)


@router.post("/expenses/{expense_id}/edit")
async def expense_edit_submit(
    request: Request,
    expense_id: int,
    values: dict = Depends(expense_form_values),
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    expense = _find_expense_or_404(db, user.id, expense_id)
    form, error = _check_expense_form(db, user.id, values)
    if error:
        return _expense_form_page(request, db, user, values, error, expense.id)
    _copy_form_to_expense(form, expense)
    db.commit()
    return _redirect_to_expenses(request, "updated")


@router.post("/expenses/{expense_id}/delete", name="expense_delete")
async def expense_delete(
    request: Request,
    expense_id: int,
    user: User | None = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user is None:
        return RedirectResponse(request.url_for("login"), status_code=303)
    # Only finds the expense if it belongs to this user, so nobody can delete others'.
    expense = _find_expense_or_404(db, user.id, expense_id)
    db.delete(expense)
    db.commit()
    return _redirect_to_expenses(request, "deleted")
