# Feature Spec: User Registration

## 1. Overview & Goal
- **Summary:** Turn the existing `/register` form into a working sign-up flow. A visitor submits name, email, password, and terms consent; the server validates the input, rejects duplicate emails, stores a salted password hash with a terms-acceptance timestamp, and sends the user to the sign-in page. This is the first step of authentication and is required before login and per-user expenses can work.
- **User Story:** As a new visitor, I want to create a SpendWise account with my email and a password, so that I can sign in later and track my own expenses privately.

**Assumptions (no product decision was available, so these were chosen):**
- After a successful sign-up the user is redirected to `/login` with a success notice. They are NOT auto-logged-in (sessions do not exist yet).
- Password rule: 8–128 characters, no composition rules.
- Email addresses are unique case-insensitively (the `User.email` validator already lowercases and strips).
- The `users` table already exists in the target database (`python -m database.db`); `init_db()` is not wired into app startup and stays that way.

## 2. Out of Scope
- Login, logout, session/cookie handling, a session secret in `config.py`, a "current user" dependency.
- Auto-login after registration.
- Email verification, password reset, "forgot password".
- Rate limiting, CAPTCHA, account-enumeration hardening.
- Password strength meter, show/hide password toggle, confirm-password field.
- Editing profile, monthly budget, or deleting an account.
- Wiring `init_db()` into app startup or adding migrations (Alembic).
- Changing `templates/base.html`, the `/terms` and `/privacy` pages, or the existing `# TODO` in `login_submit`.

## 3. Codebase Integration Points
Confirmed during inspection:
- `app.py` — `register_submit` ends in a TODO and always returns "Registration is not implemented yet."; replace with validation, duplicate check, user creation, and a 303 redirect. Add `db: Session = Depends(get_db)`. `login_page` must read `?registered=1` and pass a success message to the template. Reuse `read_form` (already avoids `python-multipart`).
- `schemas.py` — `RegisterForm` is intentionally lenient ("stricter validation comes with the auth feature"); add trimming and length/format validators here.
- `database/models.py` — `User` already has `name`, `email` (unique, lowercased via `@validates`), `password_hash`, `terms_accepted_at` (required), `is_active`. No schema change needed.
- `database/db.py` — reuse `hash_password()` (salted scrypt) and `get_db()`. Do not reimplement hashing.
- `templates/register.html` — already renders `error`, `name`, `email`; add `minlength`/`maxlength` attributes only. Never echo the password.
- `templates/login.html` — add a success banner shown after the registration redirect.
- `static/css/style.css` — add one `.auth-success` rule beside `.auth-error` using existing tokens (`--accent`, `--accent-light`); verify at mobile width.
- `config.py` — reference only; `DATABASE_URL` is read lazily.
- `tests/conftest.py` — reuse the `db` fixture (isolated `TEST_DATABASE_URL`, per-test rollback).
- `test_legal_pages.py` (repo root) — two register tests (`test_register_without_accepting_terms_shows_error`, `test_register_with_terms_accepted_passes_consent_check`) POST to `/register`; they must be updated for the new behaviour (see Step 8).

New files:
- `tests/test_register.py` — new: registration route and schema tests.
- `specs/registration.md` — this spec.

## 4. Technical Design

### Data / Schema Changes
None. The existing `users` table and `User` model are sufficient. Uniqueness is enforced by the unique constraint on `users.email`.

### Routes / API / Logic
- `GET /register` — unchanged.
- `POST /register` — `async def register_submit(request: Request, db: Session = Depends(get_db))`
  1. `data = await read_form(request)`.
  2. Validate with `RegisterForm`. On `pydantic.ValidationError`, re-render `register.html` (status 200, consistent with the current handler) with the first error message as `error` and the submitted `name`/`email`.
  3. If `accept_terms` is false, keep the existing error text: "Please accept the Terms & Conditions and Privacy Policy to create an account."
  4. Check for an existing user: `db.scalar(select(User).where(User.email == form.email))` (email already normalized). If found, re-render with "An account with this email already exists. Try signing in." (preserve name/email).
  5. Create `User(name=form.name, email=form.email, password_hash=hash_password(form.password), terms_accepted_at=datetime.now(timezone.utc))`, `db.add`, `db.commit()`.
  6. Catch `IntegrityError` on commit (race on unique email): `db.rollback()` and show the same duplicate-email error.
  7. On success return `RedirectResponse(request.url_for("login").include_query_params(registered="1"), status_code=303)`.
