---
description: Writes and runs spec-based pytest tests for a specific SpendWise feature. Pass the spec name as argument e.g. /test-feature dashboard
disable-model-invocation: true
argument-hint: <spec-name>
allowed-tools: Agent, Bash(./venv/Scripts/python.exe -B -m pytest *), Read, Glob
---

Run the full testing pipeline for the SpendWise feature specified in `$ARGUMENTS`.

If no argument is provided, stop immediately and say:
> "Please provide a spec name. Usage: `/test-feature <spec-name>` (e.g., `/test-feature dashboard`)"

Locate the spec file at `.claude/specs/$ARGUMENTS.md` or `specs/$ARGUMENTS.md`. If neither exists, stop immediately and say:
> "Spec file not found at `.claude/specs/$ARGUMENTS.md` or `specs/$ARGUMENTS.md`. Please check the spec name and try again."

Normalize the feature name for the test filename by replacing hyphens with underscores (e.g., `expense-add` → `tests/test_expense_add.py`).

## Step 1: Write Tests
Invoke the **`test-writer`** subagent with the following context:
- **Spec file to base tests on**: `.claude/specs/$ARGUMENTS.md` (or `specs/$ARGUMENTS.md`)
- **Project rules & test setup to read**: `CLAUDE.md`, `tests/conftest.py`, `tests/test_register.py`, `tests/test_login.py`
- **Source files to read only for route URLs, form field names, and exact error text**: `app.py`, `schemas.py`, `templates/`, `database/`
- **Output test file to create/update**: `tests/test_<normalized_feature>.py`
- **Instruction**: Write tests based on what the spec says the feature SHOULD do — never derive test logic from the implementation. Cover happy paths, validation and edge cases, signed-out `303` redirects to `/login`, tampered cookies/deactivated users, user data isolation, HTML escaping, and ensuring passwords/hashes never appear in responses. Never touch `DATABASE_URL`; use the `db` fixture (`TEST_DATABASE_URL`) from `tests/conftest.py`.

Wait for `test-writer` to fully complete and confirm the test file has been written before proceeding to Step 2.

## Step 2: Run Tests
Once `test-writer` has finished, invoke the **`test-runner`** subagent with the following context:
- **Test file to execute**: `tests/test_<normalized_feature>.py`
- **Spec file for context**: `.claude/specs/$ARGUMENTS.md` (or `specs/$ARGUMENTS.md`)
- **Source files to analyze against when diagnosing failures**: `app.py`, `schemas.py`, `session.py`, `database/`
- **Run command**: `./venv/Scripts/python.exe -B -m pytest -p no:cacheprovider tests/test_<normalized_feature>.py -v`
- **Instruction**: Run ONLY the specified test file (do NOT run the full test suite). Confirm `TEST_DATABASE_URL` is set and isolated before running. Analyze any failures by cross-referencing the test code, the spec, and the source files, and classify each failure as an **Implementation bug**, **Outdated test**, or **Setup problem** in plain language with `file:line`.

## Handoff Rules
- Do **NOT** start Step 2 until Step 1 is fully complete.
- Do **NOT** attempt to fix any application or test code regardless of what the test results show.
- Do **NOT** run any tests beyond `tests/test_<normalized_feature>.py`.
- If `test-writer` reports it could not write the test file (e.g., ambiguous spec or missing `TEST_DATABASE_URL`), stop and report the reason — do **NOT** proceed to Step 2.

## Final Output
After both subagents complete, produce a combined summary:

```markdown
## Testing Pipeline Report — $ARGUMENTS

### Step 1 — Tests Written
[List each test written in `tests/test_<normalized_feature>.py` with a one-line description of which spec requirement it validates]

### Step 2 — Test Results
[Mirror test-runner's structured report]

### Verdict
- ✅ **Ready for code review** — all tests pass
- ❌ **Needs fixes** — list the failing tests, their classifications, and root causes
```