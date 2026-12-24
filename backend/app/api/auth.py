import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import SESSION_COOKIE, CurrentUser, DbSession
from app.config import get_settings
from app.core.auth import MCP_TTL, SESSION_TTL, issue_token, revoke_token
from app.core.domain import Allergen, Area, City, Diet
from app.core.security import (
    PASSWORD_MAX_BYTES,
    hash_password,
    hash_token,
    utcnow,
    verify_password,
)
from app.db.models import AuthToken, User

router = APIRouter(prefix="/api", tags=["auth"])


# ---------- Schemas ----------

class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    name: str = Field(min_length=1, max_length=80)
    diet: Diet
    allergens: list[Allergen] = []
    city: City
    area: Area = "Central"
    address_line: str | None = Field(default=None, max_length=200)
    default_budget: int = Field(default=500, gt=0, le=100_000)

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        if len(value.encode("utf-8")) > PASSWORD_MAX_BYTES:
            raise ValueError("Password must be at most 72 bytes")
        return value


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    diet: Diet | None = None
    allergens: list[Allergen] | None = None
    city: City | None = None
    area: Area | None = None
    address_line: str | None = Field(default=None, max_length=200)
    default_budget: int | None = Field(default=None, gt=0, le=100_000)


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str | None
    name: str
    diet: Diet
    allergens: list[Allergen]
    city: City
    area: Area
    address_line: str | None
    default_budget: int
    is_eval: bool


class McpTokenIn(BaseModel):
    label: str = Field(default="MCP client", min_length=1, max_length=60)


class McpTokenCreated(BaseModel):
    id: uuid.UUID
    token: str  # shown once; only its hash is stored
    expires_at: datetime


class McpTokenOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str | None
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None


# ---------- Helpers ----------

def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,  # page scripts can't read it
        secure=get_settings().environment == "production",  # HTTPS only in production
        samesite="lax",  # not sent on cross-site POSTs, which blocks CSRF
        path="/",
    )


# ---------- Routes ----------

@router.post("/auth/signup", response_model=ProfileOut, status_code=status.HTTP_201_CREATED)
def signup(body: SignupIn, response: Response, db: DbSession) -> User:
    user = User(
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        name=body.name,
        diet=body.diet,
        allergens=sorted(set(body.allergens)),
        city=body.city,
        area=body.area,
        address_line=body.address_line,
        default_budget=body.default_budget,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    token = issue_token(db, user, "session", SESSION_TTL)
    db.commit()
    _set_session_cookie(response, token)
    return user


@router.post("/auth/login", response_model=ProfileOut)
def login(body: LoginIn, response: Response, db: DbSession) -> User:
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not verify_password(body.password, user.password_hash if user else None):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    token = issue_token(db, user, "session", SESSION_TTL)
    db.commit()
    _set_session_cookie(response, token)
    return user


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: DbSession) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        revoke_token(db, token)
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=ProfileOut)
def read_me(user: CurrentUser) -> User:
    return user


@router.patch("/me", response_model=ProfileOut)
def update_me(body: ProfileUpdate, user: CurrentUser, db: DbSession) -> User:
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if value is None and field != "address_line":
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{field} cannot be empty")
        if field == "allergens":
            value = sorted(set(value))
        setattr(user, field, value)
    db.commit()
    return user


@router.post("/me/mcp-tokens", response_model=McpTokenCreated, status_code=status.HTTP_201_CREATED)
def create_mcp_token(body: McpTokenIn, user: CurrentUser, db: DbSession) -> McpTokenCreated:
    token = issue_token(db, user, "mcp", MCP_TTL, label=body.label)
    record = db.scalar(select(AuthToken).where(AuthToken.token_hash == hash_token(token)))
    db.commit()
    return McpTokenCreated(id=record.id, token=token, expires_at=record.expires_at)


@router.get("/me/mcp-tokens", response_model=list[McpTokenOut])
def list_mcp_tokens(user: CurrentUser, db: DbSession) -> list[AuthToken]:
    return list(
        db.scalars(
            select(AuthToken)
            .where(
                AuthToken.user_id == user.id,
                AuthToken.kind == "mcp",
                AuthToken.revoked_at.is_(None),
                AuthToken.expires_at > utcnow(),
            )
            .order_by(AuthToken.created_at.desc())
        )
    )


@router.delete("/me/mcp-tokens/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_mcp_token(token_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    record = db.scalar(
        select(AuthToken).where(
            AuthToken.id == token_id,
            AuthToken.user_id == user.id,  # the isolation rule: only your own rows
            AuthToken.kind == "mcp",
        )
    )
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Token not found")
    record.revoked_at = utcnow()
    db.commit()