"""Security primitives — password hashing (bcrypt) and JWT (PyJWT).

Self-contained: no external auth provider. The hashing and token code lives
here so routers and the seed routine depend on one small module. Never log or
return ``password_hash``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from app.config import settings

# ---- Password hashing (bcrypt) ----


def hash_password(plain: str) -> str:
    """Return a bcrypt hash of ``plain``. Salt is embedded in the hash."""
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Constant-time-ish bcrypt compare. Returns False on any failure."""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# ---- JWT ----


def create_access_token(subject: str, role: str) -> str:
    """Issue a signed JWT for ``subject`` (the user's email) with ``role``.

    Expiry is ``settings.jwt_expire_minutes`` from now. Claims: ``sub`` (email),
    ``role``, ``exp``, ``iat``.
    """
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    """Decode + verify the JWT signature/expiry. Raises ``jwt.PyJWTError`` on
    any failure (callers translate that to a 401)."""
    return jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
    )
