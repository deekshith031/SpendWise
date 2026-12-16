# Feature Spec: Login and Logout

## 1. Overview & Goal
- **Summary:** Lets a registered user sign in with email and password and sign out again. A successful sign-in sets a signed, HTTP-only session cookie that identifies the user on later requests. Logout clears that cookie. This replaces the stub in `POST /login` and is the foundation for scoping all future expense data to the authenticated user.
- **User Story:** As a registered SpendWise user, I want to sign in with my email and password and sign out when I'm done, so that my expense data stays private to me.

## 2. Out of Scope
- "Remember me", password reset, forgot-password, email verification, change password.
- Login rate limiting, account lockout, CAPTCHA (noted as a follow-up risk).
- Server-side session storage or session revocation lists (the session is a stateless signed cookie).
- CSRF tokens beyond `SameSite=Lax` cookies (a follow-up once more state-changing forms exist).
- A dashboard page and expense CRUD. After sign-in the user is sent to the existing landing page `/`.
- Changing `templates/base.html` (the navbar keeps showing "Sign in / Get started"; see Assumptions).
- Moving existing tests into `tests/` or wiring `init_db()` into app startup.
- Social/OAuth login, 2FA.
- Timing-attack hardening for unknown emails (the generic error message still hides whether the email exists).

## 3. Codebase Integration Points
Confirmed during inspection:
- `app.py` — Replace the `# TODO` stub in `login_submit` (currently always re-renders "Sign-in is not implemented yet."). Add `POST /logout`, and make the existing `landing` handler pass the signed-in user to its template. Reuse `read_form`, `templates`, the `_register_error`-style helper pattern, and `RedirectResponse(..., status_code=303)`.
- `schemas.py` — `LoginForm` exists with lenient `email`/`password` strings; add email normalisation (strip, lowercase) and a length cap, but no strength rules (register enforces those).
- `config.py` — Add required `secret_key: str` to `Settings` (and optional session lifetime, see Technical Design).
- `.env.example` — Add a `SECRET_KEY=` placeholder with a generation hint. The real `.env` stays out of git.
- `database/db.py` — Has `hash_password` (format `scrypt$n$r$p$salt_b64$hash_b64`) but **no verify function**. Add `verify_password(password, stored_hash) -> bool` next to it.
- `database/models.py` — `User` has `id`, `email` (unique, lower-cased by a validator), `password_hash`, `is_active`. No schema change needed.
- `templates/login.html` — Already renders `error`/`success` banners. Needs the submitted `email` re-filled via `value="{{ email|default('') }}"` (the route already passes `email`). Form `action` stays `/login`.
- `templates/base.html` — (revised after implementation) The navbar shows "Sign in" / "Get started" when signed out and a "Sign out" button (POST `logout` form, class `nav-signout`) in the same spot when signed in. All page routes pass `user` to their template.
- `templates/landing.html` — In the hero actions, when a user is signed in, show "Welcome back, {{ user.name }}!" in place of "Create free account". The Sign out button is no longer in the hero.
- `static/css/style.css` — Reuse `.hero-btn` and existing design tokens (`--ink`, `--paper`, `--accent`). Add only the minimum for the signed-in greeting/sign-out button, with a mobile check.
- `tests/conftest.py` — Provides the isolated `db` fixture (requires `TEST_DATABASE_URL`).
- `tests/test_register.py` — Shows the `client` fixture pattern (override `get_db`) to copy. Its `/login?registered=1` banner tests must keep passing.
- `test_legal_pages.py` (repo root) — Requests `/login`; must keep passing.

New (proposed):
- `session.py` — Sign/verify the session cookie value using stdlib `hmac`/`hashlib`/`base64`/`time`, plus a `get_current_user` FastAPI dependency. Chosen over Starlette's `SessionMiddleware` because that needs `itsdangerous`, which is **not installed** (verified); this avoids a new dependency.
- `tests/test_login.py` — Login/logout/session tests.

