"""SpendWise app entry point.

Run with either:
    python app.py
or:
    uvicorn app:app --reload

Then open http://127.0.0.1:8000
"""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.db import get_db, hash_password, verify_password
from database.models import Category, Expense, User
from database.queries import (
    available_categories,
    current_month_range,
    get_user_expense,
    list_expenses,
    month_summary,
    recent_expenses,
    spend_by_category,
)
from schemas import (
    EMAIL_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    DateRangeForm,
    ExpenseForm,
    LoginForm,
    RegisterForm,
)
from session import clear_session_cookie, get_current_user, set_session_cookie

DUPLICATE_EMAIL_ERROR = "An account with this email already exists. Try signing in."
LOGIN_EMPTY_ERROR = "Please enter your email and password."
LOGIN_FAILED_ERROR = "Incorrect email or password."
DATE_MISSING_ERROR = "Please choose both a start and an end date."
DATE_INVALID_ERROR = "Please enter valid dates."
TERMS_ERROR = "Please accept the Terms & Conditions and Privacy Policy to create an account."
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

# Largest value a PostgreSQL INTEGER id column can hold.
MAX_DB_INTEGER = 2_147_483_647

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="SpendWise")

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

templates = Jinja2Templates(directory=BASE_DIR / "templates")


@app.get("/", name="landing")
async def landing(request: Request, user: User | None = Depends(get_current_user)):
    return templates.TemplateResponse(request, "landing.html", {"user": user})


@app.get("/login", name="login")
async def login_page(request: Request, user: User | None = Depends(get_current_user)):
    if user is not None:
        return RedirectResponse(request.url_for("landing"), status_code=303)
    context = {"user": None}
    if request.query_params.get("registered") == "1":
        context["success"] = "Account created. Please sign in."
    return templates.TemplateResponse(request, "login.html", context)


def _login_error(request: Request, error: str, email: str):
    """Re-render the form with an error, keeping the email but never the password.

    A failed sign-in never signs anyone in, so the navbar shows the signed-out state.
    """
    return templates.TemplateResponse(
        request, "login.html", {"error": error, "email": email, "user": None}
    )


@app.post("/login")
async def login_submit(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    db: Session = Depends(get_db),
):
    form = LoginForm(email=email, password=password)  # also trims/lowercases the email
    if not form.email or not form.password:
        return _login_error(request, LOGIN_EMPTY_ERROR, form.email)

    user = None
    if len(form.email) <= EMAIL_MAX_LENGTH and len(form.password) <= PASSWORD_MAX_LENGTH:
        user = db.scalar(select(User).where(User.email == form.email))

    # One generic message for unknown email, wrong password, or a disabled account.
    if (
        user is None
        or not user.is_active
        or not verify_password(form.password, user.password_hash)
    ):
        return _login_error(request, LOGIN_FAILED_ERROR, form.email)

    response = RedirectResponse(request.url_for("dashboard"), status_code=303)
    set_session_cookie(response, user.id, secure=request.url.scheme == "https")
    return response


@app.post("/logout", name="logout")
async def logout(request: Request):
    response = RedirectResponse(request.url_for("login"), status_code=303)
    clear_session_cookie(response)
    return response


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


@app.get("/dashboard", name="dashboard")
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
    # The queries use "< end", so add a day to include the chosen end date.
    end_exclusive = end_date + timedelta(days=1)
    is_this_month = (start_date, end_date) == _this_month()
    context = {
        "user": user,
        "month": month_summary(db, user.id, start_date, end_exclusive),
        "categories": spend_by_category(db, user.id, start_date, end_exclusive),
        "recent": recent_expenses(db, user.id),
        "start": start_date,
        "end": end_date,
        "filter_error": filter_error,
        "period_label": "this month" if is_this_month else "in this period",
    }
    response = templates.TemplateResponse(request, "dashboard.html", context)
    # Stop the browser keeping a copy, so Back after sign-out can't show expenses.
    response.headers["Cache-Control"] = "no-store"
    return response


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


