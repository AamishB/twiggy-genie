"""FastAPI dependencies shared by routes."""
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.auth import resolve_token
from app.db.models import User
from app.db.session import get_db

SESSION_COOKIE = "twiggy_session"

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(request: Request, db: DbSession) -> User:
    """Web requests authenticate with the session cookie; API clients with a bearer token."""
    token = request.cookies.get(SESSION_COOKIE)
    kinds: tuple[str, ...] = ("session",)

    if not token:
        scheme, _, value = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() == "bearer" and value:
            token, kinds = value.strip(), ("mcp",)

    user = resolve_token(db, token, kinds) if token else None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    db.commit()  # saves last_used_at
    return user

CurrentUser = Annotated[User, Depends(get_current_user)]