## 4. Technical Design
- **Data / Schema Changes:** None. No migration. Uses existing `users.email`, `users.password_hash`, `users.is_active`.

- **Session cookie (`session.py`):**
  - Name `spendwise_session`. Value: `<user_id>.<issued_at_unix>.<signature>`, where signature = URL-safe base64 of `HMAC-SHA256(secret_key, "<user_id>.<issued_at>")`.
  - Verify with `hmac.compare_digest`; reject malformed values, bad signatures, and values older than `SESSION_MAX_AGE` (default 7 days, enforced server-side from `issued_at`, not just via cookie `Max-Age`).
  - Attributes: `HttpOnly`, `SameSite=Lax`, `Path=/`, `Max-Age=SESSION_MAX_AGE`, `Secure` when the request scheme is https (or a `COOKIE_SECURE` setting is on). No user data other than the id is stored in the cookie.
  - Functions: `create_session_token(user_id) -> str`, `read_session_token(token) -> int | None`, `set_session_cookie(response, user_id, secure)`, `clear_session_cookie(response)`.
  - `get_current_user(request, db=Depends(get_db)) -> User | None`: reads cookie, loads the user by id, returns `None` if missing, invalid, or `is_active` is false.

- **Routes / Logic:**
  - `GET /` (existing, name `landing`): now also takes `db` and passes `user` (from `get_current_user`, or `None`) to `landing.html`.
  - `GET /login` (existing, name `login`): if already authenticated, 303 redirect to `/dashboard` (originally `/`); otherwise unchanged (keeps the `registered=1` banner).
  - `POST /login` (replaces stub; now takes `db: Session = Depends(get_db)`):
    1. Parse via `read_form` → `LoginForm`.
    2. If email or password is empty, re-render `login.html` with "Please enter your email and password." (status 200, consistent with register errors).
    3. Look up `User` by normalised email. If found and active, call `verify_password`.
    4. On unknown email, wrong password, or `is_active` false: re-render with the single generic message **"Incorrect email or password."** (never reveal which part was wrong or that an account is disabled). Re-fill the email, never the password.
    5. On success: 303 redirect to `/` with the session cookie set.
  - `POST /logout` (name `logout`): clears the cookie and 303-redirects to `/login`. POST-only so a link/image/prefetch can't log a user out. Works (idempotently) when not logged in.
  - `verify_password(password, stored_hash) -> bool` in `database/db.py`: parse the `scrypt$n$r$p$salt$hash` format, recompute with `hashlib.scrypt`, compare with `hmac.compare_digest`; return `False` (never raise) on any malformed hash.

- **Config:** `SECRET_KEY` required (no default, never hardcoded), minimum 32 characters, validated in `Settings`. Optional `session_max_age_seconds: int = 604800` and `cookie_secure: bool = False`. Note `get_settings()` stays lazy so importing the app and the legal-page tests still don't need env vars; settings are read only when a session is created/verified.

- **UI / Templates:**
  - `login.html`: re-fill email on error; keep the existing banner markup. No other layout change.
  - `landing.html`: wrap the hero actions in `{% if user %}` showing "Hi, {{ user.name }}" and `<form method="POST" action="{{ request.url_for('logout') }}"><button class="hero-btn">Sign out</button></form>`, `{% else %}` the current "Create free account" link. Use `request.url_for(...)` per project rules; Jinja autoescaping handles the name.
  - Sign out lives on the landing page because `base.html` must not be modified.

- **Validation & Edge Cases:**
  - Email trimmed and lower-cased; passwords never trimmed or logged.
  - Over-long email/password (beyond the register limits of 255/128) are rejected as incorrect credentials without running scrypt on huge input.
  - Tampered, truncated, wrong-key, or expired cookies → treated as logged out, no 500.
  - A cookie for a deleted or deactivated user → logged out.
  - Open redirects: no `next` parameter in this iteration; redirects use fixed internal targets.
  - Passwords and hashes are never included in templates, logs, or error text.
  - All future expense queries must call `get_current_user` and filter by `user.id` (stated for later features).

