# Database layer — SQLAlchemy 2.x on PostgreSQL (psycopg driver).
#   Base       — declarative base; future models (database/models.py) subclass it
#   get_db()   — FastAPI dependency yielding a Session (tests override it)
#   init_db()  — creates all tables via Base.metadata.create_all
#   seed_db()  — inserts sample data for development (later step)
#
# The engine is created lazily, so importing the app never needs DATABASE_URL
# or a running database.
#
# Create tables and seed system categories (from the repo root):
#   python -m database.db

import base64
import hashlib
import hmac
import os
import secrets
from collections.abc import Iterator
from datetime import date, datetime, timezone
from decimal import Decimal
from functools import lru_cache

from sqlalchemy import Engine, MetaData, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import get_settings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = get_sessionmaker()()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    # Imported here so the models register on Base.metadata without touching
    # the lazy engine at import time.
    import database.models  # noqa: F401

    Base.metadata.create_all(bind=get_engine())


DEFAULT_CATEGORIES = [
    ("Food", "food", "#e8a440"),
    ("Travel", "travel", "#4a84d4"),
    ("Bills", "bills", "#7c6fd0"),
    ("Shopping", "shopping", "#e06c75"),
    ("Groceries", "groceries", "#4ca87a"),
    ("Health", "health", "#d97757"),
    ("Entertainment", "entertainment", "#9b6bd3"),
    ("Other", "other", "#64748b"),
]

DEMO_EMAIL = "demo@spendwise.local"

# (category slug, amount, day offset within the current month, description)
DEMO_EXPENSES = [
    ("food", "450.00", 1, "Lunch with team"),
    ("groceries", "1850.50", 2, "Weekly groceries"),
    ("travel", "320.00", 3, "Metro and auto fares"),
    ("bills", "999.00", 5, "Internet bill"),
    ("entertainment", "650.00", 7, "Movie night"),
]


def hash_password(password: str) -> str:
    """Salted scrypt hash: scrypt$n$r$p$salt_b64$hash_b64."""
    n, r, p = 2**14, 8, 1
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p)
    return "scrypt${}${}${}${}${}".format(
        n, r, p, base64.b64encode(salt).decode(), base64.b64encode(digest).decode()
    )


def verify_password(password: str, stored_hash: str) -> bool:
    """Check a password against a `hash_password` value; False on any bad input."""
    try:
        scheme, n, r, p, salt_b64, hash_b64 = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(hash_b64)
        digest = hashlib.scrypt(
            password.encode(),
            salt=base64.b64decode(salt_b64),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, expected)


def seed_db(db: Session | None = None, *, include_demo_data: bool = False) -> None:
    from database.models import Category, Expense, User

    own_session = db is None
    session = get_sessionmaker()() if own_session else db
    try:
        existing = set(
            session.scalars(
                select(Category.slug).where(Category.user_id.is_(None))
            )
        )
        for name, slug, color in DEFAULT_CATEGORIES:
            if slug not in existing:
                session.add(
                    Category(
                        user_id=None, name=name, slug=slug, color=color, is_default=True
                    )
                )
        session.flush()

        if include_demo_data:
            demo = session.scalar(select(User).where(User.email == DEMO_EMAIL))
            if demo is None:
                # Password comes from the environment; otherwise it is random
                # (the demo account then cannot be logged into).
                password = os.environ.get("DEMO_USER_PASSWORD") or secrets.token_urlsafe(24)
                demo = User(
                    name="Demo User",
                    email=DEMO_EMAIL,
                    password_hash=hash_password(password),
                    terms_accepted_at=datetime.now(timezone.utc),
                )
                session.add(demo)
                session.flush()
                categories = {
                    c.slug: c.id
                    for c in session.scalars(
                        select(Category).where(Category.user_id.is_(None))
                    )
                }
                today = date.today()
                for slug, amount, day, description in DEMO_EXPENSES:
                    session.add(
                        Expense(
                            user_id=demo.id,
                            category_id=categories[slug],
                            amount=Decimal(amount),
                            expense_date=today.replace(day=day),
                            description=description,
                        )
                    )
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        if own_session:
            session.close()


if __name__ == "__main__":
    # Run as `-m database.db` this file is loaded twice (once as __main__), so
    # use the package's own copies: the models register on database.db.Base.
    from database.db import init_db as _init_db
    from database.db import seed_db as _seed_db

    _init_db()
    _seed_db()
