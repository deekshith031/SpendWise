# Feature Spec: Add, Edit and Delete Expense

## 1. Overview & Goal
- **Summary:** Lets a signed-in user add a new expense, change an existing one, and delete one they no longer want. A new `/expenses` page lists all of the user's expenses, newest first, with Edit and Delete for each. Today expenses can only be created by seed scripts, so the dashboard has no way to fill itself with real data.
- **User Story:** As a signed-in SpendWise user, I want to add, edit and delete my expenses, so that my dashboard totals reflect what I actually spent.

## 2. Out of Scope
- Creating, renaming or deleting categories. The form offers the 8 default categories plus any custom categories the user already owns.
- Pagination, search, sorting options or date filters on the `/expenses` list.
- Bulk delete, undo or a recycle bin.
- Changing currency. Every expense stays `INR`.
- Receipts, attachments, recurring expenses, budgets and CSV import/export.
- CSRF tokens. The app relies on the `SameSite=Lax` session cookie for POST forms, the same as login, register and logout.
- Adding an "Expenses" link to the navbar in `templates/base.html`. The dashboard links to the new pages.
- Changing what Recent Transactions shows on the dashboard (it stays the 5 newest, without action buttons).

## 3. Codebase Integration Points
- `app.py` — Add five route handlers (list, add form, add submit, edit form, edit submit) plus one delete handler, and small helpers for re-rendering the form with an error.
- `schemas.py` — Add an `ExpenseForm` Pydantic model and its length constants.
- `database/queries.py` — Add `list_expenses`, `get_user_expense` and `available_categories`. Existing queries are unchanged. The module docstring says "Read-only dashboard queries"; only the docstring wording changes to cover the new read queries (writes stay in `app.py`, like `_create_user`).
- `database/models.py` — Reference only. `Expense` and `Category` already have every column needed (`amount Numeric(12, 2)`, `expense_date`, `description String(200)`, `notes Text`, `category_id`). The model comment says category ownership must be checked in code; this feature does that.
- `database/db.py` — Reference only. `DEFAULT_CATEGORIES` defines the system categories (`user_id IS NULL`).
- `session.py` — Reference only. `get_current_user` is used as a dependency on every new route.
- `templates/dashboard.html` — Add an "Add expense" button and a "View all" link to the Recent Transactions card header. No other text changes.
- `templates/expenses.html` — **New.** The full list of the user's expenses with Edit links and Delete buttons, plus a success message.
- `templates/expense_form.html` — **New.** One form template shared by Add and Edit.
- `static/css/style.css` — Add styles for the list actions, the form card and the success message, reusing existing tokens (`--accent`, `--danger`, `--danger-light`, `--border`, etc.) and existing classes (`.form-group`, `.form-input`, `.btn-primary`, `.btn-ghost`, `.auth-error`, `.expense-table`, `.dashboard-card`).
- `static/js/main.js` — Add a small listener: forms with a `data-confirm` attribute ask `confirm(...)` before submitting.
- `templates/base.html` — Only bump the asset versions: `style.css?v=8` → `?v=9` and `main.js?v=4` → `?v=5`. Nothing else changes.
- `tests/test_dashboard.py`, `tests/test_dashboard_date_filter.py` — Reference only. They must keep passing unchanged.

## 4. Technical Design

### Data / Schema Changes
None. The `expenses` and `categories` tables already exist. `updated_at` is refreshed automatically by `onupdate=func.now()`. `currency` keeps its `INR` server default.

### Routes / API / Logic
All routes take `user: User | None = Depends(get_current_user)` and `db: Session = Depends(get_db)`. If `user` is `None`, they redirect to `login` with status 303, like `/dashboard`.