## 5. Step-by-Step Implementation Plan
1. Add `secret_key` (min length validated), `session_max_age_seconds`, `cookie_secure` to `Settings` in `config.py`; add `SECRET_KEY=` to `.env.example`; ask the developer to set a real value in their local `.env` and `TEST_DATABASE_URL` env.
2. Add `verify_password` to `database/db.py` (inverse of `hash_password`, constant-time compare, safe on malformed input).
3. Tighten `LoginForm` in `schemas.py` (normalise email, length caps) without strength rules.
4. Create `session.py` with token sign/verify, cookie set/clear helpers, and the `get_current_user` dependency.
5. Implement `POST /login` in `app.py` (generic error, redirect + cookie on success) and redirect authenticated users away from `GET /login`.
6. Add `POST /logout` to `app.py`; make the `landing` handler pass `user` to the template.
7. Update `templates/landing.html` (signed-in greeting + Sign out form) and `templates/login.html` (re-fill the email).
8. Add the minimal styles to `static/css/style.css` using existing tokens; check at mobile widths.
9. Write `tests/test_login.py` (see section 6); run `pytest` and confirm all existing tests still pass.
10. Manually smoke-test: register → sign in → landing shows your name → sign out → landing shows "Create free account" again.

## 6. Verification & Acceptance Criteria
- [ ] Registering then signing in with the same credentials redirects to `/` and the landing page shows the user's name and a Sign out button.
- [ ] Wrong password and unknown email both show the identical "Incorrect email or password." message; the email field is re-filled and the password field is empty.
- [ ] Email matching is case-insensitive and ignores surrounding spaces.
- [ ] The cookie `spendwise_session` is `HttpOnly`, `SameSite=Lax`, and `Secure` over HTTPS; its value contains no password or hash.
- [ ] Without a session the landing page shows no Sign out button; after "Sign out" the cookie is cleared, the user lands on `/login`, and `/` shows "Create free account" again.
- [ ] Visiting `/login` while signed in redirects to `/`.
- [ ] A deactivated user (`is_active = false`) cannot sign in and an existing session for them stops working.
- [ ] `/logout` via GET returns 405; POST while signed out still redirects to `/login`.
- [ ] The app starts without errors when `SECRET_KEY` is set, and the layout is usable at ~375px width.
- [ ] Tests to add in `tests/test_login.py` (all using the isolated `db` fixture and `get_db` override, never the dev database). Every test user is created through the existing `POST /register` (same `VALID` payload pattern as `tests/test_register.py`) and then signs in with that same email and password. No hardcoded fake users and no seeded demo account:
  - `verify_password`: correct, wrong, and malformed-hash cases; round-trip with `hash_password`.
  - Session token: round-trip; tampered signature; wrong key; expired (patch time); malformed strings.
  - `POST /login` happy path: 303 to `/`, Set-Cookie present with `HttpOnly` and `SameSite=lax`.
  - `POST /login` failures: wrong password, an email that was never registered, empty fields, inactive user, over-long input; assert no cookie is set and the message is generic.
  - Email case/whitespace normalisation.
  - `GET /`: signed out shows "Create free account" and no Sign out; signed in shows the user's name and the Sign out form.
  - `POST /logout`: clears the cookie and redirects to `/login`; `/` is signed out afterwards; GET returns 405.
  - `GET /login` redirects when authenticated.
  - Cookie for a deleted user is rejected.
  - Regression: existing `tests/test_register.py` and `test_legal_pages.py` still pass.

## Assumptions
- No dashboard exists yet, so the existing landing page `/` is the post-login target. (Revised: `base.html` was later edited at the user's request, so Sign out now lives in the navbar and reflects login state on every page.)
- Only users already stored in the `users` table can sign in; the spec adds no seeded or fixed accounts.
- Stateless HMAC-signed cookie with a 7-day lifetime is acceptable; no server-side revocation.
- Failed logins return HTTP 200 with the re-rendered form, matching the existing register error style.
- No new dependencies: signing uses the standard library because `itsdangerous` isn't installed.
