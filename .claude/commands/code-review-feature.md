---
description: Runs parallel security and quality code review for a specific SpendWise feature. Pass the spec name as argument e.g. /code-review-feature login
argument-hint: <spec-name>
allowed-tools: Agent, Bash(git diff), Bash(git diff --staged), Read, Glob
---

Run the full code review pipeline for the SpendWise feature specified in `$ARGUMENTS`.

If no argument is provided, stop immediately and say:
> "Please provide a spec name. Usage: `/code-review-feature <spec-name>` (e.g., `/code-review-feature login`)"

## Pre-flight Check
Before invoking any subagents:
1. Verify the spec file exists at `.claude/specs/$ARGUMENTS.md` or `specs/$ARGUMENTS.md`. If neither exists, report it and stop.
2. Collect the git diff:
   - Run `git diff` for unstaged changes
   - Run `git diff --staged` for staged changes
   - Combine both into a single diff
3. If both diffs are empty, stop immediately and say:
   > "No changes detected. Implement the feature before running code review."

## Step 1: Parallel Review
Invoke both subagents **simultaneously** with the same context (do not wait for one to finish before starting the other):

- **`security-reviewer`** receives:
  - The combined diff from the pre-flight check
  - Spec file for context: `.claude/specs/$ARGUMENTS.md` (or `specs/$ARGUMENTS.md`)
  - Source files to reference: `app.py`, `schemas.py`, `session.py`, `config.py`, and `database/`
  - Instruction: Review only the changed code for security vulnerabilities. Do not comment on quality or style.

- **`quality-reviewer`** receives:
  - The combined diff from the pre-flight check
  - Spec file for context: `.claude/specs/$ARGUMENTS.md` (or `specs/$ARGUMENTS.md`)
  - Source files to reference: `app.py`, `schemas.py`, `session.py`, `database/`, `templates/`, and `static/`
  - Instruction: Review only the changed code for code quality, FastAPI/SQLAlchemy/Jinja2 best practices, and maintainability. Do not comment on security concerns.

## Step 2: Unified Report
Once both subagents have completed, combine their findings into a single unified report. De-duplicate any overlapping findings — if both agents flagged the same line for different reasons, merge them into one finding with both perspectives noted.

Structure the combined report as:

```markdown
## Code Review Report — $ARGUMENTS

### Security Findings
[security-reviewer output]

### Quality Findings
[quality-reviewer output]

### Combined Action Plan
Ordered checklist of everything that needs to be fixed, prioritized by severity:
1. [Security "Things to learn from" items first]
2. [Quality "Worth improving" items second]
3. [Security "Nice to have" items third]
4. [Quality "Polish ideas" items last]

### Overall Verdict
- **APPROVED** — ready to commit
- **APPROVED WITH SUGGESTIONS** — can commit, address suggestions in future steps
- **CHANGES REQUESTED** — must fix before committing, see action plan above
```
