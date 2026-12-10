"""SpendWise app entry point.

Run with either:
    python app.py
or:
    uvicorn app:app --reload

Then open http://127.0.0.1:8000
"""

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs

import uvicorn
from fastapi import Depends, FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.db import get_db, hash_password
from database.models import User
from schemas import LoginForm, RegisterForm

DUPLICATE_EMAIL_ERROR = "An account with this email already exists. Try signing in."
TERMS_ERROR = "Please accept the Terms & Conditions and Privacy Policy to create an account."

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="SpendWise")

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

templates = Jinja2Templates(directory=BASE_DIR / "templates")


async def read_form(request: Request) -> dict:
    """Parse a urlencoded form body without needing python-multipart."""
    raw = (await request.body()).decode("utf-8")
    parsed = parse_qs(raw, keep_blank_values=True)
    return {key: values[0] for key, values in parsed.items()}


@app.get("/", name="landing")
async def landing(request: Request):
    return templates.TemplateResponse(request, "landing.html")


@app.get("/login", name="login")
async def login_page(request: Request):
    context = {}
    if request.query_params.get("registered") == "1":
        context["success"] = "Account created. Please sign in."
    return templates.TemplateResponse(request, "login.html", context)


@app.post("/login")
async def login_submit(request: Request):
    form = LoginForm(**await read_form(request))
    # TODO: check the email/password against the database (Step 1 onward).
    return templates.TemplateResponse(
        request,
        "login.html",
        {"error": "Sign-in is not implemented yet.", "email": form.email},
    )


@app.get("/register", name="register")
async def register_page(request: Request):
    return templates.TemplateResponse(request, "register.html")


def _register_error(request: Request, error: str, data: dict):
    """Re-render the form with an error, keeping name/email but never the password."""
    return templates.TemplateResponse(
        request,
        "register.html",
        {"error": error, "name": data.get("name", ""), "email": data.get("email", "")},
    )


@app.post("/register")
async def register_submit(request: Request, db: Session = Depends(get_db)):
    data = await read_form(request)
    try:
        form = RegisterForm(**data)
    except ValidationError as exc:
        # Validators raise friendly messages; drop pydantic's "Value error, " prefix.
        message = exc.errors()[0]["msg"].removeprefix("Value error, ")
        return _register_error(request, message, data)

    if not form.accept_terms:
        return _register_error(request, TERMS_ERROR, data)

    if db.scalar(select(User).where(User.email == form.email)) is not None:
        return _register_error(request, DUPLICATE_EMAIL_ERROR, data)

    db.add(
        User(
            name=form.name,
            email=form.email,
            password_hash=hash_password(form.password),
            terms_accepted_at=datetime.now(timezone.utc),
        )
    )
    try:
        db.commit()
    except IntegrityError:
        # Lost a race with a concurrent sign-up for the same email.
        db.rollback()
        return _register_error(request, DUPLICATE_EMAIL_ERROR, data)

    return RedirectResponse(
        request.url_for("login").include_query_params(registered="1"),
        status_code=303,
    )


@app.get("/terms", name="terms")
async def terms_page(request: Request):
    return templates.TemplateResponse(request, "terms.html")


@app.get("/privacy", name="privacy")
async def privacy_page(request: Request):
    return templates.TemplateResponse(request, "privacy.html")


if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
