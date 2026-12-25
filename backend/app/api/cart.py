from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser, DbSession
from app.core import cart
from app.core.domain import Allergen
from app.core.schemas import CartOut

router = APIRouter(prefix="/api/cart", tags=["cart"])


class AddItemIn(BaseModel):
    dish_id: str = Field(max_length=8)
    quantity: int = Field(default=1, ge=1, le=cart.MAX_QUANTITY)
    replace_cart: bool = False
    avoid_allergens: list[Allergen] = []


class UpdateItemIn(BaseModel):
    quantity: int = Field(ge=0, le=cart.MAX_QUANTITY)


@router.get("", response_model=CartOut)
def read_cart(user: CurrentUser, db: DbSession) -> CartOut:
    return cart.view_cart(db, user)


@router.post("/items", response_model=CartOut)
def add_item(body: AddItemIn, user: CurrentUser, db: DbSession) -> CartOut:
    result = cart.add_to_cart(
        db, user, body.dish_id, body.quantity, body.replace_cart, body.avoid_allergens
    )
    db.commit()
    return result


@router.patch("/items/{dish_id}", response_model=CartOut)
def update_item(dish_id: str, body: UpdateItemIn, user: CurrentUser, db: DbSession) -> CartOut:
    result = cart.update_cart_item(db, user, dish_id, body.quantity)
    db.commit()
    return result


@router.delete("", response_model=CartOut)
def empty_cart(user: CurrentUser, db: DbSession) -> CartOut:
    result = cart.clear_cart(db, user)
    db.commit()
    return result