| Method | Path | Name | What it does |
|---|---|---|---|
| GET | `/expenses` | `expenses` | List all of the user's expenses, newest first. |
| GET | `/expenses/new` | `expense_new` | Show an empty form; the date defaults to today. |
| POST | `/expenses/new` | — | Validate, save, redirect to `expenses?msg=added`. |
| GET | `/expenses/{expense_id}/edit` | `expense_edit` | Show the form filled with the expense's values. |
| POST | `/expenses/{expense_id}/edit` | — | Validate, update, redirect to `expenses?msg=updated`. |
| POST | `/expenses/{expense_id}/delete` | `expense_delete` | Delete, redirect to `expenses?msg=deleted`. |

- `expense_id: int` is a path parameter. A non-number gives FastAPI's usual 422.
- Every successful POST returns `RedirectResponse(..., status_code=303)` (Post/Redirect/Get, so refreshing the page does not submit twice).
- Form fields are read with `Form("")` as plain strings, like `register_submit`: `amount`, `expense_date`, `category_id`, `description`, `notes`.
- **Success message:** `msg` is looked up in a fixed dict in `app.py`:
  - `added` → "Expense added."
  - `updated` → "Expense updated."
  - `deleted` → "Expense deleted."
  - Any other value shows nothing. The raw `msg` text is never put in the page.
- **List and edit pages** set `Cache-Control: no-store`, like the dashboard.

**New queries in `database/queries.py`** (each filters by `user_id`):
- `list_expenses(db, user_id)` → all of the user's expenses with `joinedload(Expense.category)`, ordered by `expense_date desc, id desc`.
- `get_user_expense(db, user_id, expense_id)` → `Expense | None`. Uses `select(Expense).where(Expense.id == expense_id, Expense.user_id == user_id)`, so another user's expense is treated as not existing.
- `available_categories(db, user_id)` → categories where `user_id IS NULL` or `user_id == user_id`, ordered by name.

**`ExpenseForm` in `schemas.py`:**
- `amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)` — matches `Numeric(12, 2)` and the `amount > 0` check constraint. Pydantic already rejects `NaN` and `Infinity` for `Decimal`.
- `expense_date: date`
- `category_id: int`
- `description: str` — `field_validator` strips it; empty gives "Please enter a description."; over 200 gives "Description must be at most 200 characters."
- `notes: str | None` — `field_validator` strips it; empty becomes `None`; over 1000 gives "Notes must be at most 1000 characters."

**Turning Pydantic errors into one friendly message** (same idea as `register_submit`): take `exc.errors()[0]`.
- If its type is `value_error`, show its message without the `"Value error, "` prefix.
- Otherwise look up the field name (`error["loc"][0]`) in a fixed dict:
  - `amount` → "Please enter an amount greater than 0 with at most 2 decimal places."
  - `expense_date` → "Please enter a valid date."
  - `category_id` → "Please choose a category."

**Add / edit flow (POST):**
1. Redirect if signed out.
2. (Edit only) Load with `get_user_expense`. If `None`, raise `HTTPException(status_code=404)`.
3. Validate with `ExpenseForm`. On error, re-render the form with the message and the values the user typed.
4. Check that `category_id` is one of `available_categories(db, user.id)`. If not, show "Please choose a category." This stops a user saving an expense under someone else's custom category.
5. Add: create `Expense(user_id=user.id, ...)`. Edit: set the 5 fields on the loaded expense. `user_id` and `currency` are never taken from the form.
6. `db.commit()`, then redirect.

**Delete flow:** Redirect if signed out → `get_user_expense` → 404 if `None` → `db.delete(expense)` and `db.commit()` → redirect to `expenses?msg=deleted`.

### UI / Templates
**`templates/expenses.html`** (extends `base.html`, title "Expenses — SpendWise"):
- Header: an `h1` "Your Expenses" and a `.btn-primary` link "Add expense" to `expense_new`.
- Shows the success message, if there is one, in a `role="status"` box.
- Table reusing `.expense-table` with the columns Date, Description, Category, Amount and Actions.
  - Amount uses the existing `₹{{ "{:,.2f}".format(...) }}` format.
  - The category pill uses the dashboard's markup.
