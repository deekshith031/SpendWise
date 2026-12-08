"""SpendWise app entry point.

Run with either:
    python app.py
or:
    uvicorn app:app --reload

Then open http://127.0.0.1:8000
"""

from pathlib import Path
from urllib.parse import parse_qs

import uvicorn
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from schemas import LoginForm, RegisterForm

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
    return templates.TemplateResponse(request, "login.html")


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


@app.post("/register")
async def register_submit(request: Request):
    form = RegisterForm(**await read_form(request))
    if not form.accept_terms:
        return templates.TemplateResponse(
            request,
            "register.html",
            {
                "error": "Please accept the Terms & Conditions and Privacy Policy to create an account.",
                "name": form.name,
                "email": form.email,
            },
        )
    # TODO: create the user in the database (Step 1 onward).
    return templates.TemplateResponse(
        request,
        "register.html",
        {"error": "Registration is not implemented yet.", "name": form.name, "email": form.email},
    )


@app.get("/terms", name="terms")
async def terms_page(request: Request):
    return templates.TemplateResponse(request, "terms.html")


@app.get("/privacy", name="privacy")
async def privacy_page(request: Request):
    return templates.TemplateResponse(request, "privacy.html")


if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
