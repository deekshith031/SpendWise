# CLAUDE.md

## Project Context
SpendWise is a personal finance and expense-tracking web application (displaying amounts in INR `₹`). It uses FastAPI and Jinja2 templates for the UI, with authentication and expense persistence adopting SQLAlchemy, Pydantic, and PostgreSQL.

## Architecture
- `app.py` — FastAPI entry point, static files mount, `Jinja2Templates` config, and route handlers
- `database/db.py` — SQLAlchemy engine, session management (`get_db`), and initialization (`init_db`, `seed_db`)
- `database/models.py` — SQLAlchemy ORM models (e.g., `User`, `Expense`) — planned, not created yet
- `config.py` — Pydantic `Settings` (`get_settings()`); `DATABASE_URL` is required and read from `.env` (template: `.env.example`)
- `schemas.py` — Pydantic models for form and payload validation
- `templates/` — Jinja2 HTML templates extending `templates/base.html` (`landing.html`, `login.html`, `register.html`, etc.)
- `static/` — Plain CSS (`static/css/style.css`) and Vanilla JS (`static/js/main.js`)
- `tests/` — `pytest` test suite using FastAPI `TestClient` — planned; tests currently live in `test_legal_pages.py` at the repo root
- The DB engine is created lazily (`get_engine()`), so importing the app and running the current tests needs neither `DATABASE_URL` nor a running PostgreSQL. `init_db()` is not yet wired into app startup.

## Preferred Libraries
- Use **FastAPI** and **Jinja2** for routes and HTML rendering
- Use **SQLAlchemy** for ORM and **PostgreSQL** (`psycopg`) for the database
- Use **Pydantic** for input/form validation
- Use **signed HTTP-only session cookies** for browser authentication (not localStorage JWTs)
- Use **Vanilla JS** and plain **CSS** for frontend interactivity and styling (no React, Tailwind, or Node build tools)
- Use **pytest** and **httpx** for testing
- Do not introduce new dependencies unless necessary (note: `app.py` uses `read_form` so `python-multipart` is not required unless file uploads are added)

## Commands
- Always use the virtual environment: `.\venv\Scripts\Activate.ps1` (or `.\venv\Scripts\python.exe`)
- Install dependencies: `pip install -r requirements.txt`
- Configure the database: copy `.env.example` to `.env` and set `DATABASE_URL`
- Run dev server: `uvicorn app:app --reload` (or `python app.py`)
- Run tests: `pytest`

## Critical Rules
- Always pass `request` as the first argument to `templates.TemplateResponse(request, "...")` and use `{{ request.url_for('...') }}` for internal links and static assets.
- Do not modify `templates/base.html`, unrelated UI sections, or existing `# TODO` placeholders unless the task specifically asks for it.
- Never hardcode `DATABASE_URL`, secrets, or credentials—load them from `.env` (and keep `.env` out of git).
- Never store plaintext passwords; always hash passwords and scope every expense query/edit/delete to the authenticated user.
- Never run `pytest` against the live development PostgreSQL database; override `get_db` with an isolated test database.
- Keep `static/css/style.css` design tokens (`--ink`, `--paper`, `--accent`, etc.) consistent and verify mobile responsiveness.
- Run `pytest` after every code change to ensure existing routes and new features pass.