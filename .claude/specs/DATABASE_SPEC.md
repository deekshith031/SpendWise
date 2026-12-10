# SpendWise Database Specification

Implement the PostgreSQL + SQLAlchemy 2.x database layer for SpendWise. Follow all rules and conventions in [CLAUDE.md](../../CLAUDE.md) (lazy engine, no new dependencies, no plaintext passwords, isolated test DB).

**Scope boundary:** `database/models.py` and `tests/` do not exist yet; this spec proposes creating them. Build only `database/` and `tests/` (including `tests/__init__.py`, so `database` and `config` import from the repo root). Do not modify `app.py`, `templates/`, or existing `# TODO` handlers; importing `app` and running [test_legal_pages.py](../../test_legal_pages.py) must continue passing without `.env` or a running database.

---

## 1. Metadata & Naming Convention (`database/db.py`)

Add deterministic constraint naming to `Base`:

```python
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
```

Use SQLAlchemy 2.x typed mappings (`Mapped[...]`, `mapped_column(...)`) targeting PostgreSQL through `psycopg`. PostgreSQL is the only supported database for both the app and database-layer tests.

---

## 2. Schema (`database/models.py`)

```
users (1) ──< (N) expenses (N) >── (1) categories
  └─────────< (N) categories (optional custom, user_id nullable)
```

### 2.1 `User` (`users`)
| Column | Type | Null | Default | Notes / Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `Integer` | No | PK auto | |
| `name` | `String(120)` | No | — | |
| `email` | `String(255)` | No | — | `unique=True`; normalized (strip + lowercase) via `@validates("email")` on `User` |
| `password_hash` | `String(255)` | No | — | Salted hash only |
| `monthly_budget` | `Numeric(12, 2)` | Yes | `None` | `CheckConstraint("monthly_budget IS NULL OR monthly_budget >= 0", name="monthly_budget_non_negative")` |
| `terms_accepted_at` | `DateTime(timezone=True)` | No | — | Consent timestamp from registration |
| `is_active` | `Boolean` | No | `server_default=true()` | |
| `created_at` | `DateTime(timezone=True)` | No | `server_default=func.now()` | |
| `updated_at` | `DateTime(timezone=True)` | No | `server_default=func.now()` | `onupdate=func.now()` |

- Relationships: `expenses` and `categories` with `cascade="all, delete-orphan"`, `passive_deletes=True`.
- Exclude `password_hash` from `__repr__`.

### 2.2 `Category` (`categories`)
| Column | Type | Null | Default | Notes / Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `Integer` | No | PK auto | |
| `user_id` | `ForeignKey("users.id", ondelete="CASCADE")` | Yes | `None` | `NULL` = system default; non-null = user custom |
| `name` | `String(60)` | No | — | |
| `slug` | `String(60)` | No | — | Lowercase identifier |
| `color` | `String(7)` | No | `server_default="#64748b"` | Hex `#RRGGBB` |
| `is_default` | `Boolean` | No | `server_default=false()` | `True` for seeded system categories |
| `created_at` | `DateTime(timezone=True)` | No | `server_default=func.now()` | |

- Relationships: `user`, `expenses`.
- Indexes / Uniqueness:
  - `UniqueConstraint("user_id", "slug", name="uq_categories_user_slug")`
  - Partial unique index for `user_id IS NULL`: `Index("ix_categories_default_slug", "slug", unique=True, postgresql_where=text("user_id IS NULL"))`
  - `Index("ix_categories_user_id", "user_id")`

