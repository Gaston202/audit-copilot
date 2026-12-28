"""Auth router — login (issue JWT) and current-user lookup (P1 #5).

Self-contained local JWT auth. ``POST /auth/login`` verifies credentials against
the bcrypt-hashed ``User.password_hash`` and returns a signed token. ``GET
/auth/me`` returns the authenticated user. These two endpoints are the only
public ones besides ``/health`` and ``/``.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas import LoginIn, TokenOut, UserOut
from app.security import create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)) -> dict:
    """Exchange email + password for a signed JWT. 401 on unknown user or bad
    password (deliberately the same message so a caller can't enumerate emails)."""
    user = db.query(User).filter(User.email == body.email).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(subject=user.email, role=user.role)
    return TokenOut(
        access_token=token,
        token_type="bearer",
        user=UserOut.model_validate(user),
    ).model_dump()


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user
