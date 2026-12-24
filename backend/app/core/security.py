"""Password hashing and token generation. No database or HTTP code here."""
import hashlib
import secrets
from datetime import UTC, datetime

import bcrypt

PASSWORD_MAX_BYTES = 72  # bcrypt ignores or rejects anything longer
TOKEN_PREFIX = "twg_"

# Used when the email doesn't exist, so a failed login takes the same time either way
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt())


def hash_password(password: str) -> str:
    raw = password.encode("utf-8")
    if len(raw) > PASSWORD_MAX_BYTES:
        raise ValueError("Password must be at most 72 bytes")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    raw = password.encode("utf-8")
    if len(raw) > PASSWORD_MAX_BYTES:
        return False
    if password_hash is None:
        bcrypt.checkpw(raw, _DUMMY_HASH)  # spend the same time, then fail
        return False
    return bcrypt.checkpw(raw, password_hash.encode())


def new_token() -> str:
    """256 random bits, URL-safe. The plain token is shown once and never stored."""
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def utcnow() -> datetime:
    return datetime.now(UTC)