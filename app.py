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
from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.db import get_db, hash_password, verify_password
from database.models import User
from database.queries import (
    current_month_range,
    month_summary,
    recent_expenses,
    spend_by_category,
)
from schemas import (
    EMAIL_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    DateRangeForm,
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
    accept_terms: str = Form(""),  # a checkbox only sends a value when ticked
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    # What we show again if something goes wrong (never the password).
    data = {"name": name, "email": email}

    # Step 1: check the input with Pydantic.
    try:
        form = RegisterForm(
            name=name, email=email, password=password, accept_terms=accept_terms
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