### 2.3 `Expense` (`expenses`)
| Column | Type | Null | Default | Notes / Constraints |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `Integer` | No | PK auto | |
| `user_id` | `ForeignKey("users.id", ondelete="CASCADE")` | No | — | |
| `category_id` | `ForeignKey("categories.id")` (default `NO ACTION`) | No | — | Blocks deleting referenced categories; not `RESTRICT`, which can break the user cascade |
| `amount` | `Numeric(12, 2)` | No | — | `Decimal`, `CheckConstraint("amount > 0", name="amount_positive")` |
| `currency` | `String(3)` | No | `server_default="INR"` | |
| `expense_date` | `Date` | No | — | Used for date-range & monthly queries |
| `description` | `String(200)` | No | — | |
| `notes` | `Text` | Yes | `None` | |
| `created_at` | `DateTime(timezone=True)` | No | `server_default=func.now()` | |
| `updated_at` | `DateTime(timezone=True)` | No | `server_default=func.now()` | `onupdate=func.now()` |

- Relationships: `user`, `category`.
- **Category ownership (not enforceable by the DB):** the future query/service layer must accept an expense's `category_id` only if the category is a system category (`user_id IS NULL`) or belongs to the authenticated user. Never allow an expense to reference another user's custom category. This is tested when that layer is built.
- Indexes: `Index("ix_expenses_user_date", "user_id", "expense_date")`, `Index("ix_expenses_user_category", "user_id", "category_id")`.

---

## 3. Lifecycle & Seeding (`database/db.py`, `database/__init__.py`)

1. **`init_db()`**: import `database.models` inside `init_db()` before `Base.metadata.create_all(bind=get_engine())` so tables register without breaking lazy engine init at import time.
2. **`seed_db(db: Session | None = None, *, include_demo_data: bool = False)`**:
   - Accept optional `db: Session` (for tests); otherwise open/close a session from `get_sessionmaker()`.
   - Idempotently insert system categories (`user_id=None`, `is_default=True`) if `slug` is missing:
     - `Food` (`food`, `#e8a440`), `Travel` (`travel`, `#4a84d4`), `Bills` (`bills`, `#7c6fd0`), `Shopping` (`shopping`, `#e06c75`), `Groceries` (`groceries`, `#4ca87a`), `Health` (`health`, `#d97757`), `Entertainment` (`entertainment`, `#9b6bd3`), `Other` (`other`, `#64748b`).
   - If `include_demo_data=True`, idempotently create a demo user (`demo@spendwise.local`, hashed password via stdlib `hashlib.scrypt`) and sample INR expenses.
3. **`__main__` runner** in `database/db.py`: run `init_db()` + `seed_db()`; invoked as `python -m database.db` from the repo root.
4. **`database/__init__.py`**: export `Base`, `get_db`, `init_db`, `seed_db`, `User`, `Category`, `Expense`.

---

## 4. Tests (`tests/conftest.py`, `tests/test_database.py`)

- Use a dedicated PostgreSQL test database, supplied through `TEST_DATABASE_URL` (keep credentials in the environment or an untracked local `.env`, never in source control). Never use `DATABASE_URL` or connect tests to the development database. The fail-fast check lives in the database fixtures only, so tests that don't use them (such as the legal-page tests) are unaffected. Test setup must fail clearly if `TEST_DATABASE_URL` is missing or resolves to the same database as `DATABASE_URL`; do not silently fall back to either the app database or another database engine. Tests may create/drop tables only in this dedicated test database.
- Verify:
  1. `Base.metadata.tables` registers `users`, `categories`, `expenses`.
  2. `User` unique `email` and `monthly_budget >= 0` check constraint (`IntegrityError` on violation).
  3. `Expense` `Decimal` precision (`Numeric(12, 2)`), `amount > 0` check constraint, and FK enforcement.
  4. Deleting a `User` cascades to their `Expense` and custom `Category` rows without deleting system categories; deleting a `Category` in use raises `IntegrityError` (`NO ACTION`).
  5. `Category` slug uniqueness: duplicates blocked globally (`user_id IS NULL`) and per-user, allowed across distinct users.
  6. `seed_db(db=session)` is idempotent (8 default categories after 2 calls).
  7. The database tests run against the dedicated PostgreSQL test database. The existing legal-page tests continue to pass without `.env` or a running PostgreSQL server; running the full suite requires PostgreSQL and `TEST_DATABASE_URL` for the database tests.
