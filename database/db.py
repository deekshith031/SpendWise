# Database layer — SQLAlchemy 2.x on PostgreSQL (psycopg driver).
#   Base       — declarative base; future models (database/models.py) subclass it
#   get_db()   — FastAPI dependency yielding a Session (tests override it)
#   init_db()  — creates all tables via Base.metadata.create_all
#   seed_db()  — inserts sample data for development (later step)
#
# The engine is created lazily, so importing the app never needs DATABASE_URL
# or a running database.

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import get_settings


class Base(DeclarativeBase):
    pass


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
    Base.metadata.create_all(bind=get_engine())


def seed_db() -> None:
    # TODO: insert sample data for development once models exist.
    pass
