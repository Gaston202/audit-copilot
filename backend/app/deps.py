"""FastAPI dependencies — current-user extraction and role gating (P1 #5).

``get_current_user`` parses the ``Authorization: Bearer <jwt>`` header, decodes
it via :func:`app.security.decode_token`, and loads the matching :class:`User`.
``require_role(*roles)`` is a dependency factory that 403s when the caller's role
isn't in the allowed set. Routers compose these to gate writes vs. the admin-only
purge.
"""

from __future__ import annotations

from collections.abc import Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.security import decode_token

# auto_error=False so endpoints that DON'T depend on get_current_user (health,
# root, login) can stay fully public — FastAPI won't 401 just because no header
# was sent. Endpoints that DO depend will raise the 401 themselves below.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated — missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        claims = decode_token(token)
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    email = claims.get("sub")
    if not email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token.")
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    return user


def require_role(*allowed: str) -> Callable[..., User]:
    """Dependency factory: the returned dependency yields the current user only
    if ``user.role`` is in ``allowed``; otherwise 403. Usage::

        @router.post(..., dependencies=[Depends(require_role("auditor", "admin"))])
    """

    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            allowed_str = ", ".join(sorted(allowed))
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not allowed. Requires one of: {allowed_str}.",
            )
        return user

    return _checker
