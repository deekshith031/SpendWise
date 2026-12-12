"""Signed, HTTP-only session cookie (stdlib HMAC, no extra dependency).

Idea: a JWT-style payload signed with HMAC, stored in an HTTP-only cookie.

Cookie value: "<user_id>.<issued_at>.<signature>". The signature covers the first
two parts, so the id and issue time cannot be changed without the secret key.
HTTP-only means JavaScript cannot read the cookie, which limits XSS damage.
"""

import base64
import hashlib
import hmac
import time

from fastapi import Depends, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from config import get_settings
from database.db import get_db
from database.models import User

COOKIE_NAME = "spendwise_session"


def _sign(payload: str) -> str:
    key = get_settings().secret_key.encode()
    digest = hmac.new(key, payload.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def create_session_token(user_id: int) -> str:
    payload = f"{user_id}.{int(time.time())}"
    return f"{payload}.{_sign(payload)}"


def _signature_matches(user_id: str, issued_at: str, signature: str) -> bool:
    """Re-sign the payload ourselves and compare. An edited cookie will not match."""
    expected = _sign(f"{user_id}.{issued_at}")
    return hmac.compare_digest(signature, expected)  # constant-time comparison


def _is_expired(issued_at: int) -> bool:
    age = time.time() - issued_at
    return age < 0 or age > get_settings().session_max_age_seconds


def read_session_token(token: str | None) -> int | None:
    """Return the user id for a valid, unexpired token, else None."""
    # Step 1: the token must look like "<user_id>.<issued_at>.<signature>".
    if not token:
        return None
    parts = token.split(".")
    if len(parts) != 3:
        return None
    user_id, issued_at, signature = parts

    # Step 2: the signature must match, otherwise someone changed the cookie.
    if not _signature_matches(user_id, issued_at, signature):
        return None

    # Step 3: the id and time must be numbers.
    try:
        user_id_int, issued_at_int = int(user_id), int(issued_at)
    except ValueError:
        return None

    # Step 4: the token must not be too old (or from the future).
    if _is_expired(issued_at_int):
        return None
    return user_id_int


def set_session_cookie(response: Response, user_id: int, secure: bool = False) -> None:
    settings = get_settings()
    response.set_cookie(
        COOKIE_NAME,
        create_session_token(user_id),
        max_age=settings.session_max_age_seconds,
        httponly=True,
        samesite="lax",
        secure=secure or settings.cookie_secure,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """The signed-in, active user, or None (missing/invalid/expired cookie, etc.)."""
    user_id = read_session_token(request.cookies.get(COOKIE_NAME))
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    return user
