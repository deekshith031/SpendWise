"""Pydantic models for form validation.

LoginForm stays lenient until the sign-in feature lands. RegisterForm validates
server-side; its messages are shown to the user, so keep them friendly.
"""

import re
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

NAME_MAX_LENGTH = 120
EMAIL_MAX_LENGTH = 255
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128
DESCRIPTION_MAX_LENGTH = 200
NOTES_MAX_LENGTH = 1000

# The choices in the income form's Source dropdown.
INCOME_SOURCES = ["Salary", "Freelance", "Business", "Interest", "Gift", "Other"]

# Deliberately simple (no email-validator dependency): local@domain.tld, no spaces.
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LoginForm(BaseModel):
    """Lenient on purpose: bad credentials get one generic message in the route."""

    email: str = ""
    password: str = ""

    @field_validator("email")
    @classmethod
    def normalise_email(cls, value: str) -> str:
        return value.strip().lower()


class RegisterForm(BaseModel):
    name: str = ""
    email: str = ""
    password: str = ""
    confirm_password: str = ""
    accept_terms: bool = False

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Please enter your name.")
        if len(value) > NAME_MAX_LENGTH:
            raise ValueError(f"Name must be at most {NAME_MAX_LENGTH} characters.")
        return value

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not value:
            raise ValueError("Please enter your email address.")
        if len(value) > EMAIL_MAX_LENGTH or not _EMAIL_PATTERN.match(value):
            raise ValueError("Please enter a valid email address.")
        return value

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        # Not stripped: spaces are legitimate password characters.
        if len(value) < PASSWORD_MIN_LENGTH:
            raise ValueError(
                f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
            )
        if len(value) > PASSWORD_MAX_LENGTH:
            raise ValueError(
                f"Password must be at most {PASSWORD_MAX_LENGTH} characters."
            )
        return value

    @field_validator("accept_terms", mode="before")
    @classmethod
    def checkbox_present(cls, value: object) -> bool:
        # An HTML checkbox sends its value only when ticked.
        return bool(value)

    @model_validator(mode="after")
    def passwords_match(self):
        # Checked on the server too, because browser checks can be skipped.
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class DateRangeForm(BaseModel):
    """The dashboard's From/To filter; Pydantic turns the text into real dates."""

    start: date
    end: date

    @field_validator("end")
    @classmethod
    def end_not_last_possible_date(cls, value: date) -> date:
        # The dashboard adds one day to the end date; 9999-12-31 has no next day.
        if value == date.max:
            raise ValueError("Please enter valid dates.")
        return value

    @model_validator(mode="after")
    def start_not_after_end(self):
        if self.start > self.end:
            raise ValueError("Start date must be on or before the end date.")
        return self


class TransactionForm(BaseModel):
    """Fields shared by the expense and income forms. Limits match the table columns."""

    # Numeric(12, 2) in the database: at most 12 digits, 2 after the point.
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    description: str
    notes: str | None = None

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Please enter a description.")
        if len(value) > DESCRIPTION_MAX_LENGTH:
            raise ValueError(
                f"Description must be at most {DESCRIPTION_MAX_LENGTH} characters."
            )
        return value

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, value: str | None) -> str | None:
        value = (value or "").strip()
        if not value:
            return None  # blank notes are stored as NULL
        if len(value) > NOTES_MAX_LENGTH:
            raise ValueError(f"Notes must be at most {NOTES_MAX_LENGTH} characters.")
        return value


class ExpenseForm(TransactionForm):
    """The add/edit expense form."""

    expense_date: date
    category_id: int


class IncomeForm(TransactionForm):
    """The add/edit income form."""

    income_date: date
    source: str

    @field_validator("source")
    @classmethod
    def source_in_list(cls, value: str) -> str:
        # Checked on the server too, because a request can send any text.
        if value not in INCOME_SOURCES:
            raise ValueError("Please choose a source.")
        return value
