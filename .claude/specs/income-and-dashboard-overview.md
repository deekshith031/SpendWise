# Feature Spec: Income and Dashboard Overview

## 1. Overview & Goal
- **Summary:** Adds an Income section (list, add, edit, delete) and turns the dashboard into an overview of income and expenses. The routes move from `app.py` into `routers/` first, with no behaviour change.
- **User Story:** As a signed-in SpendWise user, I want to record my income as well as my expenses, so that I can see what I have left over for any period.

## 2. Out of Scope
- Pagination, search and CSV export.
- Custom income sources, recurring income and currencies other than INR.
- Chart libraries. The bars are plain CSS.
- Changes to the Terms and Privacy pages.

## 3. Codebase Integration Points
- `app.py` — Keeps the app object, the static mount and the `include_router` calls.
- `helpers.py`, `routers/` — **New.** Shared helpers, and one router file per area. Route names are unchanged.
- `database/models.py` — New `Income` model and `User.income`.
- `database/queries.py` — New income queries and `recent_activity`.
- `schemas.py` — `INCOME_SOURCES` and `IncomeForm`. `TransactionForm` holds the fields shared with `ExpenseForm`.
- `templates/income.html`, `templates/income_form.html` — **New.**
- `templates/dashboard.html`, `templates/base.html`, `static/css/style.css` — Overview layout, navigation and styles.

## 4. Technical Design

### Data / Schema Changes
One new table, `income`. Existing tables do not change.

| Column | Type | Notes |
|---|---|---|
| `id` | Integer | Primary key |
| `user_id` | FK to `users.id` | `ON DELETE CASCADE` |
| `amount` | Numeric(12, 2) | Check: greater than 0 |
| `currency` | String(3) | Default `INR` |
| `income_date` | Date | Indexed together with `user_id` |
| `source` | String(30) | Salary, Freelance, Business, Interest, Gift or Other |
| `description` | String(200) | Required |
| `notes` | Text | Optional, at most 1000 characters |
| `created_at`, `updated_at` | Timestamp with time zone | Set automatically |

The app does not create tables at startup. Run `python -m database.db` once per database. It only adds missing tables and default categories.

### Routes
| Method | Path | Name | What it does |
|---|---|---|---|
| GET | `/income` | `income` | All of the user's income, newest first |
| GET, POST | `/income/new` | `income_new` | Add form and submit |
| GET, POST | `/income/{income_id}/edit` | `income_edit` | Edit form and submit |
| POST | `/income/{income_id}/delete` | `income_delete` | Delete (never by GET) |

- Signed out: 303 to `/login`.
- Another user's income gives the same 404 as a missing one.
- `user_id` always comes from the session, never from the form.
- Success: 303 to `/income?msg=...`, where only fixed texts are shown.
- Every page sets `Cache-Control: no-store`.

### Dashboard
- Follows the selected dates: income, spent, net balance, expense count, top category, the Income vs Expenses bars, Income by Source and Expenses by Category.
- Ignores the selected dates: Recent Activity, which always shows the 5 newest items of both kinds. Each has an Income or Expense label and a `+` or `−` sign, so the difference does not depend on colour.
- A negative net balance is shown as `−₹300.00`.
- When both totals are 0 the bars are empty, so nothing is divided by zero.

### Navigation
Signed-in users see Dashboard, Income and Expenses on every page. The current one has `aria-current="page"`.

## 5. Verification & Acceptance Criteria
Automated tests (isolated `TEST_DATABASE_URL` only):
- [x] `tests/test_income.py` — login redirect, add, edit, delete, validation, escaping, ownership and `no-store`.
- [x] `tests/test_dashboard_income.py` — totals, negative and zero balance, range edges, sources, recent activity and user isolation.
- [x] `tests/test_database.py` — income amount check and cascade delete.
- [x] `tests/test_expenses.py` — expense pages behave the same after the route split.

Manual checks:
- [ ] Add, edit and delete an income entry in the browser.
- [ ] Changing the dates changes the totals but not Recent Activity.
- [ ] The menu and dashboard have no horizontal overflow at 375px.
