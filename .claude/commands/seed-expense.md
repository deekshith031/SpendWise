---
description: Add one fictional expense to the local SpendWise PostgreSQL database
argument-hint: "[user-email] [amount] [category-slug] [description]"
allowed-tools:
  - Read
  - Glob
  - Grep
  - PowerShell(.\venv\Scripts\python.exe:*)
---

Create exactly one fictional expense in the SpendWise project.

Arguments supplied: $ARGUMENTS

First inspect the current project code, especially `database/models.py`, `database/db.py`, `config.py`, and `CLAUDE.md`. Use the existing SQLAlchemy models and configuration as the source of truth. Do not modify project files, schemas, or database setup.

Run Python only through the project's virtual environment interpreter (`./venv/Scripts/python.exe` in Bash, `.\venv\Scripts\python.exe` in PowerShell), from the project root. Never use a system or global Python.

Argument parsing:
- The first three arguments are the user email, amount, and category slug. Everything after them is the description (it may contain spaces).
- Pass parsed values into Python safely (e.g. as `sys.argv` arguments); do not interpolate user-supplied values into Python source or shell code.

Safety rules:
1. Use PostgreSQL through the configured `DATABASE_URL`. Never use SQLite.
2. Before writing, verify that the database is local development or test. If its host is not clearly local, or you cannot verify its purpose, stop and ask the user. Never write to a production or remote database.
3. Never print or expose the database URL, credentials, `.env` contents, or secrets. You may report the database name if it is safe to determine.
4. Do not create tables, run `init_db()`, or call `seed_db(include_demo_data=True)`. If the required tables or system categories are missing, stop and tell the user to run `.\venv\Scripts\python.exe -m database.db` from the project root.
5. Do not create, edit, or delete users or categories. If the requested user or category does not exist, stop and explain what is missing.
6. Do not use raw SQL. Use SQLAlchemy ORM models and a one-off Python invocation; do not leave helper scripts in the repository.

Expense requirements:
- Create only one `Expense`.
- Use the supplied user email, amount, category slug, and description. If any are missing, ask the user instead of guessing which user or category to use.
- Normalize the email with `.strip().lower()` before looking up the user (the `User` model stores emails lowercased).
- Stop if the user does not exist or is inactive (`is_active` is false).
- Resolve the user and category from the database; never invent foreign-key IDs.
- Accept a category only if it is a system category (`user_id` is null) or belongs to the selected user. If both the user's own category and a system category share the slug, prefer the user's own.
- Parse the amount as `Decimal`, require it to be positive and less than 10,000,000,000 (column is `Numeric(12, 2)`), and reject values with more than two decimal places rather than silently rounding.
- Require a non-empty description of at most 200 characters (column is `String(200)`); reject longer values rather than truncating.
- Set the currency to `INR` and the expense date to today.
- Do not modify or delete existing records.

Insert the expense in a transaction. Roll back if any step fails. On success, report the expense ID, amount, category, description, date, and the user's email. On failure, explain the issue without revealing credentials or connection details.
