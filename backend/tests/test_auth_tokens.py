from datetime import timedelta

from sqlalchemy import select

from app.core.auth import issue_token, resolve_token, revoke_token
from app.core.security import hash_token
from app.db.models import AuthToken


def test_valid_token_resolves_to_its_user(db, make_user):
    user = make_user()
    token = issue_token(db, user, "mcp", timedelta(hours=1))
    assert resolve_token(db, token, ("mcp",)).id == user.id


def test_plain_token_is_never_stored(db, make_user):
    token = issue_token(db, make_user(), "mcp", timedelta(hours=1))
    stored = db.scalar(select(AuthToken).where(AuthToken.token_hash == hash_token(token)))
    assert stored is not None
    assert token not in stored.token_hash


def test_wrong_kind_is_rejected(db, make_user):
    token = issue_token(db, make_user(), "session", timedelta(hours=1))
    assert resolve_token(db, token, ("mcp",)) is None


def test_expired_token_is_rejected(db, make_user):
    token = issue_token(db, make_user(), "mcp", timedelta(seconds=-1))
    assert resolve_token(db, token, ("mcp",)) is None


def test_revoked_token_is_rejected(db, make_user):
    token = issue_token(db, make_user(), "mcp", timedelta(hours=1))
    revoke_token(db, token)
    assert resolve_token(db, token, ("mcp",)) is None


def test_unknown_token_is_rejected(db):
    assert resolve_token(db, "twg_made-up", ("mcp",)) is None