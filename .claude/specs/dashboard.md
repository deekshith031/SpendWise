# Feature Spec: Dashboard

> **Updated by `income-and-dashboard-overview.md`:** the dashboard now also shows income, net balance,
> income by source and mixed recent activity. The route lives in `routers/dashboard.py`. Where the two
> specs differ (cards, headings, empty texts, navbar), the newer one applies.

## 1. Overview & Goal
- **Summary:** Adds a read-only `/dashboard` page showing the signed-in user's spending for the current month, a breakdown by category and their most recent expenses. A successful sign-in now lands here. SpendWise already stores expenses but has no screen that shows them.
- **User Story:** As a registered SpendWise user, I want to see my spending summary as soon as I sign in, so that I know where my money is going this month.

## 2. Out of Scope
- Adding, editing or deleting expenses.
- Date-range or category filters, and pagination.
- Budget tracking or "budget left".
- Chart libraries or any JavaScript. The bars are plain CSS.
- The profile page, which comes later (`specs/login-profile-page.md`).
- Currencies other than INR, and Indian digit grouping (`₹1,00,000`).

## 3. Codebase Integration Points
Existing files to modify:
- `app.py` — Add `GET /dashboard`. In `login_submit`, change the success redirect from `landing` to `dashboard`.
- `templates/base.html` — Add a "Dashboard" link next to "Sign out" in the signed-in navbar block. Bump the CSS query string from `?v=4` to `?v=5`.
- `static/css/style.css` — Add dashboard styles, and keep the Dashboard link visible on mobile.
- `tests/test_login.py` — Expect `/dashboard` after sign-in, and remove the `assert "/dashboard" not in page` line.

Existing files to reference (no change):
- `session.py` — `get_current_user` returns the active signed-in `User` or `None`.
- `database/db.py` — `get_db`.
- `database/models.py` — `Expense` and `Category`.
- `tests/conftest.py` — Isolated `db` fixture (needs `TEST_DATABASE_URL`).

New files:
- `database/queries.py` — The three dashboard queries.
- `templates/dashboard.html` — The page, extending `base.html`.
- `tests/test_dashboard.py` — Dashboard tests.

## 4. Technical Design
- **Data / Schema Changes:** None. No new models, columns, migrations or dependencies.

- **Routes / API / Logic:**
  - `GET /dashboard` (route name `dashboard`):
    - Uses `Depends(get_current_user)` and `Depends(get_db)`.
    - Signed out: 303 redirect to `/login`.
    - Signed in: renders `dashboard.html` with `user`, `month`, `categories` and `recent`.
    - Sets `Cache-Control: no-store`, with a comment saying it stops the Back button showing expenses after sign-out.
  - `database/queries.py`. Every function filters by `Expense.user_id == user_id`:
    - `current_month_range() -> tuple[date, date]` — first day of this month and first day of the next. Filter with `>= start` and `< end`.
    - `month_summary(db, user_id)` — `func.coalesce(func.sum(Expense.amount), 0)` as `total` and `func.count(Expense.id)` as `count`, for this month.
    - `spend_by_category(db, user_id)` — join `Category`, `group_by(Category.id)`, returning `name`, `color` and `total` for this month, largest first.
    - `recent_expenses(db, user_id, limit=5)` — all months, ordered by `expense_date` then `id`, both descending, with `joinedload(Expense.category)`.
  - `POST /login`: on success, redirect (303) to `request.url_for("dashboard")`. This overrides the redirect in `specs/login-profile-page.md`.
  - `GET /login` while already signed in also redirects to `/dashboard` (originally `/`).

- **UI / Templates:**
  - Title "Dashboard — SpendWise".
  - A profile card across the top: initials, name, email, "Member since <month year>", and the monthly budget only when one is set.
  - Three stat cards: spent this month, transactions this month, and top category ("—" when there is none).
  - "Recent Transactions" (date, description, category pill, amount) beside "By Category" (bars sized against the largest category). One column below 900px; below 600px each transaction takes two lines.
  - The navbar shows the user's first name, hidden below 600px.
  - Empty states: "No expenses this month." for the category section, and "No expenses yet." for the recent list.
  - The stylesheet query string is `?v=7`.
  - Reuse the existing design tokens (`--paper-card`, `--border`, `--radius-md`, `--ink-muted`). Cards stack on narrow screens, and the table must not overflow at 375px.
  - `base.html`: inside `{% if user %}`, before the sign-out form, add `<a href="{{ request.url_for('dashboard') }}" class="nav-dashboard">Dashboard</a>`.
  - `style.css` currently hides `.nav-links a:not(.nav-cta)` below 600px. Change it to `.nav-links a:not(.nav-cta):not(.nav-dashboard)`.

- **Validation & Edge Cases:**
  - There is no form input, so no Pydantic model is needed.
  - No cookie, a tampered or expired cookie, or a deactivated or deleted user: redirect to `/login`.
  - The user id comes only from the signed cookie, never from the URL.
  - Last month's expenses are not in the month total, but can appear under recent expenses.
  - When there are no category rows, no percentage is calculated, so there is no divide-by-zero.
  - Jinja2 autoescaping stays on for descriptions and names. Do not use `|safe`.

- **Beginner-Friendly Approach:** The route checks who is signed in, asks the database for that user's totals, and passes the results to a Jinja2 template. It uses the common tutorial patterns of a protected route with FastAPI `Depends`, and SQLAlchemy `select` with `func.sum` and `group_by`, so the database does the adding.

## 5. Step-by-Step Implementation Plan
1. Write `tests/test_dashboard.py` and update `tests/test_login.py`. Run `pytest` and confirm the new expectations fail.
2. Create `database/queries.py`.
3. Create `templates/dashboard.html`.
4. Add `GET /dashboard` to `app.py`, and change the `login_submit` redirect.
5. Add the navbar link and bump the CSS version in `templates/base.html`.
6. Add the styles to `static/css/style.css`.
7. Run `pytest` and confirm everything passes.
8. Add a few expenses with `/seed-expense` and check the page at desktop width and 375px.
9. Give the 5-line plain-language explanation required by `CLAUDE.md`.

## 6. Verification & Acceptance Criteria
Manual checks:
- [ ] Signing in lands on `/dashboard`.
- [ ] The month total, count and category amounts match the expenses added.
- [ ] A new account sees `₹0.00`, a count of 0 and both empty states.
- [ ] Opening `/dashboard` while signed out redirects to `/login`.
- [ ] After "Sign out", pressing Back does not show the dashboard.
- [ ] The Dashboard link shows only when signed in, including at 375px.
- [ ] The page has no horizontal overflow at 375px.

Tests to add (isolated test database only):
- [ ] Signed-out and tampered-cookie requests return 303 to `/login`.
- [ ] A deactivated user with an existing session is redirected.
- [ ] Totals and category sums are correct, with the largest category first.
- [ ] Last month's expense is excluded from the month total.
- [ ] Another user's expenses never appear.
- [ ] A new user sees the empty states.
- [ ] Only the 5 newest expenses are listed.
- [ ] A description containing `<script>` is escaped.
- [ ] The response has `Cache-Control: no-store`.
- [ ] Sign-in redirects to `/dashboard`.

## Assumptions
- Confirmed with the project owner: the dashboard is read-only and is where sign-in lands.
- "This month" means the calendar month of the server's local date.
- Test data is added with `/seed-expense`, which needs the system categories (`python -m database.db`).