- Actions cell:
  - An "Edit" link to `request.url_for('expense_edit', expense_id=expense.id)`.
  - A `<form method="post" action="{{ request.url_for('expense_delete', expense_id=expense.id) }}" data-confirm="Delete this expense?">` with a "Delete" button styled with `--danger`.
- Empty state: "No expenses yet. Add your first one." with a link to `expense_new`.

**`templates/expense_form.html`** (shared; the context passes `heading`, `submit_label`, `action_url` and the field values):
- Add mode: heading "Add Expense", button "Save expense", posts to `expense_new`.
- Edit mode: heading "Edit Expense", button "Save changes", posts to `expense_edit`.
- Fields:
  - Amount (₹): `<input type="number" step="0.01" min="0.01" required>`
  - Date: `<input type="date" required>`
  - Category: `<select required>` built from `available_categories`, with the current value selected.
  - Description: `<input type="text" maxlength="200" required>`
  - Notes: `<textarea maxlength="1000">`, optional
- Errors use `.auth-error` with `role="alert"`.
- A "Cancel" `.btn-ghost` link goes back to `expenses`.
- The browser's HTML attributes are only a convenience. The server always validates again.

**`templates/dashboard.html`:** In the Recent Transactions card, put the heading in a row with an "Add expense" link (to `expense_new`) and a "View all" link (to `expenses`). The heading text and empty text ("No expenses yet.") stay the same.

**`static/js/main.js`:** Add a `DOMContentLoaded` block that finds `form[data-confirm]` and adds a `submit` listener: `if (!confirm(form.dataset.confirm)) event.preventDefault();`. Without JavaScript, the delete still works (it just skips the question).

**CSS / mobile:**
- At 600px and below:
  - The form fields are full width.
  - The list keeps the existing stacked-row layout of `.expense-table`, with the actions shown on their own line.
- There is no horizontal scroll at 375px.
- Use the existing tokens only, with no new colours.

### Validation & Edge Cases
- Amount:
  - Rejected: blank, `0`, negative, `abc`, more than 2 decimals (`10.999`), or more than 10 digits before the point.
  - Accepted: `0.01` and `9999999999.99`.
- Date: blank or impossible (`2026-02-30`) is rejected. Past and future dates are both allowed.
- Category: rejected if blank, not a number, unknown, or another user's custom category.
- Description:
  - Rejected if blank or only spaces, or longer than 200 characters after trimming.
  - Saved trimmed.
- Notes are optional. Blank notes are saved as `NULL`, and notes longer than 1000 characters are rejected.
- When validation fails, the form is shown again with status 200, one error message and the values the user typed. Nothing is saved.
- Editing or deleting an expense id that does not exist, or that belongs to another user, returns 404 and changes nothing.
- A GET to `/expenses/{id}/delete` is not a route (405), so a link or prefetch cannot delete anything.
- After an edit, `user_id`, `currency` and `created_at` are unchanged.

### Beginner-Friendly Approach
Each action is a normal HTML form that POSTs to a FastAPI route. The route checks the input with a Pydantic model, saves it with SQLAlchemy, then redirects to the list page ("Post/Redirect/Get"). Every database lookup includes `user_id == current user`, so you can only see or change your own expenses. Another person's expense looks exactly like one that doesn't exist (404). Delete is a POST form, never a link, and a one-line `confirm()` asks "Are you sure?" first. Patterns:
- FastAPI `Depends` for the DB session and the current user.
- `Form(...)` for form fields.
- A Pydantic `BaseModel` with `Field(gt=0)` and `field_validator`.
- SQLAlchemy `db.add` / `db.delete` / `db.commit`.
- `HTTPException(status_code=404)`.
- `RedirectResponse(status_code=303)` after POST.

