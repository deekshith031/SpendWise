"""Pydantic models for form validation.

Defaults are lenient on purpose: they mirror the current handler behaviour.
Stricter server-side validation (e.g. EmailStr) comes with the auth feature.
"""

from pydantic import BaseModel, field_validator


class LoginForm(BaseModel):
    email: str = ""
    password: str = ""


class RegisterForm(BaseModel):
    name: str = ""
    email: str = ""
    password: str = ""
    accept_terms: bool = False

    @field_validator("accept_terms", mode="before")
    @classmethod
    def checkbox_present(cls, value: object) -> bool:
        # An HTML checkbox sends its value only when ticked.
        return bool(value)
