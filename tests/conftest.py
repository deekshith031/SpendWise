"""Test fixtures: an isolated PostgreSQL database (TEST_DATABASE_URL only)."""

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

import database.models  # noqa: F401  (registers tables on Base.metadata)
from database.db import Base


def _identity(url):
    return (url.host or "localhost", url.port or 5432, url.database)


def _app_database_url() -> str | None:
    # Read without requiring it: the app URL is only used to refuse a clash.
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    try:
        from config import get_settings

        return get_settings().database_url
    except Exception:
        return None


@pytest.fixture(scope="session")
def engine():
    raw = os.environ.get("TEST_DATABASE_URL")
    if not raw:
        pytest.fail("TEST_DATABASE_URL is not set; database tests need a dedicated PostgreSQL test database.")
    test_url = make_url(raw)
    if not test_url.drivername.startswith("postgresql"):
        pytest.fail("TEST_DATABASE_URL must be a PostgreSQL URL.")
    app_raw = _app_database_url()
    if app_raw and _identity(make_url(app_raw)) == _identity(test_url):
        pytest.fail("TEST_DATABASE_URL points at the same database as DATABASE_URL; refusing to run.")

    eng = create_engine(test_url)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture
def db(engine):
    """A session whose work is rolled back after each test."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