- `GET /login` — if `request.query_params.get("registered") == "1"`, pass `success="Account created. Please sign in."` to the template.
- `RegisterForm` rules (in `schemas.py`):
  - `name`: stripped, 1–120 chars.
  - `email`: stripped, lowercased, max 255, simple pattern check (`local@domain.tld`, no spaces). Do NOT add `email-validator` / `EmailStr` (no new dependencies).
  - `password`: not stripped, 8–128 chars.
  - `accept_terms`: keep the existing `checkbox_present` validator.
  - Defaults stay `""` so missing fields produce validation messages rather than 422/500.

### UI / Templates
- Same layout and classes as today; single `auth-error` banner (existing pattern), first error only.
- The re-rendered form keeps name and email, never the password.
- Add `minlength="8" maxlength="128"` to the password input and `maxlength` to name/email inputs (browser hint only; the server is the authority).
- The login page shows a green `.auth-success` banner after the redirect.
- CSS uses existing tokens only; check at ≤480px width so the banner does not overflow `--auth-width`.
- Always pass `request` first to `TemplateResponse` and use `request.url_for(...)` for links.

### Validation & Edge Cases
- Whitespace-only name or email → error. Leading/trailing spaces trimmed.
- `Asha@Example.com` and `asha@example.com` are the same account (duplicate error).
- Password of 7 chars rejected; 8 accepted; 129 rejected. Non-ASCII passwords work (hashed as UTF-8).
- Terms unchecked → error, no user created.
- A duplicate email never reveals or alters the existing account.
- Passwords are never stored, logged, echoed, or put in the redirect URL; only `password_hash` is persisted.
- Missing or garbled form body → validation error, not a 500.
- Concurrent duplicate submits → exactly one user; the other gets the duplicate error (via `IntegrityError`).
- No open redirect: the redirect target is built from the named route, not user input.
- Tests must never touch the live development database (override `get_db` with the isolated test DB).

## 5. Step-by-Step Implementation Plan
1. Confirm the `users` table exists in the dev database (`python -m database.db`) and `.env` has `DATABASE_URL`.
2. In `schemas.py`, add validators to `RegisterForm` (name, email, password) and update the module docstring.
3. In `app.py`, import `Depends`, `Session`, `select`, `IntegrityError`, `RedirectResponse`, `ValidationError`, `User`, `get_db`, `hash_password`.
4. Rewrite `register_submit` per the Routes section (validation → terms check → duplicate check → create → redirect).
5. Update `login_page` to pass the `success` message when `?registered=1`.
6. Update `register.html` (length attributes) and `login.html` (success banner); add `.auth-success` to `style.css`.
7. Add `tests/test_register.py` using the `db` fixture and `app.dependency_overrides[get_db]`.
8. Update the two register tests in `test_legal_pages.py` so they override `get_db` with the test database (consent-error test) and assert the redirect instead of "not implemented" (accepted test), or move them into `tests/test_register.py`.
9. Run `pytest` (with `TEST_DATABASE_URL` set to a separate test database), then walk through the flow in the browser at desktop and mobile widths.

## 6. Verification & Acceptance Criteria
- [ ] Submitting a valid name/email/password with terms ticked creates one `users` row and redirects (303) to `/login?registered=1`, which shows the success banner.
- [ ] The stored `password_hash` starts with `scrypt$`, differs from the submitted password, and `terms_accepted_at` is set.
- [ ] Registering the same email again (including different letter case) shows the duplicate-email error and creates no second row.
- [ ] A password shorter than 8 characters, an invalid email, an empty/whitespace name, and unticked terms each show an error and create no user.
- [ ] On every error the name and email are preserved and the password field is empty.
- [ ] The page works and the banner fits at mobile width; no console errors.
- [ ] Tests to add (`tests/test_register.py`, using the isolated test DB via `get_db` override, never the dev DB):
  - [ ] Happy path: redirect status/location, user row exists, email lowercased, hash not equal to password.
  - [ ] Duplicate email (same and mixed case) → error, still one row.
  - [ ] Parametrized invalid inputs: short password, 129-char password, bad email, blank name, missing terms.
  - [ ] Whitespace trimming of name and email.
  - [ ] `IntegrityError` path (simulated by monkeypatching) → friendly error, session usable afterwards.
  - [ ] `GET /login?registered=1` shows the success banner; `GET /login` does not.
  - [ ] `RegisterForm` unit tests for each validator.
- [ ] Existing tests in `test_legal_pages.py` and `tests/test_database.py` still pass after Step 8.
