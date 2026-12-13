---
description: Create one fictional user in a local development or test database
argument-hint: [email] [username] [role]
allowed-tools:
  - Read
  - Glob
  - Grep
  - PowerShell(.\venv\Scripts\python.exe *)
---

Create exactly one fictional user in this project.

Arguments supplied: $ARGUMENTS

1. Inspect the project to identify its framework, user model, required fields, password hashing method, database configuration, and established ORM, CRUD, or factory mechanism. Do not guess the schema.
2. Before writing, verify that the configured database is local development or test. If you cannot verify this, or it appears remote or production, stop and explain what needs checking.
3. Verify the target table exists and migrations are applied. If not, stop and give me the exact migration command. Do not alter the schema.
4. Use the project's existing ORM, CRUD function, or factory through a one-off Python command. Do not use raw SQL or leave seed scripts in the repository.
5.  For every user created, use a plausible fictional Indian human name. Choose a varied name for each run rather than reusing a fixed name; for example, Aarav Sharma, Ananya Iyer, Kabir Mehta, or Diya Nair. Use that name to create a matching fictional email at `example.test` and a username if the project requires one. Check for duplicates and choose another name or username if needed. Use custom values from `$ARGUMENTS` when provided.
6. Check all applicable unique identifiers before creating the user. If a matching user exists, report its non-sensitive details and stop without modifying it.
7. Create only one user. Never modify or delete existing records.
8. Only assign a role or elevated privileges when explicitly requested in `$ARGUMENTS`, the project supports it, and the database is verified as local development or test. Otherwise, use the least privileged ordinary user role.
9. Hash the password using the project's normal mechanism. Pass parsed values safely; do not interpolate user-supplied arguments into shell code.
10. On success, report the new user's ID, email/username, and temporary password so I can test signing in. On failure or if the user already exists, do not print the password. Never print database URLs, `.env` values, or secret keys.
