# Feature Spec: Dashboard Date Filter

## 1. Overview & Goal
- **Summary:** Adds a From/To date filter to `/dashboard`, so the total spent, the transaction count, the top category and the category breakdown can show any date range. When no dates are chosen, the dashboard shows the current month, as it does today.
- **User Story:** As a signed-in SpendWise user, I want to pick a start and end date on my dashboard, so that I can see how much I spent in that period.

## 2. Out of Scope
- Filtering the Recent Transactions list. It keeps showing the 5 newest expenses from any date.
- Preset buttons ("Last 7 days", "Last month"), and category or text filters.
- Remembering the chosen range between visits.
- JavaScript date pickers. The browser's `<input type="date">` is used.

## 3. Codebase Integration Points
- `app.py` — The `dashboard` route reads the `start` and `end` query parameters and passes the range to the queries.
- `schemas.py` — Add a `DateRangeForm` Pydantic model.
- `database/queries.py` — `month_summary` and `spend_by_category` take `start` and `end` arguments. `current_month_range()` is reused for the default range. `recent_expenses` is unchanged.
- `templates/dashboard.html` — Add the filter form, an error message and a "Showing …" caption.
- `static/css/style.css` — Add `.date-filter` styles, reusing the existing tokens and `.form-input`.
- `templates/base.html` — Bump the stylesheet version from `?v=7` to `?v=8` only.
- `tests/test_dashboard.py` — Reference only. Its tests must keep passing unchanged.

## 4. Technical Design
- **Data / Schema Changes:** None.
- **Routes / API / Logic:**
  - `GET /dashboard?start=YYYY-MM-DD&end=YYYY-MM-DD`, with both parameters optional and declared as `start: str = ""` and `end: str = ""`. Plain strings are used so that bad input shows a friendly message instead of FastAPI's 422 error.
  - A helper `_read_date_range(start, end)` in `app.py` returns `(start_date, end_date, error)`:
    - Both blank: the current month (first to last day), with no error.
    - Anything invalid: the current month plus one error message.
  - `DateRangeForm(start: date, end: date)` in `schemas.py` checks that start is on or before end.
  - The queries receive `start_date` and `end_date + 1 day`, keeping the existing `>= start` and `< end` filters, so both chosen dates are included.
  - The context adds `start`, `end`, `filter_error` and `period_label`. `period_label` is `"this month"` for the default range and `"in this period"` otherwise.
- **UI / Templates:**
  - Above the stat cards, add a GET form with "From" and "To" date inputs, an "Apply" button and a "This month" link back to `/dashboard`.
  - The inputs are prefilled with the range actually applied.
  - Below the form, add the caption "Showing 01 Dec 2026 – 31 Dec 2026".
  - Errors reuse the `.auth-error` style.
  - Labels use `period_label`, for example "Spent {{ period_label }}" and "No expenses {{ period_label }}.". In the default view the page text is therefore identical to today.
  - At 600px and below, the form stacks to a single column, with no horizontal scroll at 375px.
- **Validation & Edge Cases:**
  - Start after end shows "Start date must be on or before the end date.".
  - Only one date shows "Please choose both a start and an end date.".
  - Bad or impossible dates (`abc`, `2026-02-30`) show "Please enter valid dates.".
  - In all three cases the page shows the current month with status 200.
  - A single-day range (start equal to end) is valid. Future dates are allowed and show no expenses.
  - The raw query text is never echoed back into the page.
- **Beginner-Friendly Approach:** A normal HTML form with `method="get"` puts the dates in the URL. FastAPI reads them as query parameters, and a small Pydantic model turns them into real dates and checks their order. The existing queries now take a start and end date instead of always using "this month". It follows these common tutorial patterns:
  - FastAPI query parameters.
  - A Pydantic `model_validator`.
  - SQLAlchemy `where(date >= start, date < end)`.

## 5. Step-by-Step Implementation Plan
1. Add `DateRangeForm` to `schemas.py`.
2. Add the `start` and `end` arguments to `month_summary` and `spend_by_category` in `database/queries.py`.
3. Add `_read_date_range` to `app.py`, and update the `dashboard` route and its context.
4. Update `templates/dashboard.html` with the form, caption, error and `period_label`.
5. Add the `.date-filter` styles and bump the CSS version in `base.html`.
6. Run `pytest` and confirm that the existing tests still pass.
7. Run `/test-feature dashboard-date-filter`.

## 6. Verification & Acceptance Criteria
- [ ] Manual: picking last month's dates and clicking Apply updates the totals and category bars, and the URL shows `?start=…&end=…`.
- [ ] Manual: "This month" resets the filter, and the form looks right at 375px.
- [ ] With no parameters, the current month is shown, and last month's expense is excluded.
- [ ] A custom range covering last month includes last month's expense and excludes this month's.
- [ ] Expenses dated on the start date and on the end date are both counted.
- [ ] A single-day range works.
- [ ] Start after end shows its error and falls back to the current month.
- [ ] Invalid or impossible dates show "Please enter valid dates.".
- [ ] Only one date given shows its error.
- [ ] The date inputs show the applied range.
- [ ] Recent Transactions is not affected by the filter.

## Assumptions
- "Current month" is the server's local calendar month, as in `.claude/specs/dashboard.md`.