## 5. Step-by-Step Implementation Plan
1. Add `ExpenseForm`, its length constants and its messages to `schemas.py`.
2. Add `list_expenses`, `get_user_expense` and `available_categories` to `database/queries.py`, and adjust the module docstring.
3. Create `templates/expense_form.html`.
4. Create `templates/expenses.html`.
5. In `app.py`, add the `GET /expenses` route and the success-message lookup.
6. In `app.py`, add `GET` and `POST /expenses/new`, with a `_expense_form_error` helper that re-renders the form.
7. In `app.py`, add `GET` and `POST /expenses/{expense_id}/edit`.
8. In `app.py`, add `POST /expenses/{expense_id}/delete`.
9. Add the "Add expense" and "View all" links to `templates/dashboard.html`.
10. Add the `data-confirm` listener to `static/js/main.js`.
11. Add the CSS for the list actions, the form and the success message, and check the pages at 375px.
12. In `templates/base.html`, bump the asset versions to `style.css?v=9` and `main.js?v=5`.
13. Run `pytest` and confirm that the existing tests still pass.
14. Run `/test-feature add-edit-delete-expense`.

## 6. Verification & Acceptance Criteria
- [ ] Manual: from the dashboard, "Add expense" opens the form. Saving it lands on `/expenses` with "Expense added.", and the dashboard totals include it.
- [ ] Manual: Edit changes the amount, and the dashboard total changes to match.
- [ ] Manual: Delete shows the browser's confirm popup. Cancel keeps the expense, and OK removes it and shows "Expense deleted.".
- [ ] Manual: the list and the form look right at 375px with no horizontal scroll.
- [ ] `GET /expenses` lists all of the user's expenses newest first (more than 5, so not only the dashboard's 5), with amounts shown as `₹1,234.50`.
- [ ] `GET /expenses` with no expenses shows the empty-state text and an add link.
- [ ] `GET /expenses/new` shows the form with today's date prefilled and the 8 default categories in the dropdown.
- [ ] A valid `POST /expenses/new` saves one expense with the trimmed description, the given amount, date and category, `currency == "INR"` and `notes` NULL when blank, then redirects 303 to `/expenses?msg=added`.
- [ ] `POST /expenses/new` with an invalid amount (`""`, `0`, `-5`, `abc`, `10.999`) saves nothing and shows the amount error, keeping the typed description.
- [ ] `POST /expenses/new` with a blank or impossible date saves nothing and shows "Please enter a valid date.".
- [ ] `POST /expenses/new` with a blank description or a 201-character description saves nothing and shows the matching error.
- [ ] `POST /expenses/new` with a nonexistent `category_id`, or another user's custom category, saves nothing and shows "Please choose a category.".
- [ ] `POST /expenses/new` with the user's own custom category succeeds.
- [ ] `GET /expenses/{id}/edit` shows the form prefilled with that expense's amount, date, category, description and notes.
- [ ] A valid `POST /expenses/{id}/edit` updates all five fields, leaves `user_id` and `currency` unchanged, and redirects 303 to `/expenses?msg=updated`.
- [ ] An invalid `POST /expenses/{id}/edit` leaves the stored expense unchanged and shows the error.
- [ ] `POST /expenses/{id}/delete` removes the expense and redirects 303 to `/expenses?msg=deleted`. The user's other expenses remain.
- [ ] Edit (GET and POST) and delete for an expense id that does not exist return 404.
- [ ] `GET /expenses/{id}/delete` returns 405 and deletes nothing.
- [ ] `/expenses?msg=added`, `msg=updated` and `msg=deleted` each show their fixed message. `msg=<anything else>` shows no message, and the raw value does not appear in the page.
- [ ] The dashboard shows the "Add expense" and "View all" links, and the existing dashboard tests still pass unchanged.

## Assumptions
- Future-dated expenses are allowed (for example, a booking paid in advance). Blocking them can come later.
- Notes are capped at 1000 characters to keep the form reasonable, though the `Text` column has no limit.
- Validation errors re-render with status 200, matching the register and login forms.
- An expense that is missing or not the user's returns FastAPI's default 404 JSON response rather than a styled page. A custom 404 page is out of scope.
