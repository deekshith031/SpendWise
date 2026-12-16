"""Small things shared by several routers."""

from pathlib import Path

from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

BASE_DIR = Path(__file__).resolve().parent

# Largest value a PostgreSQL INTEGER id column can hold.
MAX_DB_INTEGER = 2_147_483_647

templates = Jinja2Templates(directory=BASE_DIR / "templates")


def first_error_message(exc: ValidationError, field_errors: dict) -> str:
    """One friendly message for the first problem Pydantic found.

    field_errors holds our texts for Pydantic's built-in type errors, by field name.
    """
    error = exc.errors()[0]
    if error["type"] == "value_error":  # our own validators already wrote a message
        return error["msg"].removeprefix("Value error, ")
    return field_errors[error["loc"][0]]