def _expense_error_message(exc: ValidationError) -> str:
    """One friendly message for the first problem Pydantic found."""
    error = exc.errors()[0]
    if error["type"] == "value_error":  # our own validators already wrote a message
        return error["msg"].removeprefix("Value error, ")
    return EXPENSE_FIELD_ERRORS[error["loc"][0]]


def _check_expense_form(db: Session, user_id: int, values: dict):
    """Validate the form. Returns (form, None) if valid, or (None, error message)."""
    try:
        form = ExpenseForm(**values)
    except ValidationError as exc:
        return None, _expense_error_message(exc)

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


@app.get("/expenses", name="expenses")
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


@app.get("/expenses/new", name="expense_new")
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


@app.post("/expenses/new")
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


@app.get("/expenses/{expense_id}/edit", name="expense_edit")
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


@app.post("/expenses/{expense_id}/edit")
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


@app.post("/expenses/{expense_id}/delete", name="expense_delete")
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


@app.get("/register", name="register")
async def register_page(
    request: Request, user: User | None = Depends(get_current_user)
):
    return templates.TemplateResponse(request, "register.html", {"user": user})


def _register_error(
    request: Request, error: str, data: dict, user: User | None = None
):
    """Re-render the form with an error, keeping name/email but never the password."""
    return templates.TemplateResponse(
        request,
        "register.html",
        {
            "error": error,
            "name": data.get("name", ""),
            "email": data.get("email", ""),
            "user": user,
        },
    )


def _email_taken(db: Session, email: str) -> bool:
    return db.scalar(select(User).where(User.email == email)) is not None


def _create_user(db: Session, form: RegisterForm) -> None:
    """Save a new user. Only the bcrypt hash is stored, never the real password."""
    db.add(
        User(
            name=form.name,
            email=form.email,
            password_hash=hash_password(form.password),
            terms_accepted_at=datetime.now(timezone.utc),
        )
    )
    db.commit()


@app.post("/register")
async def register_submit(
    request: Request,
    name: str = Form(""),
    email: str = Form(""),
    password: str = Form(""),
    confirm_password: str = Form(""),
    accept_terms: str = Form(""),  # a checkbox only sends a value when ticked
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    # What we show again if something goes wrong (never the password).
    data = {"name": name, "email": email}

    # Step 1: check the input with Pydantic.
    try:
        form = RegisterForm(
            name=name,
            email=email,
            password=password,
            confirm_password=confirm_password,
            accept_terms=accept_terms,
        )
    except ValidationError as exc:
        # Validators raise friendly messages; drop pydantic's "Value error, " prefix.
        message = exc.errors()[0]["msg"].removeprefix("Value error, ")
        return _register_error(request, message, data, current_user)

    # Step 2: the user must accept the terms.
    if not form.accept_terms:
        return _register_error(request, TERMS_ERROR, data, current_user)

    # Step 3: the email must not be registered already.
    if _email_taken(db, form.email):
        return _register_error(request, DUPLICATE_EMAIL_ERROR, data, current_user)

    # Step 4: save the user.
    try:
        _create_user(db, form)
    except IntegrityError:
        # Two people signed up with the same email at the same moment.
        db.rollback()
        return _register_error(request, DUPLICATE_EMAIL_ERROR, data, current_user)

    # Step 5: send them to the login page with a success message.
    return RedirectResponse(
        request.url_for("login").include_query_params(registered="1"),
        status_code=303,
    )


@app.get("/terms", name="terms")
async def terms_page(request: Request, user: User | None = Depends(get_current_user)):
    return templates.TemplateResponse(request, "terms.html", {"user": user})


@app.get("/privacy", name="privacy")
async def privacy_page(request: Request, user: User | None = Depends(get_current_user)):
    return templates.TemplateResponse(request, "privacy.html", {"user": user})


if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
