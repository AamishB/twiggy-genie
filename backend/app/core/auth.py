"""Issuing and checking tokens. Used by web login, MCP and the eval endpoint."""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_token, new_token, utcnow
from app.db.models import AuthToken, User

SESSION_TTL = timedelta(days=7)
MCP_TTL = timedelta(days=30)
EVAL_TTL = timedelta(hours=24)


def issue_token(
    db: Session, user: User, kind: str, ttl: timedelta, label: str | None = None
) -> str:
    """Create a token, store only its hash, and return the plain token once."""
    token = new_token()
    db.add(
        AuthToken(
            user_id=user.id,
            token_hash=hash_token(token),
            kind=kind,
            label=label,
            expires_at=utcnow() + ttl,
        )
    )
    db.flush()
    return token


def resolve_token(db: Session, token: str, kinds: tuple[str, ...]) -> User | None:
    """Return the token's user if it is known, of an allowed kind, unexpired and unrevoked."""
    record = db.scalar(
        select(AuthToken).where(
            AuthToken.token_hash == hash_token(token),
            AuthToken.kind.in_(kinds),
            AuthToken.revoked_at.is_(None),
            AuthToken.expires_at > utcnow(),
        )
    )
    if record is None:
        return None
    record.last_used_at = utcnow()
    return db.get(User, record.user_id)


def revoke_token(db: Session, token: str) -> None:
    record = db.scalar(select(AuthToken).where(AuthToken.token_hash == hash_token(token)))
    if record is not None and record.revoked_at is None:
        record.revoked_at = utcnow()