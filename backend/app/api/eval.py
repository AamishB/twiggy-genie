from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import DbSession
from app.core.auth import EVAL_TTL, issue_token
from app.core.domain import Allergen, City, Diet
from app.core.ratelimit import RateLimiter
from app.db.models import User

router = APIRouter(prefix="/api/eval", tags=["eval"])

# Generous enough for an automated test run, low enough to stop someone filling the database
eval_limiter = RateLimiter(limit=60, window_seconds=60)


class EvalProfile(BaseModel):
    # Ignore unknown fields: this contract is defined by the judges, not by us
    model_config = ConfigDict(extra="ignore")

    diet: Diet
    allergens: list[Allergen] = []
    city: City
    budget: int = Field(default=500, gt=0, le=100_000)


class EvalTokenOut(BaseModel):
    token: str


@router.post("/token", response_model=EvalTokenOut)
def create_eval_token(body: EvalProfile, request: Request, db: DbSession) -> EvalTokenOut:
    """Create a fresh test user with this profile and return an MCP bearer token for it."""
    eval_limiter.check(request.client.host if request.client else "unknown")
    user = User(
        name="Eval user",
        diet=body.diet,
        allergens=sorted(set(body.allergens)),
        city=body.city,
        area="Central",
        default_budget=body.budget,
        is_eval=True,
    )
    db.add(user)
    db.flush()
    token = issue_token(db, user, "mcp", EVAL_TTL, label="eval")
    db.commit()
    return EvalTokenOut(token=token)